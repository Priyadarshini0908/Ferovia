"""Serializers for fermentation batches."""

from rest_framework import serializers

from .models import Batch, BatchReading


class BatchSerializer(serializers.ModelSerializer):
    """Serializer for creating, reading, and updating fermentation batches."""

    created_by_email = serializers.EmailField(source="created_by.email", read_only=True)

    class Meta:
        model = Batch
        fields = [
            "id",
            "batch_code",
            "name",
            "organism",
            "status",
            "volume_liters",
            "target_temperature",
            "current_temperature",
            "target_ph",
            "current_ph",
            "dissolved_oxygen",
            "substrate_concentration",
            "biomass_concentration",
            "product_yield",
            "started_at",
            "ended_at",
            "notes",
            "photo",
            "is_golden",
            "created_by",
            "created_by_email",
            "created_at",
            "updated_at",
        ]
        read_only_fields = ["id", "photo", "created_by", "created_by_email", "created_at", "updated_at"]

    def validate_batch_code(self, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise serializers.ValidationError("Batch code cannot be blank.")
        return cleaned

    def validate_name(self, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise serializers.ValidationError("Batch name cannot be blank.")
        return cleaned

    def validate_organism(self, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise serializers.ValidationError("Organism cannot be blank.")
        return cleaned

    def validate(self, attrs):
        started_at = attrs.get("started_at", getattr(self.instance, "started_at", None))
        ended_at = attrs.get("ended_at", getattr(self.instance, "ended_at", None))
        if started_at and ended_at and ended_at < started_at:
            raise serializers.ValidationError(
                {"ended_at": "End time cannot be earlier than start time."}
            )
        return attrs


class BatchReadingSerializer(serializers.ModelSerializer):
    """Time-series reading of a batch (batch is taken from the URL)."""

    class Meta:
        model = BatchReading
        fields = [
            "id", "timestamp", "temperature", "ph", "dissolved_oxygen", "od600",
            "glucose_g_l", "product_g_l", "volume_l",
        ]
        read_only_fields = ["id"]
