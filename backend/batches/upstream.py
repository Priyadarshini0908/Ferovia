"""Upstream records: what must be on file before a batch may start (media, sterilisation, seed train, probe calibration, strain).

Real records, not ticks: each has its values, who entered it and when. `missing(batch)` lists what is still absent and is the gate
for Planned -> Prepared / Running (see lifecycle.py).
"""

from __future__ import annotations

from django.conf import settings
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models
from django.utils import timezone

F0_REFERENCE_C = 121.1   # F0 = minutes of hold at 121.1 C that give the same lethality (z = 10 C)
F0_Z = 10.0


def calculated_f0(temperature_c: float, hold_minutes: float) -> float:
    return round(hold_minutes * 10 ** ((temperature_c - F0_REFERENCE_C) / F0_Z), 2)


class _Stamped(models.Model):
    recorded_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="+")
    recorded_at = models.DateTimeField(default=timezone.now)

    class Meta:
        abstract = True


class MediaRecord(_Stamped):
    batch = models.OneToOneField("batches.Batch", on_delete=models.CASCADE, related_name="media")
    medium_name = models.CharField(max_length=120)
    notes = models.CharField(max_length=300, blank=True)

    def __str__(self) -> str:
        return f"{self.batch.batch_code} media: {self.medium_name}"


class MediaComponent(models.Model):
    media = models.ForeignKey(MediaRecord, on_delete=models.CASCADE, related_name="components")
    name = models.CharField(max_length=120)
    quantity = models.FloatField(validators=[MinValueValidator(0)])
    unit = models.CharField(max_length=20, default="g/L")
    lot_number = models.CharField(max_length=60)   # raw-material lot: the link used by the traceability view

    class Meta:
        ordering = ["id"]


class SterilisationRecord(_Stamped):
    batch = models.OneToOneField("batches.Batch", on_delete=models.CASCADE, related_name="sterilisation")
    temperature_c = models.FloatField(validators=[MinValueValidator(80), MaxValueValidator(150)])
    hold_minutes = models.FloatField(validators=[MinValueValidator(1), MaxValueValidator(1440)])
    f0_value = models.FloatField(validators=[MinValueValidator(0)])
    f0_source = models.CharField(max_length=12, default="calculated")   # "measured" (from the steriliser log) or "calculated"
    sterilised_at = models.DateTimeField(default=timezone.now)


class SeedTrain(_Stamped):
    """Where the inoculum came from: a parent batch and/or an external seed ID (batch genealogy)."""

    batch = models.OneToOneField("batches.Batch", on_delete=models.CASCADE, related_name="seed_train")
    parent_batch = models.ForeignKey("batches.Batch", null=True, blank=True, on_delete=models.SET_NULL, related_name="seeded_batches")
    seed_id = models.CharField(max_length=80, blank=True)
    inoculum_volume_ml = models.FloatField(validators=[MinValueValidator(0.001), MaxValueValidator(1_000_000)])
    od600 = models.FloatField(validators=[MinValueValidator(0), MaxValueValidator(200)])
    age_hours = models.FloatField(validators=[MinValueValidator(0), MaxValueValidator(5000)])


class ProbeKind(models.TextChoices):
    PH = "ph", "pH"
    DO = "do", "Dissolved oxygen"


class ProbeCalibration(_Stamped):
    """pH: two buffers (e.g. 4.01 and 7.00). DO: zero and span points (0 and 100 %)."""

    batch = models.ForeignKey("batches.Batch", on_delete=models.CASCADE, related_name="calibrations")
    probe = models.CharField(max_length=4, choices=ProbeKind.choices)
    buffer_low = models.FloatField()
    buffer_high = models.FloatField()
    calibrated_on = models.DateField(default=timezone.localdate)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["batch", "probe"], name="one_calibration_per_probe_per_batch")]
        ordering = ["probe"]


class StrainReference(_Stamped):
    batch = models.OneToOneField("batches.Batch", on_delete=models.CASCADE, related_name="strain_ref")
    cell_bank_id = models.CharField(max_length=80)
    passage_number = models.PositiveIntegerField(validators=[MaxValueValidator(1000)])
    notes = models.CharField(max_length=300, blank=True)


def missing(batch) -> list[str]:
    """What is still absent from the upstream checklist, in plain words (empty list = ready to start)."""
    out = []
    try:
        media = batch.media
        if not media.components.exists():
            out.append("media record has no components with lot numbers")
    except MediaRecord.DoesNotExist:
        out.append("media record (recipe with raw-material lot numbers)")
    for attr, label in (("sterilisation", "sterilisation record (temperature, hold time, F0)"),
                        ("seed_train", "seed train (parent batch or seed ID, inoculum volume, OD600, age)"),
                        ("strain_ref", "strain reference (cell bank ID, passage number)")):
        try:
            getattr(batch, attr)
        except models.ObjectDoesNotExist:
            out.append(label)
    have = set(batch.calibrations.values_list("probe", flat=True))
    for probe, label in ((ProbeKind.PH, "pH probe calibration"), (ProbeKind.DO, "DO probe calibration")):
        if probe not in have:
            out.append(label)
    return out


def checklist(batch) -> list[dict]:
    """The five checklist items with done/not done, for the apps."""
    gaps = missing(batch)
    items = [("media", "Media and lots", "media record"), ("sterilisation", "Sterilisation", "sterilisation record"),
             ("seed_train", "Seed train", "seed train"), ("calibration", "Probe calibration", "probe calibration"),
             ("strain", "Strain reference", "strain reference")]
    return [{"key": k, "label": label, "done": not any(frag in g for g in gaps), "missing": [g for g in gaps if frag in g]} for k, label, frag in items]
