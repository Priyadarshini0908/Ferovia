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
