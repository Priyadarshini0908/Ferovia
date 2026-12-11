"""Views for batch CRUD, search/filtering, and dashboard summary."""

from datetime import datetime, time

from django.db import transaction
from django.db.models import Avg, Count, Q
from django.shortcuts import get_object_or_404
from django.utils.dateparse import parse_date, parse_datetime
from django.utils.timezone import is_naive, make_aware
from rest_framework import status, viewsets
from rest_framework.exceptions import ValidationError
from rest_framework.parsers import FormParser, MultiPartParser
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from core.permissions import IsOperatorOrAdmin, IsOperatorOrAdminForWrite

from .models import Batch, BatchStatus
from .serializers import BatchSerializer
from .uploads import parse_and_validate_csv, validate_and_sanitize_photo

ALLOWED_ORDERING_FIELDS = {
    "created_at",
    "-created_at",
    "name",
    "-name",
    "status",
    "-status",
    "product_yield",
    "-product_yield",
    "current_temperature",
    "-current_temperature",
    "batch_code",
    "-batch_code",
}


def _parse_filter_boundary(raw_value: str, end_of_day: bool = False) -> datetime:
    """Parse an ISO date or datetime string into a timezone-aware datetime."""
    parsed_dt = parse_datetime(raw_value)
    if parsed_dt is not None:
        return make_aware(parsed_dt) if is_naive(parsed_dt) else parsed_dt
    parsed_d = parse_date(raw_value)
    if parsed_d is not None:
        combined = datetime.combine(parsed_d, time.max if end_of_day else time.min)
        return make_aware(combined)
    raise ValidationError({"detail": f"Invalid date/datetime filter value: '{raw_value}'."})


class BatchViewSet(viewsets.ModelViewSet):
    """CRUD viewset for fermentation batches with search, filters, and role permissions."""

    serializer_class = BatchSerializer
    permission_classes = [IsAuthenticated, IsOperatorOrAdminForWrite]

    def get_queryset(self):
        queryset = Batch.objects.select_related("created_by").all()
        params = self.request.query_params

        search = params.get("search", "").strip()
        if search:
            queryset = queryset.filter(
                Q(batch_code__icontains=search)
                | Q(name__icontains=search)
                | Q(organism__icontains=search)
            )

        batch_status = params.get("status", "").strip()
        if batch_status:
            if batch_status not in BatchStatus.values:
                raise ValidationError({"status": f"Invalid status '{batch_status}'."})
            queryset = queryset.filter(status=batch_status)

        organism = params.get("organism", "").strip()
        if organism:
            queryset = queryset.filter(organism__icontains=organism)

        date_from = params.get("date_from", "").strip()
        if date_from:
            queryset = queryset.filter(created_at__gte=_parse_filter_boundary(date_from, end_of_day=False))

        date_to = params.get("date_to", "").strip()
        if date_to:
            queryset = queryset.filter(created_at__lte=_parse_filter_boundary(date_to, end_of_day=True))

        ordering = params.get("ordering", "").strip()
        if ordering:
            if ordering not in ALLOWED_ORDERING_FIELDS:
                raise ValidationError({"ordering": f"Unsupported ordering field '{ordering}'."})
            queryset = queryset.order_by(ordering, "-id")

        return queryset

    def perform_create(self, serializer):
        serializer.save(created_by=self.request.user)


class DashboardSummaryView(APIView):
    """Aggregate fermentation KPIs and chart series for the dashboard."""

    permission_classes = [IsAuthenticated]

    def get(self, request):
        batches = Batch.objects.all()
        total = batches.count()

        status_counts_qs = batches.values("status").annotate(count=Count("id"))
        status_breakdown = {choice: 0 for choice in BatchStatus.values}
        for row in status_counts_qs:
            status_breakdown[row["status"]] = row["count"]

        aggs = batches.aggregate(
            avg_temperature=Avg("current_temperature"),
            avg_ph=Avg("current_ph"),
            avg_dissolved_oxygen=Avg("dissolved_oxygen"),
            avg_product_yield=Avg("product_yield"),
        )

        recent = list(batches.order_by("-created_at", "-id")[:10])
        recent_chronological = list(reversed(recent))

        return Response(
            {
                "total_batches": total,
                "active_batches": status_breakdown[BatchStatus.ACTIVE],
                "completed_batches": status_breakdown[BatchStatus.COMPLETED],
                "planned_batches": status_breakdown[BatchStatus.PLANNED],
                "paused_batches": status_breakdown[BatchStatus.PAUSED],
                "aborted_batches": status_breakdown[BatchStatus.ABORTED],
                "status_breakdown": status_breakdown,
                "avg_temperature": round(aggs["avg_temperature"] or 0.0, 2),
                "avg_ph": round(aggs["avg_ph"] or 0.0, 2),
                "avg_dissolved_oxygen": round(aggs["avg_dissolved_oxygen"] or 0.0, 2),
                "avg_product_yield": round(aggs["avg_product_yield"] or 0.0, 2),
                "temperature_trend": [
                    {
                        "batch_code": b.batch_code,
                        "target_temperature": b.target_temperature,
                        "current_temperature": b.current_temperature,
                    }
                    for b in recent_chronological
                ],
                "ph_trend": [
                    {
                        "batch_code": b.batch_code,
                        "target_ph": b.target_ph,
                        "current_ph": b.current_ph,
                    }
                    for b in recent_chronological
                ],
                "yield_trend": [
                    {
                        "batch_code": b.batch_code,
                        "product_yield": b.product_yield,
                        "biomass_concentration": b.biomass_concentration,
                    }
                    for b in recent_chronological
                ],
                "recent_batches": BatchSerializer(recent[:5], many=True).data,
            },
            status=status.HTTP_200_OK,
        )


class BatchPhotoUploadView(APIView):
    """Upload and validate a batch photo (Operator/Admin only)."""

    permission_classes = [IsAuthenticated, IsOperatorOrAdmin]
    parser_classes = [MultiPartParser, FormParser]

    def post(self, request, pk: int):
        batch = get_object_or_404(Batch, pk=pk)
        uploaded = request.FILES.get("photo") or request.FILES.get("file")
        sanitized = validate_and_sanitize_photo(uploaded)
        batch.photo.save(sanitized.name, sanitized, save=True)
        return Response(
            {
                "batch_id": batch.id,
                "photo_url": batch.photo.url,
                "filename": sanitized.name,
            },
            status=status.HTTP_200_OK,
        )


class BatchCsvImportView(APIView):
    """Import fermentation batches from a validated CSV file (Operator/Admin only)."""

    permission_classes = [IsAuthenticated, IsOperatorOrAdmin]
    parser_classes = [MultiPartParser, FormParser]

    def post(self, request):
        uploaded = request.FILES.get("file")
        rows = parse_and_validate_csv(uploaded)
        created_batches = []
        row_errors = []

        with transaction.atomic():
            for idx, row in enumerate(rows, start=2):
                serializer = BatchSerializer(data=row)
                if serializer.is_valid():
                    created_batches.append(serializer.save(created_by=request.user))
                else:
                    row_errors.append({"row": idx, "errors": serializer.errors})
            if row_errors:
                raise ValidationError({"rows": row_errors})

        return Response(
            {
                "created_count": len(created_batches),
                "batches": BatchSerializer(created_batches, many=True).data,
            },
            status=status.HTTP_201_CREATED,
        )
