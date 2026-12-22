"""Views for batch CRUD, search/filtering, and dashboard summary."""

from datetime import datetime, time

from django.db import transaction
from django.db.models import Avg, Count, Q
from django.shortcuts import get_object_or_404
from django.utils import timezone
from django.utils.dateparse import parse_date, parse_datetime
from django.utils.timezone import is_naive, make_aware
from rest_framework import status, viewsets
from rest_framework.exceptions import ValidationError
from rest_framework.negotiation import BaseContentNegotiation
from rest_framework.parsers import FormParser, MultiPartParser
from rest_framework.renderers import JSONRenderer
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from core.permissions import check_code, has_code, requires

from . import lifecycle, science
from .models import LOCKED_STATUSES, Batch, BatchStatus, Organism, Reading, ReadingSource, Sample
from .serializers import (
    BatchSerializer, OrganismSerializer, ReadingSerializer, SampleSerializer,
)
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


# "current value" fields of a batch are measurements: changing them by hand needs the permission that records them
MEASURED_BY_READING = {"current_temperature", "current_ph", "dissolved_oxygen"}
MEASURED_BY_SAMPLE = {"substrate_concentration", "biomass_concentration"}


def _check_initial_status(user, status_value) -> None:
    """A new batch is only planned; creating it already running or finished needs that permission too."""
    if status_value in (BatchStatus.PREPARED, BatchStatus.ACTIVE, BatchStatus.PAUSED, BatchStatus.DOWNSTREAM, BatchStatus.RELEASED):
        if status_value in (BatchStatus.ACTIVE, BatchStatus.PAUSED):
            check_code(user, "batch.operate")      # who is not allowed gets 403 first; whoever is allowed is told how to do it properly
        raise ValidationError({"status": [f"A new batch cannot be created as {BatchStatus(status_value).label}: create it Planned, "
                                          "record the upstream checklist (media, sterilisation, seed train, probe calibration, strain), then start it. "
                                          "Only finished history (Completed or Aborted) can be imported directly."]})
    if status_value == BatchStatus.COMPLETED:
        check_code(user, "batch.complete")
    elif status_value and status_value != BatchStatus.PLANNED:
        check_code(user, "batch.operate")


class BatchViewSet(viewsets.ModelViewSet):
    """CRUD viewset for fermentation batches with search, filters, and role permissions."""

    serializer_class = BatchSerializer

    def get_permissions(self):
        write = {"create": ("batch.create",), "destroy": ("batch.delete",)}.get(
            self.action, ("batch.edit_setpoints", "batch.operate", "batch.complete", "batch.reopen", "downstream.record", "batch.release"))
        return [IsAuthenticated(), requires(read="batch.view", any_of=write)()]

    def get_queryset(self):
        queryset = Batch.objects.select_related("created_by").all()
        params = self.request.query_params
        # The golden reference runs are the data behind the envelope, not work to be done: the LIST leaves them out unless asked
        # (?include_reference=true). Opening one by id, the analytics and the envelope are unchanged.
        if self.action == "list" and params.get("include_reference", "").lower() not in ("1", "true", "yes"):
            queryset = queryset.filter(is_golden=False)

        search = params.get("search", "").strip()
        if search:
            queryset = queryset.filter(
                Q(batch_code__icontains=search)
                | Q(name__icontains=search)
                | Q(organism__icontains=search)
            )

        if params.get("mine", "").strip().lower() in ("1", "true", "yes"):
            queryset = queryset.filter(created_by=self.request.user)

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
        _check_initial_status(self.request.user, serializer.validated_data.get("status"))
        serializer.save(created_by=self.request.user)

    def perform_update(self, serializer):
        """Each kind of change needs its own permission: operate, complete, reopen, measured values, or edit (everything else)."""
        batch, data = serializer.instance, serializer.validated_data
        old, new = batch.status, data.get("status", batch.status)
        if new != old:
            lifecycle.check_transition(self.request.user, batch, new)   # allowed step? permission? gates met?
        reopening = new != old and lifecycle.TRANSITIONS.get((old, new)) == "batch.reopen"
        reason = " ".join(str(self.request.data.get("reason", "")).split())
        if reopening and len(reason) < 3:          # permission and state were checked first (403/400); then the reason
            raise ValidationError({"reason": ["Say why the batch is being reopened (a few words): it is stored with the activity record."]})
        changed = {k for k, v in data.items() if k != "status" and getattr(batch, k) != v}
        if changed & MEASURED_BY_READING:
            check_code(self.request.user, "reading.add")
        if changed & MEASURED_BY_SAMPLE:
            check_code(self.request.user, "sample.manage")
        if changed - MEASURED_BY_READING - MEASURED_BY_SAMPLE:
            check_code(self.request.user, "batch.edit_setpoints")
        if changed & (MEASURED_BY_READING | MEASURED_BY_SAMPLE) and batch.status in (BatchStatus.PLANNED, BatchStatus.PREPARED):
            raise ValidationError({"detail": "This batch has not started yet: measured values (current temperature, pH, DO, substrate, biomass) "
                                             "can only change once it is Running. Edit the setpoints instead."})
        serializer.save()
        if reopening:
            from core.models import ActivityLog
            ActivityLog.objects.create(user=self.request.user, action="batch_reopened",
                                       text=f"Reopened {batch.batch_code} ({lifecycle.LABELS.get(old, old)} to {lifecycle.LABELS.get(new, new)}): {reason}"[:200])
        if new != old and new == BatchStatus.RELEASED:      # the QC sign-off that releases the batch is recorded with name and time
            who = self.request.user
            Batch.objects.filter(pk=batch.pk).update(released_by=who, released_by_name=who.full_name or who.email, released_at=timezone.now())
            batch.refresh_from_db()
        elif new != old and old == BatchStatus.RELEASED:
            Batch.objects.filter(pk=batch.pk).update(released_by=None, released_by_name="", released_at=None)


class DashboardSummaryView(APIView):
    """Aggregate fermentation KPIs and chart series for the dashboard."""

    permission_classes = [IsAuthenticated, requires(read="batch.view")]

    def get(self, request):
        batches = Batch.objects.filter(is_golden=False)   # reference runs are not production batches
        total = batches.count()

        status_counts_qs = batches.values("status").annotate(count=Count("id"))
        status_breakdown = {choice: 0 for choice in BatchStatus.values}
        for row in status_counts_qs:
            status_breakdown[row["status"]] = row["count"]


        recent = list(batches.order_by("-created_at", "-id")[:10])
        # the trend charts plot measured values: a Planned or Prepared batch has none yet, so it is left out of them
        recent_chronological = [b for b in reversed(recent) if b.status not in (BatchStatus.PLANNED, BatchStatus.PREPARED)]

        return Response(
            {
                "total_batches": total,
                "active_batches": status_breakdown[BatchStatus.ACTIVE],
                "completed_batches": status_breakdown[BatchStatus.COMPLETED],
                "planned_batches": status_breakdown[BatchStatus.PLANNED],
                "paused_batches": status_breakdown[BatchStatus.PAUSED],
                "aborted_batches": status_breakdown[BatchStatus.ABORTED],
                "status_breakdown": status_breakdown,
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
    """Upload and validate a batch photo."""

    permission_classes = [IsAuthenticated, requires(any_of=("batch.create", "batch.edit_setpoints"))]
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


def _float_or_zero(v) -> float:
    try:
        return float(v)
    except (TypeError, ValueError):
        return 0.0


class BatchCsvImportView(APIView):
    """Import fermentation batches from a validated CSV file."""

    permission_classes = [IsAuthenticated, requires(write="batch.create")]
    parser_classes = [MultiPartParser, FormParser]

    def post(self, request):
        uploaded = request.FILES.get("file")
        rows = parse_and_validate_csv(uploaded)
        created_batches = []
        row_errors = []

        with transaction.atomic():
            for idx, row in enumerate(rows, start=2):
                _check_initial_status(request.user, str(row.get("status", "")).strip().lower())
                imported_product = _float_or_zero(row.pop("product_yield", 0))
                serializer = BatchSerializer(data=row)
                if serializer.is_valid():
                    batch = serializer.save(created_by=request.user)
                    records_samples = has_code(request.user, "sample.manage")
                    finished = batch.status in (BatchStatus.COMPLETED, BatchStatus.ABORTED)
                    if records_samples and finished:
                        batch.product_yield = imported_product
                        batch.save(update_fields=["product_yield"])
                    created_batches.append(batch)
                    # Imported FINISHED history (Completed / Aborted) carries its first reading and sample. A Planned batch has not started:
                    # nothing was measured, so nothing is recorded (the row's values are just its starting state).
                    if not finished:
                        continue
                    if has_code(request.user, "reading.add"):
                        Reading.objects.create(
                            batch=batch, time_h=0.0, temperature_c=batch.current_temperature, ph=batch.current_ph,
                            do_pct=batch.dissolved_oxygen, source=ReadingSource.CSV,
                        )
                    if records_samples:
                        Sample.objects.create(
                            batch=batch, time_h=0.0, biomass_g_l=batch.biomass_concentration, biomass_method="DCW",
                            substrate_g_l=batch.substrate_concentration, product_g_l=imported_product, method_note="CSV batch import",
                        )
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


READING_CSV_COLUMNS = {"time_h", "temperature_c", "ph", "do_pct"}
SAMPLE_CSV_COLUMNS = {"time_h"}
MAX_BULK_READINGS = 500


def _run_afie(batch: Batch) -> None:
    """Evaluate the AFIE Layer 1 rules on newly added readings (advisory alerts only; never changes the batch)."""
    from intelligence.afie_l1 import evaluate_new_readings

    evaluate_new_readings(batch)


def _sample_dup_message(time_h) -> str:
    t = f"{float(time_h):g}"
    return f"A sample at {t} h already exists for this batch. Edit that sample or use a different time."


def _check_sample_times(batch: Batch, rows, exclude_id=None) -> None:
    """Reject a time_h that already has a sample on this batch (or repeats inside one request)."""
    taken = set(batch.samples.exclude(pk=exclude_id).values_list("time_h", flat=True)) if exclude_id else set(batch.samples.values_list("time_h", flat=True))
    for r in rows:
        t = r.get("time_h") if isinstance(r, dict) else None
        if t is None:
            continue
        if float(t) in taken:
            raise ValidationError({"time_h": [_sample_dup_message(t)]})
        taken.add(float(t))


SAMPLES_LOCKED_MESSAGE = "Reopen the batch to change samples."


def _require_open_batch(batch: Batch) -> None:
    """A Completed batch keeps its samples and frozen KPIs untouched: no add, edit or delete until it is reopened."""
    from .models import BatchStatus as _BS

    from .models import LOCKED_STATUSES

    if batch.status in LOCKED_STATUSES:
        raise ValidationError({"detail": SAMPLES_LOCKED_MESSAGE})


NOT_STARTED_MESSAGE = "This batch has not started yet: {what} can only be recorded while it is Running (or Paused). Start the batch first."
RUN_OVER_MESSAGE = {"completed": "The run is over: {what} are locked. Reopen the batch to change them.",
                    "downstream": "The run is over: {what} are locked. Reopen the batch to change them.",
                    "released": "The batch is released: {what} are final.",
                    "aborted": "The batch was aborted: {what} can no longer be added."}


def _require_running(batch: Batch, what: str) -> None:
    """New readings and lab samples exist only while the culture is in the fermenter: Running or Paused.
    Before the start there is nothing to measure; after the end the data is locked. Enforced here, whatever the client shows."""
    if batch.status in (BatchStatus.PLANNED, BatchStatus.PREPARED):
        raise ValidationError({"detail": NOT_STARTED_MESSAGE.format(what=what)})
    if batch.status in RUN_OVER_MESSAGE:
        if what == "lab samples" and batch.status in LOCKED_STATUSES:
            raise ValidationError({"detail": SAMPLES_LOCKED_MESSAGE})
        raise ValidationError({"detail": RUN_OVER_MESSAGE[batch.status].format(what=what)})


def _after_sample_change(batch: Batch) -> None:
    """Phase and the card values follow the samples (open batches only; completed ones are locked)."""
    batch.refresh_current()


class _SeriesView(APIView):
    """List (all roles) or add (Operator/Admin) rows of a per-batch series; POST takes one object or a list of up to 500."""

    serializer_class = None
    model = None
    related = ""
    extra = {}

    def get(self, request, pk: int):
        batch = get_object_or_404(Batch, pk=pk)
        qs = getattr(batch, self.related).all()
        since = request.query_params.get("since_h", "").strip()
        if since:
            try:
                qs = qs.filter(time_h__gt=float(since))
            except ValueError:
                raise ValidationError({"since_h": "Must be a number (hours)."})
        data = self.serializer_class(qs, many=True).data
        return Response({"batch_id": batch.id, "count": len(data), "results": data})

    def post(self, request, pk: int):
        batch = get_object_or_404(Batch, pk=pk)
        _require_running(batch, "lab samples" if self.related == "samples" else "readings")
        many = isinstance(request.data, list)
        if many and len(request.data) > MAX_BULK_READINGS:
            raise ValidationError({"detail": f"At most {MAX_BULK_READINGS} rows per request."})
        serializer = self.serializer_class(data=request.data, many=many)
        serializer.is_valid(raise_exception=True)
        if self.related == "samples":
            _check_sample_times(batch, serializer.validated_data if many else [serializer.validated_data])
        with transaction.atomic():
            serializer.save(batch=batch, **self.extra)
        batch.refresh_current()
        _run_afie(batch)   # a late sample on a completed batch leaves the frozen KPIs as they were
        return Response(serializer.data, status=status.HTTP_201_CREATED)


class BatchReadingsView(_SeriesView):
    permission_classes = [IsAuthenticated, requires(read="batch.view", write="reading.add")]
    serializer_class = ReadingSerializer
    related = "online_readings"


class BatchSamplesView(_SeriesView):
    permission_classes = [IsAuthenticated, requires(read="batch.view", write="sample.manage")]
    serializer_class = SampleSerializer
    related = "samples"


class BatchSampleDetailView(APIView):
    """Read (batch.view), edit (sample.manage) or delete (sample.delete) one sample of a batch."""

    serializer_class = SampleSerializer

    def get_permissions(self):
        write = "sample.delete" if self.request.method == "DELETE" else "sample.manage"
        return [IsAuthenticated(), requires(read="batch.view", write=write)()]

    def _get(self, pk, sid):
        batch = get_object_or_404(Batch, pk=pk)
        return batch, get_object_or_404(Sample, pk=sid, batch=batch)

    def get(self, request, pk: int, sid: int):
        _, sample = self._get(pk, sid)
        return Response(SampleSerializer(sample).data)

    def patch(self, request, pk: int, sid: int):
        batch, sample = self._get(pk, sid)
        _require_open_batch(batch)
        ser = SampleSerializer(sample, data=request.data, partial=True)
        ser.is_valid(raise_exception=True)
        if "time_h" in ser.validated_data:
            _check_sample_times(batch, [ser.validated_data], exclude_id=sample.pk)
        merged = {k: ser.validated_data.get(k, getattr(sample, k)) for k in ("biomass_g_l", "od600", "substrate_g_l", "product_g_l")}
        if all(v is None for v in merged.values()):
            raise ValidationError({"detail": "A sample needs at least one value (biomass, OD600, substrate or product)."})
        with transaction.atomic():
            ser.save()
        _after_sample_change(batch)
        return Response(SampleSerializer(sample).data)

    put = patch

    def delete(self, request, pk: int, sid: int):
        batch, sample = self._get(pk, sid)
        _require_open_batch(batch)
        sample.delete()
        _after_sample_change(batch)
        return Response(status=status.HTTP_204_NO_CONTENT)


class BatchSampleVerifyView(APIView):
    """QC sign-off of one sample (qc.verify). It changes no measured value, so Completed batches can be signed off too."""

    permission_classes = [IsAuthenticated, requires(write="qc.verify")]
    serializer_class = SampleSerializer

    def post(self, request, pk: int, sid: int):
        with transaction.atomic():
            sample = get_object_or_404(Sample.objects.select_for_update(), pk=sid, batch_id=pk)
            if not sample.qc_verified:   # the first sign-off stands: verifying again changes nothing
                sample.qc_verified_by = request.user
                sample.qc_verified_by_name = request.user.full_name or request.user.email
                sample.qc_verified_at = timezone.now()
                sample.qc_rejected_by, sample.qc_rejected_by_name, sample.qc_rejected_at, sample.qc_reject_reason = None, "", None, ""   # the latest decision stands
                sample.save(update_fields=["qc_verified_by", "qc_verified_by_name", "qc_verified_at", "qc_rejected_by", "qc_rejected_by_name",
                                           "qc_rejected_at", "qc_reject_reason", "updated_at"])
        return Response(SampleSerializer(sample).data)


class _SeriesCsvView(APIView):
    parser_classes = [MultiPartParser, FormParser]
    serializer_class = None
    model = None
    required = set()
    extra = {}

    def post(self, request, pk: int):
        batch = get_object_or_404(Batch, pk=pk)
        _require_running(batch, "lab samples" if self.model is Sample else "readings")
        rows = parse_and_validate_csv(request.FILES.get("file"), required_cols=self.required, max_rows=MAX_BULK_READINGS)
        errors, objs = [], []
        for idx, row in enumerate(rows, start=2):
            row = {k: v for k, v in row.items() if v not in (None, "")}
            ser = self.serializer_class(data=row)
            if ser.is_valid():
                objs.append(self.model(batch=batch, **ser.validated_data, **self.extra))
            else:
                errors.append({"row": idx, "errors": ser.errors})
        if errors:
            raise ValidationError({"rows": errors})
        if self.model is Sample:
            _check_sample_times(batch, [{"time_h": o.time_h} for o in objs])
        self.model.objects.bulk_create(objs)
        batch.refresh_current()

        _run_afie(batch)
        return Response({"created_count": len(objs)}, status=status.HTTP_201_CREATED)


class BatchReadingsCsvImportView(_SeriesCsvView):
    permission_classes = [IsAuthenticated, requires(write="reading.add")]
    """CSV columns: time_h, temperature_c, ph, do_pct (and optional agitation_rpm). All-or-nothing."""

    serializer_class = ReadingSerializer
    model = Reading
    required = READING_CSV_COLUMNS
    extra = {"source": ReadingSource.CSV}


class BatchSamplesCsvImportView(_SeriesCsvView):
    permission_classes = [IsAuthenticated, requires(write="sample.manage")]
    """CSV columns: time_h plus any of biomass_g_l, od600, substrate_g_l, product_g_l, biomass_method, method_note. All-or-nothing."""

    serializer_class = SampleSerializer
    model = Sample
    required = SAMPLE_CSV_COLUMNS


ALERT_LIMIT_FIELDS = {"t_min", "t_max", "ph_min", "ph_max", "do_min", "do_alerts"}


class OrganismViewSet(viewsets.ModelViewSet):
    """Organism presets: everyone reads, organism.manage edits; alert.thresholds edits only the alert limit fields."""

    queryset = Organism.objects.all()
    serializer_class = OrganismSerializer

    def get_permissions(self):
        if self.request.method in ("GET", "HEAD", "OPTIONS"):
            return [IsAuthenticated()]
        if self.request.method in ("PATCH", "PUT"):
            return [IsAuthenticated(), requires(any_of=("organism.manage", "alert.thresholds"))()]
        return [IsAuthenticated(), requires(write="organism.manage")()]

    def perform_update(self, serializer):
        preset = serializer.instance
        changed = {k for k, v in serializer.validated_data.items() if getattr(preset, k) != v}
        if changed - ALERT_LIMIT_FIELDS:
            check_code(self.request.user, "organism.manage")
        serializer.save()


def _batch_science(batch: Batch, points: list[science.Point]) -> dict:
    return {
        "kpis": science.batch_kpis(batch),
        "spec": science.spec_kpis(points, batch.target_temperature, batch.target_ph, science.do_min_for(batch.organism)),
    }


class BatchLifecycleView(APIView):
    """The stepper for one batch: where it is, what the next steps are, who may take them and what blocks them."""

    permission_classes = [IsAuthenticated, requires(read="batch.view")]

    def get(self, request, pk: int):
        batch = get_object_or_404(Batch, pk=pk)
        return Response({"batch_id": batch.id, "batch_code": batch.batch_code, **lifecycle.describe(batch, request.user)})


class BatchKpiView(APIView):
    """Yield KPIs (with units), % time in spec and setpoint deviation computed from one batch's readings."""

    permission_classes = [IsAuthenticated, requires(read="batch.view")]

    def get(self, request, pk: int):
        batch = get_object_or_404(Batch, pk=pk)
        points = science.batch_points(batch)
        return Response(
            {
                "batch_id": batch.id,
                "batch_code": batch.batch_code,
                "organism": batch.organism,
                "is_golden": batch.is_golden,
                "units": science.KPI_UNITS,
                **_batch_science(batch, points),
            }
        )


class GlossaryView(APIView):
    """Definitions of every KPI shown in the apps (single source of truth for web and Android)."""

    permission_classes = [IsAuthenticated]

    def get(self, request):
        return Response({"terms": science.GLOSSARY, "spec": science.DEFAULT_SPEC})


def best_past_batch(batches, exclude_id=None):
    """The completed batch with the highest final titre among `batches` (same organism); None when there is none."""
    best = None
    for b in batches:
        if b.status not in (BatchStatus.COMPLETED, BatchStatus.DOWNSTREAM, BatchStatus.RELEASED) or b.id == exclude_id:
            continue
        titre = science.batch_kpis(b).get("titre")
        if titre is not None and (best is None or titre > best["titre"]):
            best = {"id": b.id, "batch_code": b.batch_code, "titre": titre, "unit": "g/L"}
    return best


class BatchGoldenCompareView(APIView):
    """Biomass X (g/L) trajectory of this batch over the best past completed batch of the same organism (highest titre)."""

    permission_classes = [IsAuthenticated, requires(read="batch.view")]

    def get(self, request, pk: int):
        batch = get_object_or_404(Batch.objects.select_related("organism_ref"), pk=pk)
        variable = request.query_params.get("variable", "biomass_g_l").strip() or "biomass_g_l"
        if variable not in science.PLOT_VARIABLES:
            raise ValidationError({"variable": f"Unsupported variable. Use one of: {', '.join(science.PLOT_VARIABLES)}."})
        peers = Batch.objects.select_related("organism_ref").filter(organism_ref=batch.organism_ref) if batch.organism_ref else Batch.objects.filter(organism__iexact=batch.organism)
        best = best_past_batch(list(peers), exclude_id=batch.id)
        own = science.batch_points(batch)
        other = science.batch_points(Batch.objects.get(pk=best["id"])) if best else []
        max_h = max([p.t for p in own] + [p.t for p in other] + [0.0])
        hours = science.time_grid(max_h)
        return Response({
            "batch_id": batch.id, "variable": variable, "unit": science.PLOT_VARIABLES[variable], "hours": hours,
            "current": science.interpolate(own, variable, hours), "best_batch": best,
            "best": science.interpolate(other, variable, hours) if best else None,
            "note": "Best = completed batch of the same organism with the highest final titre.",
        })


def _mean(vals):
    vals = [v for v in vals if v is not None]
    return (round(sum(vals) / len(vals), 3), len(vals)) if vals else (None, 0)


class DashboardAnalyticsView(APIView):
    """KPIs grouped by organism (never averaged across organisms) and trajectories vs the golden envelope.

    ?variable= one of temperature, ph, dissolved_oxygen, od600, glucose_g_l, product_g_l (default product_g_l).
    """

    permission_classes = [IsAuthenticated, requires(read="batch.view")]

    def get(self, request):
        variable = request.query_params.get("variable", "product_g_l").strip() or "product_g_l"
        if variable not in science.PLOT_VARIABLES:
            raise ValidationError({"variable": f"Unsupported variable. Use one of: {', '.join(science.PLOT_VARIABLES)}."})

        batches = list(Batch.objects.prefetch_related("online_readings", "samples").select_related("organism_ref").order_by("organism", "-is_golden", "batch_code"))
        groups: dict[str, list] = {}
        for b in batches:   # grouped by organism preset when linked, else by the normalised free-text name: never mixed
            key = b.organism_ref.name.lower() if b.organism_ref else b.organism.strip().lower()
            groups.setdefault(key, []).append(b)

        organisms = []
        for _, members in sorted(groups.items()):
            loaded = [(b, science.batch_points(b)) for b in members]
            max_h = max((pts[-1].t for _, pts in loaded if pts), default=0.0)
            hours = science.time_grid(max_h)
            gold_series = [
                science.interpolate(pts, variable, hours) for b, pts in loaded if b.is_golden and pts
            ]
            entries = []
            for b, pts in loaded:
                sci = _batch_science(b, pts)
                entries.append(
                    {
                        "id": b.id, "batch_code": b.batch_code, "name": b.name, "status": b.status,
                        "is_golden": b.is_golden, "target_temperature": b.target_temperature,
                        "target_ph": b.target_ph, "has_readings": bool(pts),
                        **sci, "series": science.interpolate(pts, variable, hours),
                    }
                )
            prod = [e for e in entries if not e["is_golden"] and e["has_readings"]]
            summary = {}
            for key, unit in (
                ("yp_s", "g/g"), ("yx_s", "g/g"), ("titre", "g/L"), ("productivity", "g/L/h"), ("pct_of_theoretical", "%"),
                ("substrate_conversion_pct", "%"), ("max_mu_obs", "1/h"), ("doubling_time_h", "h"),
            ):
                m, n = _mean([e["kpis"][key] for e in prod])
                summary[key] = {"mean": m, "n": n, "unit": unit}
            for key, unit in (
                ("pct_in_spec_overall", "%"), ("pct_in_spec_temperature", "%"), ("pct_in_spec_ph", "%"),
                ("pct_in_spec_dissolved_oxygen", "%"), ("mean_abs_dev_temperature", "deg C"), ("mean_abs_dev_ph", "pH"),
            ):
                m, n = _mean([e["spec"][key] for e in prod])
                summary[key] = {"mean": m, "n": n, "unit": unit}
            ref = members[0].organism_ref
            best = best_past_batch([b for b, _ in loaded])
            organisms.append(
                {
                    "organism": ref.name if ref else members[0].organism.strip(),
                    "product": ref.product_name if ref else "",
                    "theoretical_yps": ref.theoretical_yps if ref else None,
                    "best_batch": best,
                    "batch_count": len(members),
                    "golden_count": sum(1 for b in members if b.is_golden),
                    "summary": summary,
                    "hours": hours,
                    "envelope": science.envelope(gold_series) if gold_series else None,
                    "batches": entries,
                }
            )
        return Response(
            {"variable": variable, "unit": science.PLOT_VARIABLES[variable], "spec": science.DEFAULT_SPEC, "organisms": organisms}
        )


class IgnoreClientContentNegotiation(BaseContentNegotiation):
    """The report is always a PDF whatever the client's Accept header says (no 406 for any client)."""

    def select_parser(self, request, parsers):
        return parsers[0] if parsers else None

    def select_renderer(self, request, renderers, format_suffix=None):
        return renderers[0], renderers[0].media_type


class BatchReportView(APIView):
    """PDF report of one batch. Every signed-in role (Viewer included) can download it; it is generated on demand.

    Content negotiation is skipped: the success response is a plain HttpResponse (application/pdf), only errors
    (401/403/404) are rendered as JSON, and neither depends on the Accept header."""

    permission_classes = [IsAuthenticated, requires(read="report.generate")]
    content_negotiation_class = IgnoreClientContentNegotiation
    renderer_classes = [JSONRenderer]

    def get(self, request, pk: int):
        import re

        from django.http import HttpResponse

        from .report import build_report

        batch = get_object_or_404(Batch.objects.select_related("organism_ref", "created_by"), pk=pk)
        pdf = build_report(batch, request.user)
        safe = re.sub(r"[^A-Za-z0-9._-]+", "_", batch.batch_code) or f"batch-{batch.id}"
        resp = HttpResponse(pdf, content_type="application/pdf")
        resp["Content-Disposition"] = f'attachment; filename="ferovia-report-{safe}.pdf"'
        resp["Cache-Control"] = "no-store"
        return resp
