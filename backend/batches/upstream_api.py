"""API for the upstream records: GET the checklist, PUT each record (one per batch; the probe calibration one per probe)."""

from django.db import transaction
from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework import serializers
from rest_framework.exceptions import ValidationError
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from core.permissions import requires

from . import upstream
from .models import Batch, BatchStatus
from .upstream import (MediaComponent, MediaRecord, ProbeCalibration, ProbeKind, SeedTrain, SterilisationRecord, StrainReference,
                       calculated_f0)

EDITABLE = (BatchStatus.PLANNED, BatchStatus.PREPARED)
LOCKED_MESSAGE = "Upstream records are locked once the batch has started. An Admin can reopen the batch."


def _who(rec):
    u = rec.recorded_by
    return (u.full_name or u.email) if u else ""


class _Out(serializers.ModelSerializer):
    recorded_by_name = serializers.SerializerMethodField()

    def get_recorded_by_name(self, obj):
        return _who(obj)


class ComponentSerializer(serializers.ModelSerializer):
    name = serializers.CharField(max_length=120)
    lot_number = serializers.CharField(max_length=60, allow_blank=False)

    class Meta:
        model = MediaComponent
        fields = ["id", "name", "quantity", "unit", "lot_number"]
        read_only_fields = ["id"]


class MediaSerializer(_Out):
    components = ComponentSerializer(many=True)

    class Meta:
        model = MediaRecord
        fields = ["id", "medium_name", "notes", "components", "recorded_by_name", "recorded_at"]
        read_only_fields = ["id", "recorded_by_name", "recorded_at"]

    def validate_components(self, value):
        if not value:
            raise serializers.ValidationError("Add at least one recipe component, each with a raw-material lot number.")
        if len(value) > 60:
            raise serializers.ValidationError("At most 60 components.")
        return value


class SterilisationSerializer(_Out):
    f0_value = serializers.FloatField(required=False, min_value=0)
    sterilised_at = serializers.DateTimeField(required=False)

    class Meta:
        model = SterilisationRecord
        fields = ["id", "temperature_c", "hold_minutes", "f0_value", "f0_source", "sterilised_at", "recorded_by_name", "recorded_at"]
        read_only_fields = ["id", "f0_source", "recorded_by_name", "recorded_at"]

    def validate_sterilised_at(self, value):
        if value > timezone.now() + timezone.timedelta(minutes=5):
            raise serializers.ValidationError("The sterilisation time cannot be in the future.")
        return value


class SeedTrainSerializer(_Out):
    parent_batch_code = serializers.CharField(source="parent_batch.batch_code", read_only=True, default=None)

    class Meta:
        model = SeedTrain
        fields = ["id", "parent_batch", "parent_batch_code", "seed_id", "inoculum_volume_ml", "od600", "age_hours", "recorded_by_name", "recorded_at"]
        read_only_fields = ["id", "recorded_by_name", "recorded_at"]
        extra_kwargs = {"parent_batch": {"required": False, "allow_null": True}, "seed_id": {"required": False, "allow_blank": True}}

    def validate(self, attrs):
        parent, seed_id = attrs.get("parent_batch"), (attrs.get("seed_id") or "").strip()
        if not parent and not seed_id:
            raise serializers.ValidationError("Give the parent batch or a seed ID, so the batch genealogy can be traced.")
        if parent and parent.pk == self.context["batch"].pk:
            raise serializers.ValidationError({"parent_batch": "A batch cannot be its own seed."})
        attrs["seed_id"] = seed_id
        return attrs


class CalibrationSerializer(_Out):
    class Meta:
        model = ProbeCalibration
        fields = ["id", "probe", "buffer_low", "buffer_high", "calibrated_on", "recorded_by_name", "recorded_at"]
        read_only_fields = ["id", "recorded_by_name", "recorded_at"]

    def validate_calibrated_on(self, value):
        if value > timezone.localdate():
            raise serializers.ValidationError("The calibration date cannot be in the future.")
        return value

    def validate(self, attrs):
        lo, hi, probe = attrs["buffer_low"], attrs["buffer_high"], attrs["probe"]
        if lo >= hi:
            raise serializers.ValidationError("The first buffer value must be lower than the second.")
        if probe == ProbeKind.PH and not (0 <= lo and hi <= 14):
            raise serializers.ValidationError("pH buffer values must be between 0 and 14.")
        if probe == ProbeKind.DO and not (0 <= lo <= 20 and 50 <= hi <= 150):
            raise serializers.ValidationError("DO calibration: zero point 0-20 % and span point 50-150 % (usually 0 and 100).")
        return attrs


class StrainSerializer(_Out):
    class Meta:
        model = StrainReference
        fields = ["id", "cell_bank_id", "passage_number", "notes", "recorded_by_name", "recorded_at"]
        read_only_fields = ["id", "recorded_by_name", "recorded_at"]

    def validate_cell_bank_id(self, value):
        if not value.strip():
            raise serializers.ValidationError("The cell bank ID is required.")
        return value.strip()


def snapshot(batch) -> dict:
    """Everything recorded upstream for `batch` plus the checklist (used by the API, the report and the traceability view)."""
    gaps = upstream.missing(batch)
    return {
        "batch_id": batch.id, "batch_code": batch.batch_code, "ready": not gaps, "missing": gaps, "checklist": upstream.checklist(batch),
        "editable": batch.status in EDITABLE,
        "media": _get(batch, "media", MediaSerializer), "sterilisation": _get(batch, "sterilisation", SterilisationSerializer),
        "seed_train": _get(batch, "seed_train", SeedTrainSerializer), "strain": _get(batch, "strain_ref", StrainSerializer),
        "calibrations": CalibrationSerializer(batch.calibrations.all(), many=True).data,
    }


def _get(batch, attr, ser):
    try:
        return ser(getattr(batch, attr), context={"batch": batch}).data
    except Exception:  # noqa: BLE001  (the reverse one-to-one does not exist yet)
        return None


class UpstreamView(APIView):
    """GET /api/batches/<id>/upstream/ : the records and the checklist (any role that can view batches)."""

    permission_classes = [IsAuthenticated, requires(read="batch.view")]

    def get(self, request, pk: int):
        return Response(snapshot(get_object_or_404(Batch, pk=pk)))


class _RecordView(APIView):
    """PUT one record (create or replace). Needs upstream.record, and the batch must not have started."""

    permission_classes = [IsAuthenticated, requires(read="batch.view", write="upstream.record")]
    kind = ""

    def put(self, request, pk: int):
        batch = get_object_or_404(Batch, pk=pk)
        if batch.status not in EDITABLE:
            raise ValidationError({"detail": LOCKED_MESSAGE})
        with transaction.atomic():
            self.save(request, batch)
        batch.refresh_from_db()
        return Response(snapshot(batch))

    def save(self, request, batch):  # pragma: no cover
        raise NotImplementedError


class MediaView(_RecordView):
    def save(self, request, batch):
        ser = MediaSerializer(data=request.data, context={"batch": batch})
        ser.is_valid(raise_exception=True)
        comps = ser.validated_data.pop("components")
        rec, _ = MediaRecord.objects.update_or_create(
            batch=batch, defaults={**ser.validated_data, "recorded_by": request.user, "recorded_at": timezone.now()})
        rec.components.all().delete()
        MediaComponent.objects.bulk_create([MediaComponent(media=rec, **c) for c in comps])


class _OneToOneView(_RecordView):
    serializer = None
    model = None

    def save(self, request, batch):
        ser = self.serializer(data=request.data, context={"batch": batch})
        ser.is_valid(raise_exception=True)
        self.model.objects.update_or_create(
            batch=batch, defaults={**self.extra(ser.validated_data), "recorded_by": request.user, "recorded_at": timezone.now()})

    def extra(self, data):
        return data


class SterilisationView(_OneToOneView):
    serializer, model = SterilisationSerializer, SterilisationRecord

    def extra(self, data):
        data = dict(data)
        if data.get("f0_value") is None:
            data["f0_value"], data["f0_source"] = calculated_f0(data["temperature_c"], data["hold_minutes"]), "calculated"
        else:
            data["f0_source"] = "measured"
        data.setdefault("sterilised_at", timezone.now())
        return data


class SeedTrainView(_OneToOneView):
    serializer, model = SeedTrainSerializer, SeedTrain


class StrainView(_OneToOneView):
    serializer, model = StrainSerializer, StrainReference


class CalibrationView(_RecordView):
    def save(self, request, batch):
        ser = CalibrationSerializer(data=request.data, context={"batch": batch})
        ser.is_valid(raise_exception=True)
        ProbeCalibration.objects.update_or_create(
            batch=batch, probe=ser.validated_data["probe"],
            defaults={**ser.validated_data, "recorded_by": request.user, "recorded_at": timezone.now()})
