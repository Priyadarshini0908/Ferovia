"""Fermentation batch model."""

from django.conf import settings
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models


class BatchStatus(models.TextChoices):
    PLANNED = "planned", "Planned"
    ACTIVE = "active", "Active"
    PAUSED = "paused", "Paused"
    COMPLETED = "completed", "Completed"
    ABORTED = "aborted", "Aborted"


class Batch(models.Model):
    """Represents a fermentation batch monitored in Ferovia."""

    batch_code = models.CharField(max_length=40, unique=True)
    name = models.CharField(max_length=150)
    organism = models.CharField(max_length=120)
    status = models.CharField(
        max_length=20,
        choices=BatchStatus.choices,
        default=BatchStatus.PLANNED,
    )
    volume_liters = models.FloatField(
        default=500.0,
        validators=[MinValueValidator(0.1), MaxValueValidator(500000.0)],
    )
    target_temperature = models.FloatField(
        default=30.0,
        validators=[MinValueValidator(0.0), MaxValueValidator(100.0)],
    )
    current_temperature = models.FloatField(
        default=30.0,
        validators=[MinValueValidator(-10.0), MaxValueValidator(120.0)],
    )
    target_ph = models.FloatField(
        default=5.5,
        validators=[MinValueValidator(0.0), MaxValueValidator(14.0)],
    )
    current_ph = models.FloatField(
        default=5.5,
        validators=[MinValueValidator(0.0), MaxValueValidator(14.0)],
    )
    dissolved_oxygen = models.FloatField(
        default=45.0,
        validators=[MinValueValidator(0.0), MaxValueValidator(100.0)],
    )
    substrate_concentration = models.FloatField(
        default=20.0,
        validators=[MinValueValidator(0.0), MaxValueValidator(1000.0)],
    )
    biomass_concentration = models.FloatField(
        default=1.0,
        validators=[MinValueValidator(0.0), MaxValueValidator(500.0)],
    )
    product_yield = models.FloatField(
        default=0.0,
        validators=[MinValueValidator(0.0), MaxValueValidator(500.0)],
    )
    started_at = models.DateTimeField(null=True, blank=True)
    ended_at = models.DateTimeField(null=True, blank=True)
    notes = models.TextField(blank=True)
    photo = models.ImageField(upload_to="batch_photos/", null=True, blank=True)
    is_golden = models.BooleanField(
        default=False,
        help_text="Reference ('golden') batch: a completed run that met specification; used to build the per-organism envelope.",
    )
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="batches",
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at", "-id"]

    def __str__(self) -> str:
        return f"{self.batch_code} - {self.name}"


class BatchReading(models.Model):
    """One time-stamped process measurement of a batch (the time-series behind KPIs and trajectories)."""

    batch = models.ForeignKey(Batch, on_delete=models.CASCADE, related_name="readings")
    timestamp = models.DateTimeField()
    temperature = models.FloatField(validators=[MinValueValidator(-10.0), MaxValueValidator(120.0)])  # deg C
    ph = models.FloatField(validators=[MinValueValidator(0.0), MaxValueValidator(14.0)])
    dissolved_oxygen = models.FloatField(validators=[MinValueValidator(0.0), MaxValueValidator(100.0)])  # % air saturation
    od600 = models.FloatField(null=True, blank=True, validators=[MinValueValidator(0.0), MaxValueValidator(1000.0)])  # optical density, AU
    glucose_g_l = models.FloatField(validators=[MinValueValidator(0.0), MaxValueValidator(1000.0)])  # substrate, g/L
    product_g_l = models.FloatField(validators=[MinValueValidator(0.0), MaxValueValidator(500.0)])  # product titre, g/L
    volume_l = models.FloatField(validators=[MinValueValidator(0.1), MaxValueValidator(500000.0)])  # working volume, L
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["timestamp", "id"]
        indexes = [models.Index(fields=["batch", "timestamp"])]

    def __str__(self) -> str:
        return f"{self.batch.batch_code} @ {self.timestamp:%Y-%m-%d %H:%M}"
