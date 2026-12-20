"""API for downstream processing, final product QC, sample rejection, release and traceability."""

from django.db import transaction
from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework import serializers
from rest_framework.exceptions import ValidationError
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from core.permissions import requires

from . import downstream
from .downstream import DownstreamStep, ORDER, ProductQC
from .models import Batch, BatchStatus, Sample

TOL = 1e-9
NOT_OPEN = "Downstream records can only be changed while the batch is in Downstream. Release and reopen are Admin/QC decisions."


def _name(user):
    return (user.full_name or user.email) if user else ""


def _step_out(s):
    return {"kind": s.kind, "input_g": s.input_g, "output_g": s.output_g, "yield_pct": s.yield_pct, "note": s.note,
            "operator": s.recorded_by_name, "recorded_at": s.recorded_at}


class StepSerializer(serializers.Serializer):
    input_g = serializers.FloatField(min_value=0.001, max_value=1e9)
    output_g = serializers.FloatField(min_value=0, max_value=1e9)
    note = serializers.CharField(max_length=300, required=False, allow_blank=True)

    def validate(self, a):
        if a["output_g"] > a["input_g"] + TOL:
            raise serializers.ValidationError({"output_g": "The output cannot be larger than the input: a step cannot create product, so its yield cannot exceed 100 %."})
        return a


def snapshot(batch, user=None):
    casc = downstream.cascade(batch)
    try:
        pq = batch.product_qc
        qc = {"purity_pct": pq.purity_pct, "potency_value": pq.potency_value, "potency_unit": pq.potency_unit, "notes": pq.notes,
              "entered_by": pq.recorded_by_name, "recorded_at": pq.recorded_at}
    except ProductQC.DoesNotExist:
        qc = None
    blockers = downstream.release_blockers(batch)
    return {"batch_id": batch.id, "status": batch.status, "editable": batch.status == BatchStatus.DOWNSTREAM, **casc,
            "product_qc": qc, "release_blockers": blockers, "ready_to_release": not blockers,
            "released": batch.status == BatchStatus.RELEASED, "released_by": batch.released_by_name,
            "released_at": batch.released_at}


class DownstreamView(APIView):
    permission_classes = [IsAuthenticated, requires(read="batch.view")]

    def get(self, request, pk: int):
        return Response(snapshot(get_object_or_404(Batch, pk=pk), request.user))


class DownstreamStepView(APIView):
    permission_classes = [IsAuthenticated, requires(write="downstream.record")]

    def put(self, request, pk: int, kind: str):
        if kind not in ORDER:
            raise ValidationError({"kind": [f"Unknown step. Use one of: {', '.join(ORDER)}."]})
        with transaction.atomic():
            batch = get_object_or_404(Batch.objects.select_for_update(), pk=pk)
            if batch.status != BatchStatus.DOWNSTREAM:
                raise ValidationError({"status": [NOT_OPEN]})
            ser = StepSerializer(data=request.data)
            ser.is_valid(raise_exception=True)
            d = ser.validated_data
            recorded = {s.kind: s for s in batch.downstream_steps.all()}
            i = ORDER.index(kind)
            # the product entering a step cannot be more than what the step before it delivered (or what the fermenter held)
            if i == 0:
                held = downstream.fermentation_quantity(batch)["quantity_g"]
                if held is not None and d["input_g"] > held + TOL:
                    raise ValidationError({"input_g": [f"Harvest cannot take in more than the fermenter held: {held:g} g (titre x volume)."]})
            else:
                prev = recorded.get(ORDER[i - 1])
                if prev is None:
                    raise ValidationError({"kind": [f"Record {downstream.LABELS[ORDER[i - 1]]} first: the steps follow one another."]})
                if d["input_g"] > prev.output_g + TOL:
                    raise ValidationError({"input_g": [f"The input cannot be more than {downstream.LABELS[prev.kind]} delivered: {prev.output_g:g} g."]})
            nxt = recorded.get(ORDER[i + 1]) if i + 1 < len(ORDER) else None
            if nxt and nxt.input_g > d["output_g"] + TOL:
                raise ValidationError({"output_g": [f"The next step already took in {nxt.input_g:g} g, which this output could not supply."]})
            DownstreamStep.objects.update_or_create(batch=batch, kind=kind, defaults={
                **d, "note": d.get("note", ""), "recorded_by": request.user, "recorded_by_name": _name(request.user), "recorded_at": timezone.now()})
        return Response(snapshot(batch, request.user))


class ProductQCSerializer(serializers.Serializer):
    purity_pct = serializers.FloatField(min_value=0, max_value=100)
    potency_value = serializers.FloatField(min_value=0, max_value=1e9)
    potency_unit = serializers.CharField(max_length=20, required=False, default="IU/mg")
    notes = serializers.CharField(max_length=300, required=False, allow_blank=True, default="")


class ProductQCView(APIView):
    permission_classes = [IsAuthenticated, requires(write="product_qc.enter")]

    def put(self, request, pk: int):
        batch = get_object_or_404(Batch, pk=pk)
        if batch.status != BatchStatus.DOWNSTREAM:
            raise ValidationError({"status": ["Final product QC is entered while the batch is in Downstream."]})
        ser = ProductQCSerializer(data=request.data)
        ser.is_valid(raise_exception=True)
        ProductQC.objects.update_or_create(batch=batch, defaults={**ser.validated_data, "recorded_by": request.user,
                                                                  "recorded_by_name": _name(request.user), "recorded_at": timezone.now()})
        return Response(snapshot(batch, request.user))


class SampleRejectView(APIView):
    """QC rejects a sample with a reason (sample.reject). A rejected sample no longer counts as verified, and the other way round."""

    permission_classes = [IsAuthenticated, requires(write="sample.reject")]

    def post(self, request, pk: int, sid: int):
        reason = str(request.data.get("reason", "")).strip()
        if len(reason) < 3:
            raise ValidationError({"reason": ["Say why the sample is rejected (at least a few words)."]})
        if len(reason) > 300:
            raise ValidationError({"reason": ["At most 300 characters."]})
        with transaction.atomic():
            sample = get_object_or_404(Sample.objects.select_for_update().select_related("batch"), pk=sid, batch_id=pk)
            if sample.batch.status == BatchStatus.RELEASED:
                raise ValidationError({"status": ["The batch is released: its samples can no longer be changed."]})
            sample.qc_verified_by, sample.qc_verified_by_name, sample.qc_verified_at = None, "", None
            sample.qc_rejected_by, sample.qc_rejected_by_name = request.user, _name(request.user)
            sample.qc_rejected_at, sample.qc_reject_reason = timezone.now(), reason
            sample.save(update_fields=["qc_verified_by", "qc_verified_by_name", "qc_verified_at", "qc_rejected_by", "qc_rejected_by_name",
                                       "qc_rejected_at", "qc_reject_reason", "updated_at"])
        from .serializers import SampleSerializer
        return Response(SampleSerializer(sample).data)


class TraceView(APIView):
    permission_classes = [IsAuthenticated, requires(read="batch.view")]

    def get(self, request, pk: int):
        return Response(downstream.trace(get_object_or_404(Batch, pk=pk)))
