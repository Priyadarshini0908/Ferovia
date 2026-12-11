"""Views for Digital Twin, AFIE, AI Recommendations, and Alerts."""

from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework import generics, status
from rest_framework.exceptions import PermissionDenied, ValidationError
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from batches.models import Batch
from core.models import UserRole
from core.permissions import IsOperatorOrAdmin

from .afie import AFIE_RULES, evaluate_telemetry
from .ai_service import get_ai_yield_recommendation
from .digital_twin import simulate_monod_rk4
from .models import Alert, AlertSeverity
from .serializers import (
    AfieEvaluateSerializer,
    AiRecommendSerializer,
    AlertSerializer,
    DigitalTwinSimulateSerializer,
)


class DigitalTwinSimulateView(APIView):
    """Run Monod kinetics RK4 fermentation simulation."""

    permission_classes = [IsAuthenticated]
    serializer_class = DigitalTwinSimulateSerializer

    def post(self, request):
        serializer = DigitalTwinSimulateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data

        batch = None
        if data.get("batch_id") is not None:
            batch = get_object_or_404(Batch, pk=data["batch_id"])

        x0 = data.get("x0", batch.biomass_concentration if batch else 1.0)
        s0 = data.get("s0", batch.substrate_concentration if batch else 25.0)
        p0 = data.get("p0", batch.product_yield if batch else 0.0)

        try:
            sim = simulate_monod_rk4(
                mu_max=data["mu_max"],
                ks=data["ks"],
                y_xs=data["y_xs"],
                y_px=data["y_px"],
                x0=x0,
                s0=s0,
                p0=p0,
                duration_hours=data["duration_hours"],
                dt=data["dt"],
            )
        except ValueError as exc:
            raise ValidationError({"detail": str(exc)})

        sim["batch_id"] = batch.id if batch else None
        return Response(sim, status=status.HTTP_200_OK)


class AfieRulesView(APIView):
    """Return AFIE rule thresholds."""

    permission_classes = [IsAuthenticated]

    def get(self, request):
        return Response({"rules": AFIE_RULES}, status=status.HTTP_200_OK)


class AfieEvaluateView(APIView):
    """Evaluate batch or ad-hoc telemetry against AFIE rules."""

    permission_classes = [IsAuthenticated]
    serializer_class = AfieEvaluateSerializer

    def post(self, request):
        serializer = AfieEvaluateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data

        batch = None
        if data.get("batch_id") is not None:
            batch = get_object_or_404(Batch, pk=data["batch_id"])
            elapsed = data.get("elapsed_hours", 0.0)
            if not elapsed and batch.started_at:
                end_ref = batch.ended_at or timezone.now()
                elapsed = max((end_ref - batch.started_at).total_seconds() / 3600.0, 0.0)
            metrics = {
                "current_temperature": data.get("current_temperature", batch.current_temperature),
                "target_temperature": data.get("target_temperature", batch.target_temperature),
                "current_ph": data.get("current_ph", batch.current_ph),
                "target_ph": data.get("target_ph", batch.target_ph),
                "dissolved_oxygen": data.get("dissolved_oxygen", batch.dissolved_oxygen),
                "elapsed_hours": elapsed,
            }
        else:
            required = [
                "current_temperature",
                "target_temperature",
                "current_ph",
                "target_ph",
                "dissolved_oxygen",
            ]
            missing = [k for k in required if k not in data]
            if missing:
                raise ValidationError(
                    {"detail": f"Provide batch_id or all telemetry fields: {', '.join(missing)}."}
                )
            metrics = {
                "current_temperature": data["current_temperature"],
                "target_temperature": data["target_temperature"],
                "current_ph": data["current_ph"],
                "target_ph": data["target_ph"],
                "dissolved_oxygen": data["dissolved_oxygen"],
                "elapsed_hours": data.get("elapsed_hours", 0.0),
            }

        evaluation = evaluate_telemetry(**metrics)
        created_alert_ids = []
        if data.get("create_alerts"):
            if request.user.role not in (UserRole.ADMIN, UserRole.OPERATOR):
                raise PermissionDenied("Only Operators or Admins can persist AFIE alerts.")
            for finding in evaluation["findings"]:
                alert = Alert.objects.create(batch=batch, **finding)
                created_alert_ids.append(alert.id)

        evaluation["batch_id"] = batch.id if batch else None
        evaluation["created_alert_ids"] = created_alert_ids
        return Response(evaluation, status=status.HTTP_200_OK)


class AiRecommendView(APIView):
    """Generate AI yield recommendations via Claude API or deterministic fallback."""

    permission_classes = [IsAuthenticated]
    serializer_class = AiRecommendSerializer

    def post(self, request):
        serializer = AiRecommendSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data

        batch = None
        if data.get("batch_id") is not None:
            batch = get_object_or_404(Batch, pk=data["batch_id"])
            metrics = {
                "batch_code": batch.batch_code,
                "organism": batch.organism,
                "status": batch.status,
                "current_temperature": batch.current_temperature,
                "target_temperature": batch.target_temperature,
                "current_ph": batch.current_ph,
                "target_ph": batch.target_ph,
                "dissolved_oxygen": batch.dissolved_oxygen,
                "substrate_concentration": batch.substrate_concentration,
                "biomass_concentration": batch.biomass_concentration,
                "product_yield": batch.product_yield,
            }
        else:
            metrics = {
                "organism": data["organism"],
                "current_temperature": data["current_temperature"],
                "target_temperature": data["target_temperature"],
                "current_ph": data["current_ph"],
                "target_ph": data["target_ph"],
                "dissolved_oxygen": data["dissolved_oxygen"],
                "substrate_concentration": data["substrate_concentration"],
                "biomass_concentration": data["biomass_concentration"],
            }

        recommendation = get_ai_yield_recommendation(metrics)
        recommendation["batch_id"] = batch.id if batch else None
        return Response(recommendation, status=status.HTTP_200_OK)


class AlertListView(generics.ListAPIView):
    """List alerts with severity, read-status, and batch filters."""

    serializer_class = AlertSerializer
    permission_classes = [IsAuthenticated]

    def get_queryset(self):
        queryset = Alert.objects.select_related("batch").all()
        params = self.request.query_params

        severity = params.get("severity", "").strip()
        if severity:
            if severity not in AlertSeverity.values:
                raise ValidationError({"severity": f"Invalid severity '{severity}'."})
            queryset = queryset.filter(severity=severity)

        is_read = params.get("is_read", "").strip().lower()
        if is_read in ("true", "false"):
            queryset = queryset.filter(is_read=(is_read == "true"))
        elif is_read:
            raise ValidationError({"is_read": "Must be 'true' or 'false'."})

        batch_id = params.get("batch", "").strip()
        if batch_id:
            if not batch_id.isdigit():
                raise ValidationError({"batch": "Batch id must be an integer."})
            queryset = queryset.filter(batch_id=int(batch_id))

        return queryset


class AlertUnreadCountView(APIView):
    """Return count of unread alerts for notification badge."""

    permission_classes = [IsAuthenticated]

    def get(self, request):
        return Response(
            {"unread_count": Alert.objects.filter(is_read=False).count()},
            status=status.HTTP_200_OK,
        )


class AlertMarkReadView(APIView):
    """Mark a single alert as read (Operator/Admin only)."""

    permission_classes = [IsAuthenticated, IsOperatorOrAdmin]

    def post(self, request, pk: int):
        alert = get_object_or_404(Alert, pk=pk)
        alert.is_read = True
        alert.save(update_fields=["is_read", "updated_at"])
        return Response(AlertSerializer(alert).data, status=status.HTTP_200_OK)
