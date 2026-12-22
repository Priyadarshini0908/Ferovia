"""Serializers for fermentation batches."""

from rest_framework import serializers

from .models import Batch, Organism, Reading, Sample


class BatchSerializer(serializers.ModelSerializer):
    """Serializer for creating, reading, and updating fermentation batches."""

    created_by_email = serializers.EmailField(source="created_by.email", read_only=True)
    phase = serializers.CharField(read_only=True)
    organism = serializers.CharField(max_length=120, required=False)
    reopened = serializers.SerializerMethodField()

    def get_reopened(self, batch):
        """Who reopened this batch last, when, and why (from the activity record written at the moment of the reopen), or null."""
        from core.models import ActivityLog
        row = ActivityLog.objects.filter(action="batch_reopened", text__startswith=f"Reopened {batch.batch_code} ").select_related("user").first()
        if row is None:
            return None
        who = row.user.full_name or row.user.email if row.user else "a deleted user"
        return {"by": who, "at": row.created_at, "reason": row.text.split(": ", 1)[1] if ": " in row.text else ""}

    class Meta:
        model = Batch
        fields = [
            "id",
            "reopened",
            "batch_code",
            "name",
            "organism",
            "organism_ref",
            "substrate_name",
            "s0_g_l",
            "x0_g_l",
            "mode",
            "setpoint_do",
            "phase",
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
        # product_yield is derived from the latest sample's product titre (g/L); it is no longer writable
        read_only_fields = ["id", "photo", "created_by", "created_by_email", "created_at", "updated_at", "product_yield", "phase"]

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
        ref = attrs.get("organism_ref") or getattr(self.instance, "organism_ref", None)
        if not attrs.get("organism") and not getattr(self.instance, "organism", ""):
            if ref is None:
                raise serializers.ValidationError({"organism": "This field is required."})
            attrs["organism"] = ref.name
        elif ref is not None and attrs.get("organism_ref") is not None and not attrs.get("organism"):
            attrs["organism"] = ref.name
        started_at = attrs.get("started_at", getattr(self.instance, "started_at", None))
        ended_at = attrs.get("ended_at", getattr(self.instance, "ended_at", None))
        if started_at and ended_at and ended_at < started_at:
            raise serializers.ValidationError(
                {"ended_at": "End time cannot be earlier than start time."}
            )
        return attrs

    def create(self, validated_data):
        """Defaults for what the caller left out come from the organism preset (setpoints) and the current values (S0, X0)."""
        from .models import match_organism

        org = validated_data.get("organism_ref") or match_organism(validated_data.get("organism", ""))
        if org is not None:
            validated_data["organism_ref"] = org
            raw = self.initial_data if isinstance(self.initial_data, dict) else {}
            if "target_temperature" not in raw:
                validated_data["target_temperature"] = org.t_opt
            if "target_ph" not in raw:
                validated_data["target_ph"] = org.ph_opt
        if validated_data.get("s0_g_l") is None:
            validated_data["s0_g_l"] = validated_data.get("substrate_concentration", 20.0)
        if validated_data.get("x0_g_l") is None:
            validated_data["x0_g_l"] = validated_data.get("biomass_concentration", 1.0)
        return super().create(validated_data)


class OrganismSerializer(serializers.ModelSerializer):
    class Meta:
        model = Organism
        fields = [
            "id", "name", "type", "oxygen_requirement", "t_min", "t_opt", "t_max", "ph_min", "ph_opt", "ph_max", "do_min", "do_alerts",
            "mu_max", "ks", "yxs", "ypx", "kd", "m", "a", "b", "lag_lambda", "product_name", "theoretical_yps", "gdcw_per_od", "notes", "updated_at",
        ]
        read_only_fields = ["id", "updated_at"]

    def validate(self, attrs):
        g = lambda k: attrs.get(k, getattr(self.instance, k, None))  # noqa: E731
        if not (g("t_min") < g("t_opt") < g("t_max")):
            raise serializers.ValidationError({"t_opt": "Need T_min < T_opt < T_max."})
        if not (g("ph_min") <= g("ph_opt") <= g("ph_max")):
            raise serializers.ValidationError({"ph_opt": "Need pH_min <= pH_opt <= pH_max."})
        for k in ("mu_max", "ks", "yxs", "gdcw_per_od"):
            if g(k) is not None and g(k) <= 0:
                raise serializers.ValidationError({k: "Must be positive."})
        return attrs


class ReadingSerializer(serializers.ModelSerializer):
    """Online reading of a batch (the batch comes from the URL)."""

    class Meta:
        model = Reading
        fields = ["id", "time_h", "temperature_c", "ph", "do_pct", "agitation_rpm", "source", "created_at"]
        read_only_fields = ["id", "created_at"]


class SampleSerializer(serializers.ModelSerializer):
    """Offline sample of a batch. `biomass_value` is g DCW/L; `biomass_estimated` is true when it was derived from OD600."""

    biomass_value = serializers.FloatField(read_only=True)
    biomass_estimated = serializers.BooleanField(read_only=True)
    qc_verified = serializers.BooleanField(read_only=True)
    qc_verified_by = serializers.CharField(source="qc_verified_by_name", read_only=True)
    qc_rejected = serializers.BooleanField(read_only=True)
    qc_rejected_by = serializers.CharField(source="qc_rejected_by_name", read_only=True)

    class Meta:
        model = Sample
        fields = [
            "id", "time_h", "biomass_g_l", "biomass_method", "od600", "substrate_g_l", "product_g_l", "method_note",
            "biomass_value", "biomass_estimated", "created_at",
            "qc_verified", "qc_verified_by", "qc_verified_at",
            "qc_rejected", "qc_rejected_by", "qc_rejected_at", "qc_reject_reason",
        ]
        read_only_fields = ["id", "created_at", "qc_verified_at", "qc_rejected_at", "qc_reject_reason"]

    def validate(self, attrs):
        keys = ("biomass_g_l", "od600", "substrate_g_l", "product_g_l")
        if self.instance is None and all(attrs.get(k) is None for k in keys):
            raise serializers.ValidationError("Give at least one of biomass_g_l, od600, substrate_g_l, product_g_l.")
        return attrs

