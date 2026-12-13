"""Views for Digital Twin, AFIE, AI Recommendations, and Alerts."""

from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework import generics, status
from rest_framework.exceptions import ValidationError
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from batches.models import Batch
from core.permissions import check_code, requires

from .afie import AFIE_RULES, evaluate_telemetry
from .ai_service import get_ai_yield_recommendation
from batches import science
from . import twin_v2
from .digital_twin import simulate_monod_rk4
from .models import Alert, AlertSeverity
from .serializers import (
    TwinWhatIfSerializer,
    AfieEvaluateSerializer,
    AiRecommendSerializer,
    AlertSerializer,
    DigitalTwinSimulateSerializer,
    TwinV2SimulateSerializer,
)


class DigitalTwinSimulateView(APIView):
    """Run Monod kinetics RK4 fermentation simulation."""

    permission_classes = [IsAuthenticated, requires(write="simulator.run")]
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

    permission_classes = [IsAuthenticated, requires(read="batch.view")]

    def get(self, request):
        return Response({"rules": AFIE_RULES}, status=status.HTTP_200_OK)


class AfieEvaluateView(APIView):
    """Evaluate batch or ad-hoc telemetry against AFIE rules."""

    permission_classes = [IsAuthenticated, requires(write="ai.recommend")]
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
            check_code(request.user, "ai.recommend")
            for finding in evaluation["findings"]:
                alert = Alert.objects.create(batch=batch, **finding)
                created_alert_ids.append(alert.id)

        evaluation["batch_id"] = batch.id if batch else None
        evaluation["created_alert_ids"] = created_alert_ids
        return Response(evaluation, status=status.HTTP_200_OK)


class AiRecommendView(APIView):
    """Generate AI yield recommendations via Claude API or deterministic fallback."""

    permission_classes = [IsAuthenticated, requires(write="ai.recommend")]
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
    permission_classes = [IsAuthenticated, requires(read="batch.view")]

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

        state = params.get("state", "").strip()
        if state:
            if state not in ("open", "closed"):
                raise ValidationError({"state": "Must be 'open' or 'closed'."})
            queryset = queryset.filter(state=state)

        batch_id = params.get("batch", "").strip()
        if batch_id:
            if not batch_id.isdigit():
                raise ValidationError({"batch": "Batch id must be an integer."})
            queryset = queryset.filter(batch_id=int(batch_id))

        return queryset


class AfieEvaluateBatchView(APIView):
    """Run AFIE Layer 1 (organism/phase-aware rules, hysteresis, de-duplication) on the batch's readings not yet evaluated.

    Advisory only: it creates/updates/closes alerts and never changes the batch. Idempotent.
    """

    permission_classes = [IsAuthenticated, requires(write="ai.recommend")]

    def post(self, request, pk: int):
        from batches.models import Batch

        from .afie_l1 import evaluate_new_readings

        batch = get_object_or_404(Batch.objects.select_related("organism_ref"), pk=pk)
        summary = evaluate_new_readings(batch)
        open_alerts = Alert.objects.filter(batch=batch, state="open").exclude(variable="")
        return Response({"batch_id": batch.id, **summary, "open_alerts": AlertSerializer(open_alerts, many=True).data})


class AlertUnreadCountView(APIView):
    """Return count of unread alerts for notification badge."""

    permission_classes = [IsAuthenticated, requires(read="batch.view")]

    def get(self, request):
        return Response(
            {"unread_count": Alert.objects.filter(is_read=False).count()},
            status=status.HTTP_200_OK,
        )


class AlertMarkReadView(APIView):
    """Mark a single alert as read (Operator/Admin only)."""

    permission_classes = [IsAuthenticated, requires(write="alert.acknowledge")]

    def post(self, request, pk: int):
        alert = get_object_or_404(Alert, pk=pk)
        alert.is_read = True
        alert.save(update_fields=["is_read", "updated_at"])
        return Response(AlertSerializer(alert).data, status=status.HTTP_200_OK)


class TwinV2PresetsView(APIView):
    """Literature-style parameter presets (not fitted to data) + units/definitions of every parameter."""

    permission_classes = [IsAuthenticated, requires(read="simulator.run")]

    def get(self, request):
        presets = [
            {"key": k, "label": p["label"], "organism": p["organism"], "description": p["description"], "params": p["params"]}
            for k, p in twin_v2.PRESETS.items()
        ]
        return Response({
            "presets": presets,
            "defaults": twin_v2.DEFAULTS,
            "parameters": {k: {"unit": u, "meaning": m} for k, (u, m) in twin_v2.PARAMETER_DOC.items()},
            "notes": [
                "Batch mode only: no feeding, no volume change.",
                "pH and dissolved oxygen are NOT part of the model.",
                "Preset values are typical literature-style defaults, not fitted to your strain.",
            ],
        })


def _resolve_inputs(data: dict) -> dict:
    """Shared by simulate and what-if. Precedence: defaults < organism preset (batch) < named preset < batch data < explicit values."""
    data = dict(data)
    batch_id = data.pop("batch_id", None)
    use_readings = data.pop("use_readings", True)
    preset_name = (data.pop("preset", None) or "").strip()
    cleared = data.pop("clear", []) or []

    params: dict = {}
    profiles: dict = {}
    source = "parameters"
    measured = None
    preset = None
    if preset_name:
        try:
            preset = twin_v2.get_preset(preset_name)
        except ValueError as exc:
            raise ValidationError({"preset": str(exc)})
    model = data.get("model") or (preset["params"].get("model") if preset else None) or "base"
    batch = get_object_or_404(Batch.objects.select_related("organism_ref"), pk=batch_id) if batch_id is not None else None
    organism_used = None
    if batch is not None and batch.organism_ref is not None and preset is None:
        params.update(twin_v2.organism_params(batch.organism_ref, model))
        organism_used = batch.organism_ref.name
    if preset:
        params.update(preset["params"])
    if batch is not None:
        samples = [x for x in batch.samples.all() if x.biomass_value is not None and x.substrate_g_l is not None and x.product_g_l is not None] if use_readings else []
        online = list(batch.online_readings.all()) if use_readings else []
        if samples:
            first = samples[0]
            source = "readings"
            params.update(x0=max(first.biomass_value, 0.001), s0=first.substrate_g_l, p0=first.product_g_l, duration_hours=max(samples[-1].time_h, 0.5))
            params["dt"] = max(params.get("dt", twin_v2.DEFAULTS["dt"]), params["duration_hours"] / twin_v2.MAX_STEPS, 0.01)
            if online:
                profiles["temperature"] = [(r.time_h, r.temperature_c) for r in online]
            measured = {
                "time_hours": [round(x.time_h, 4) for x in samples],
                "biomass_X": [round(x.biomass_value, 4) for x in samples],
                "substrate_S": [x.substrate_g_l for x in samples],
                "product_P": [x.product_g_l for x in samples],
                "biomass_estimated": [x.biomass_estimated for x in samples],
            }
        else:
            source = "batch_fields"
            params.update(
                x0=max(batch.x0_g_l if batch.x0_g_l is not None else batch.biomass_concentration, 0.001),
                s0=batch.s0_g_l if batch.s0_g_l is not None else batch.substrate_concentration,
                p0=batch.product_yield, temperature=batch.current_temperature,
            )
    params.update(data)
    if "temperature" in cleared:
        params["temperature"] = None
        profiles.pop("temperature", None)
    if data.get("temperature") is not None:   # an explicit constant beats the recorded profile
        profiles.pop("temperature", None)
    return {"params": params, "profiles": profiles, "source": source, "measured": measured, "preset": preset_name or None, "organism": organism_used}


def _run(inputs: dict) -> dict:
    try:
        return twin_v2.simulate(inputs["params"], inputs["profiles"])
    except ValueError as exc:
        raise ValidationError({"detail": str(exc)})


class TwinV2SimulateView(APIView):
    """Kinetic Simulator (batch mode): base or extended model, RK4.

    Precedence of inputs: defaults < organism preset (batch) < named preset < recorded batch data < explicit request values.
    Recorded temperature drives the extended model only; pH and dissolved oxygen are not used by any model.
    """

    permission_classes = [IsAuthenticated, requires(write="simulator.run")]
    serializer_class = TwinV2SimulateSerializer

    def post(self, request):
        ser = TwinV2SimulateSerializer(data=request.data)
        ser.is_valid(raise_exception=True)
        inp = _resolve_inputs(ser.validated_data)
        sim = _run(inp)
        sim["preset"], sim["inputs_source"], sim["measured"], sim["organism_defaults"] = inp["preset"], inp["source"], inp["measured"], inp["organism"]
        sim["fit"] = twin_v2.compare_with_measured(sim, inp["measured"]) if inp["measured"] else None
        return Response(sim)


def _curve(sim: dict) -> dict:
    return {k: sim[k] for k in ("time_hours", "biomass_X", "substrate_S", "product_P")} | {"summary": sim["summary"]}


def _delta(a, b, nd=4):
    return None if a is None or b is None else round(b - a, nd)


class TwinV2WhatIfView(APIView):
    """What-if: run the baseline and a variant with changed S0, X0, T (extended model only), mu_max, Ks and/or Yxs, and report the differences."""

    permission_classes = [IsAuthenticated, requires(write="simulator.run")]
    serializer_class = TwinWhatIfSerializer

    def post(self, request):
        ser = TwinWhatIfSerializer(data=request.data)
        ser.is_valid(raise_exception=True)
        data = dict(ser.validated_data)
        changes = {k: v for k, v in data.pop("whatif").items()}
        if not changes:
            raise ValidationError({"whatif": "Change at least one of s0, x0, temperature, mu_opt, ks, y_xs."})
        inp = _resolve_inputs(data)
        if "temperature" in changes and inp["params"].get("model", "base") != "extended":
            raise ValidationError({"whatif": "Temperature only affects the extended model; switch the model to extended."})
        base = _run(inp)
        alt_inp = {**inp, "params": {**inp["params"], **changes}, "profiles": {} if "temperature" in changes else inp["profiles"]}
        alt = _run(alt_inp)
        bs, ws = base["summary"], alt["summary"]
        pct = None if not bs["titre"] else round(100 * (ws["titre"] - bs["titre"]) / bs["titre"], 2)
        return Response({
            "changes": changes, "baseline": _curve(base), "whatif": _curve(alt), "parameters": {"baseline": base["parameters"], "whatif": alt["parameters"]},
            "inputs_source": inp["source"], "organism_defaults": inp["organism"],
            "delta": {
                "titre_g_l": _delta(bs["titre"], ws["titre"]), "titre_pct": pct,
                "productivity_g_l_h": _delta(bs["productivity"], ws["productivity"]),
                "time_to_95pct_substrate_h": _delta(bs["time_to_95pct_substrate_h"], ws["time_to_95pct_substrate_h"], 3),
            },
            "units": {"titre_g_l": "g/L", "productivity_g_l_h": "g/L/h", "time_to_95pct_substrate_h": "h"},
            "note": "Model prediction with unfitted parameters: compare scenarios, do not read the numbers as forecasts.",
        })
