"""Serializers for Kinetic Simulator, AFIE, AI recommendations, and Alerts."""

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


class TwinV2SimulateSerializer(serializers.Serializer):
    """Kinetic Simulator request (batch mode). Every field is optional: defaults < preset < batch readings < explicit values."""

    batch_id = serializers.IntegerField(required=False, allow_null=True)
    use_readings = serializers.BooleanField(required=False, default=True)
    preset = serializers.CharField(required=False, allow_null=True, allow_blank=True, max_length=60)
    model = serializers.ChoiceField(required=False, choices=["base", "extended"])
    mu_opt = serializers.FloatField(required=False, min_value=0.001, max_value=5.0)
    ks = serializers.FloatField(required=False, min_value=0.0001, max_value=200.0)
    t_min = serializers.FloatField(required=False, min_value=-10.0, max_value=100.0)
    t_opt = serializers.FloatField(required=False, min_value=-10.0, max_value=100.0)
    t_max = serializers.FloatField(required=False, min_value=-10.0, max_value=120.0)
    lag_h = serializers.FloatField(required=False, min_value=0.0, max_value=200.0)
    kd = serializers.FloatField(required=False, min_value=0.0, max_value=5.0)
    ms = serializers.FloatField(required=False, min_value=0.0, max_value=5.0)
    y_xs = serializers.FloatField(required=False, min_value=0.01, max_value=5.0)
    alpha = serializers.FloatField(required=False, min_value=0.0, max_value=50.0)
    beta = serializers.FloatField(required=False, min_value=0.0, max_value=5.0)
    x0 = serializers.FloatField(required=False, min_value=0.001, max_value=500.0)
    s0 = serializers.FloatField(required=False, min_value=0.0, max_value=1000.0)
    p0 = serializers.FloatField(required=False, min_value=0.0, max_value=500.0)
    temperature = serializers.FloatField(required=False, allow_null=True, min_value=-10.0, max_value=120.0)
    duration_hours = serializers.FloatField(required=False, min_value=0.5, max_value=500.0)
    dt = serializers.FloatField(required=False, min_value=0.01, max_value=4.0)
    clear = serializers.ListField(
        child=serializers.ChoiceField(choices=["temperature"]), required=False, max_length=1,
        help_text="Optional: reset the constant temperature to null (use Topt); for clients that drop JSON nulls.",
    )


class WhatIfChangesSerializer(serializers.Serializer):
    """The six what-if sliders; every field optional (an omitted slider keeps the baseline value)."""

    s0 = serializers.FloatField(required=False, min_value=0.0, max_value=1000.0)
    x0 = serializers.FloatField(required=False, min_value=0.001, max_value=500.0)
    temperature = serializers.FloatField(required=False, min_value=-10.0, max_value=120.0)
    mu_opt = serializers.FloatField(required=False, min_value=0.001, max_value=5.0)
    ks = serializers.FloatField(required=False, min_value=0.0001, max_value=200.0)
    y_xs = serializers.FloatField(required=False, min_value=0.01, max_value=5.0)


class TwinWhatIfSerializer(TwinV2SimulateSerializer):
    whatif = WhatIfChangesSerializer()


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
            "variable",
            "state",
            "level",
            "occurrences",
            "first_time_h",
            "last_time_h",
            "last_seen_at",
            "closed_at",
            "phase",
        ]
        read_only_fields = ["id", "created_at"]
