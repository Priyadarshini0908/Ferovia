"""POST /api/ml/predict/ : predicted final titre and Yp/s (random forest) and an anomaly check (isolation forest).

Permission: ai.recommend (same as AFIE / AI advice). Nothing here writes data.
"""

from django.shortcuts import get_object_or_404
from rest_framework import serializers
from rest_framework.exceptions import ValidationError
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from batches.models import Batch, Organism
from core.permissions import requires

from . import ml_features as F
from . import ml_service


class MlPredictSerializer(serializers.Serializer):
    """Either a batch_id (its lab samples and readings are used) or a planned run (organism + s0, x0, temperature, duration)."""

    batch_id = serializers.IntegerField(required=False, allow_null=True)
    organism = serializers.CharField(required=False, max_length=120)
    s0 = serializers.FloatField(required=False, min_value=0.1, max_value=1000.0)
    x0 = serializers.FloatField(required=False, min_value=0.001, max_value=500.0)
    temperature = serializers.FloatField(required=False, min_value=-10.0, max_value=120.0)
    duration_hours = serializers.FloatField(required=False, min_value=0.5, max_value=500.0)


class MlPredictView(APIView):
    permission_classes = [IsAuthenticated, requires(write="ai.recommend")]
    serializer_class = MlPredictSerializer

    def post(self, request):
        ser = MlPredictSerializer(data=request.data)
        ser.is_valid(raise_exception=True)
        d = ser.validated_data
        notes = []
        observed = None
        if d.get("batch_id") is not None:
            batch = get_object_or_404(Batch.objects.select_related("organism_ref"), pk=d["batch_id"])
            try:
                resolved = F.batch_inputs(batch)
            except ValueError as exc:
                raise ValidationError({"detail": str(exc)})
            features, observed, source = resolved["features"], resolved["observed"], f"batch {batch.batch_code}: {resolved['samples_used']} lab samples, temperature = {resolved['temperature_source']}"
        else:
            missing = [k for k in ("organism", "s0", "x0", "temperature", "duration_hours") if d.get(k) is None]
            if missing:
                raise ValidationError({"detail": f"Send a batch_id, or all of: organism, s0, x0, temperature, duration_hours (missing: {', '.join(missing)})."})
            org = Organism.objects.filter(name__iexact=d["organism"].strip()).first()
            if org is None:
                raise ValidationError({"organism": "Unknown organism preset."})
            features = {"s0": d["s0"], "x0": d["x0"], "temperature": d["temperature"], "duration_h": d["duration_hours"], **F.organism_features(org)}
            source = "planned run entered by the user; kinetic parameters are the organism preset (typical defaults, not fitted)"
        for key, lo, hi in (("s0", 0.1, 1000), ("x0", 0.001, 500), ("duration_h", 0.5, 500)):
            if not lo <= features[key] <= hi:
                raise ValidationError({"detail": f"{key} = {features[key]:g} is outside the range the model accepts ({lo} to {hi})."})
        if not features["t_min"] <= features["temperature"] <= features["t_max"]:
            notes.append("The temperature is outside the organism's growth range; the prediction is an extrapolation.")
        try:
            result = ml_service.predict(features, observed)
            info = ml_service.model_info()
        except ml_service.MlUnavailable as exc:
            return Response({"detail": f"The prediction model is not available: {exc}"}, status=503)
        if observed is None:
            notes.append("No observed results were given, so no anomaly check was made.")
        elif result["anomaly"] is None:
            notes.append("The anomaly check needs a substrate decrease of at least 0.5 g/L between the first and last sample.")
        notes.append("The model is a surrogate of the Kinetic Simulator (Monod/Luedeking-Piret, no pH or oxygen effect) trained on simulated data with noise; see docs/ML_MODEL.md for its limits.")
        return Response({"inputs": {k: round(features[k], 4) for k in F.FEATURES}, "inputs_source": source, "observed": observed, **result, "model": info, "notes": notes})
