"""Serializers for Digital Twin, AFIE, AI recommendations, and Alerts."""

from rest_framework import serializers

from .models import Alert


class DigitalTwinSimulateSerializer(serializers.Serializer):
    batch_id = serializers.IntegerField(required=False, allow_null=True)
    mu_max = serializers.FloatField(default=0.45, min_value=0.001, max_value=5.0)
    ks = serializers.FloatField(default=2.5, min_value=0.001, max_value=200.0)
    y_xs = serializers.FloatField(default=0.5, min_value=0.01, max_value=5.0)
    y_px = serializers.FloatField(default=0.35, min_value=0.0, max_value=5.0)
    x0 = serializers.FloatField(required=False, min_value=0.001, max_value=200.0)
    s0 = serializers.FloatField(required=False, min_value=0.0, max_value=500.0)
    p0 = serializers.FloatField(required=False, min_value=0.0, max_value=500.0)
    duration_hours = serializers.FloatField(default=24.0, min_value=0.5, max_value=240.0)
    dt = serializers.FloatField(default=0.5, min_value=0.05, max_value=4.0)


class ProfileField(serializers.ListField):
    """[[t_hours, value], ...] piecewise-linear input profile."""

    def __init__(self, **kw):
        super().__init__(child=serializers.ListField(child=serializers.FloatField(), min_length=2, max_length=2), min_length=1, max_length=2000, **kw)


class TwinV2SimulateSerializer(serializers.Serializer):
    """Digital Twin v2 request. Every field is optional: defaults < preset < batch readings < explicit values."""

    batch_id = serializers.IntegerField(required=False, allow_null=True)
    use_readings = serializers.BooleanField(required=False, default=True)
    preset = serializers.CharField(required=False, allow_null=True, allow_blank=True, max_length=60)
    mu_opt = serializers.FloatField(required=False, min_value=0.001, max_value=5.0)
    ks = serializers.FloatField(required=False, min_value=0.0001, max_value=200.0)
    ki = serializers.FloatField(required=False, allow_null=True, min_value=0.01, max_value=100000.0)
    k_o = serializers.FloatField(required=False, min_value=0.0, max_value=100.0)
    t_min = serializers.FloatField(required=False, min_value=-10.0, max_value=100.0)
    t_opt = serializers.FloatField(required=False, min_value=-10.0, max_value=100.0)
    t_max = serializers.FloatField(required=False, min_value=-10.0, max_value=120.0)
    ph_min = serializers.FloatField(required=False, min_value=0.0, max_value=14.0)
    ph_opt = serializers.FloatField(required=False, min_value=0.0, max_value=14.0)
    ph_max = serializers.FloatField(required=False, min_value=0.0, max_value=14.0)
    lag_h = serializers.FloatField(required=False, min_value=0.0, max_value=200.0)
    kd = serializers.FloatField(required=False, min_value=0.0, max_value=5.0)
    ms = serializers.FloatField(required=False, min_value=0.0, max_value=5.0)
    y_xs = serializers.FloatField(required=False, min_value=0.01, max_value=5.0)
    alpha = serializers.FloatField(required=False, min_value=0.0, max_value=50.0)
    beta = serializers.FloatField(required=False, min_value=0.0, max_value=5.0)
    kr = serializers.FloatField(required=False, allow_null=True, min_value=0.0001, max_value=1000.0)
    x0 = serializers.FloatField(required=False, min_value=0.001, max_value=500.0)
    s0 = serializers.FloatField(required=False, min_value=0.0, max_value=1000.0)
    p0 = serializers.FloatField(required=False, min_value=0.0, max_value=500.0)
    v0 = serializers.FloatField(required=False, min_value=0.1, max_value=500000.0)
    feed_mode = serializers.ChoiceField(required=False, choices=["none", "constant", "exponential"])
    feed_f0 = serializers.FloatField(required=False, min_value=0.0, max_value=100000.0)
    feed_sf = serializers.FloatField(required=False, min_value=0.0, max_value=2000.0)
    feed_mu = serializers.FloatField(required=False, min_value=0.0, max_value=2.0)
    feed_start_h = serializers.FloatField(required=False, min_value=0.0, max_value=1000.0)
    v_max = serializers.FloatField(required=False, allow_null=True, min_value=0.1, max_value=1000000.0)
    temperature = serializers.FloatField(required=False, allow_null=True, min_value=-10.0, max_value=120.0)
    ph = serializers.FloatField(required=False, allow_null=True, min_value=0.0, max_value=14.0)
    dissolved_oxygen = serializers.FloatField(required=False, min_value=0.0, max_value=100.0)
    duration_hours = serializers.FloatField(required=False, min_value=0.5, max_value=500.0)
    dt = serializers.FloatField(required=False, min_value=0.01, max_value=4.0)
    profiles = serializers.DictField(child=ProfileField(), required=False)
    clear = serializers.ListField(
        child=serializers.ChoiceField(choices=["ki", "kr", "v_max", "temperature", "ph"]), required=False, max_length=5,
        help_text="Optional parameters to reset to null (no inhibition / no repression / no volume limit / use optimum); lets clients that drop JSON nulls clear a preset value.",
    )

    def validate_profiles(self, value):
        bad = set(value) - {"temperature", "ph", "dissolved_oxygen"}
        if bad:
            raise serializers.ValidationError(f"Unknown profile(s): {', '.join(sorted(bad))}.")
        return value


class AfieEvaluateSerializer(serializers.Serializer):
    batch_id = serializers.IntegerField(required=False, allow_null=True)
    current_temperature = serializers.FloatField(required=False, min_value=-10.0, max_value=120.0)
    target_temperature = serializers.FloatField(required=False, min_value=0.0, max_value=100.0)
    current_ph = serializers.FloatField(required=False, min_value=0.0, max_value=14.0)
    target_ph = serializers.FloatField(required=False, min_value=0.0, max_value=14.0)
    dissolved_oxygen = serializers.FloatField(required=False, min_value=0.0, max_value=100.0)
    elapsed_hours = serializers.FloatField(required=False, default=0.0, min_value=0.0, max_value=1000.0)
    create_alerts = serializers.BooleanField(default=False)


class AiRecommendSerializer(serializers.Serializer):
    batch_id = serializers.IntegerField(required=False, allow_null=True)
    organism = serializers.CharField(required=False, max_length=120, default="Saccharomyces cerevisiae")
    current_temperature = serializers.FloatField(required=False, default=30.0, min_value=-10.0, max_value=120.0)
    target_temperature = serializers.FloatField(required=False, default=30.0, min_value=0.0, max_value=100.0)
    current_ph = serializers.FloatField(required=False, default=5.5, min_value=0.0, max_value=14.0)
    target_ph = serializers.FloatField(required=False, default=5.5, min_value=0.0, max_value=14.0)
    dissolved_oxygen = serializers.FloatField(required=False, default=45.0, min_value=0.0, max_value=100.0)
    substrate_concentration = serializers.FloatField(required=False, default=20.0, min_value=0.0, max_value=1000.0)
    biomass_concentration = serializers.FloatField(required=False, default=2.5, min_value=0.0, max_value=500.0)


class AlertSerializer(serializers.ModelSerializer):
    batch_code = serializers.CharField(source="batch.batch_code", read_only=True)

    class Meta:
        model = Alert
        fields = [
            "id",
            "batch",
            "batch_code",
            "severity",
            "category",
            "title",
            "message",
            "recommendation",
            "metric_value",
            "threshold_value",
            "is_read",
            "created_at",
        ]
        read_only_fields = ["id", "created_at"]
