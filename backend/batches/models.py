"""Fermentation batch model."""

from django.conf import settings
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models


class BatchStatus(models.TextChoices):
    """Lifecycle: Planned -> Prepared -> Running (stored as "active") -> Completed -> Downstream -> Released.
    Paused and Aborted are side states of the run. The stored value "active" is shown as "Running"."""

    PLANNED = "planned", "Planned"
    PREPARED = "prepared", "Prepared"
    ACTIVE = "active", "Running"
    PAUSED = "paused", "Paused"
    COMPLETED = "completed", "Completed"
    DOWNSTREAM = "downstream", "Downstream"
    RELEASED = "released", "Released"
    ABORTED = "aborted", "Aborted"


# Once the run is over its data is locked and its KPIs are frozen, through downstream processing and release.
LOCKED_STATUSES = frozenset({BatchStatus.COMPLETED, BatchStatus.DOWNSTREAM, BatchStatus.RELEASED})


class OxygenRequirement(models.TextChoices):
    AEROBIC = "aerobic", "Aerobic"
    ANAEROBIC = "anaerobic", "Anaerobic"
    FACULTATIVE = "facultative", "Facultative"
    MICROAEROPHILIC = "microaerophilic", "Microaerophilic"


class BatchMode(models.TextChoices):
    BATCH = "batch", "Batch"
    FED_BATCH = "fed-batch", "Fed-batch (not modelled)"


class Organism(models.Model):
    """Admin-editable organism preset: cardinal ranges, alert limits and typical kinetic defaults.

    The values seeded by migration are TYPICAL defaults (order of magnitude, from general textbooks), not fitted to a
    specific strain: edit them for your strain. T_min/T_max are the Rosso growth limits (deg C); pH_min/pH_max are the
    acceptable pH control range used for alerts; DO_min is the lower dissolved-oxygen alert limit (% air saturation).
    """

    name = models.CharField(max_length=120, unique=True)
    type = models.CharField(max_length=40, blank=True)  # yeast / bacterium / fungus
    oxygen_requirement = models.CharField(max_length=20, choices=OxygenRequirement.choices, default=OxygenRequirement.AEROBIC)
    t_min = models.FloatField(help_text="deg C")
    t_opt = models.FloatField(help_text="deg C")
    t_max = models.FloatField(help_text="deg C")
    ph_min = models.FloatField()
    ph_opt = models.FloatField()
    ph_max = models.FloatField()
    do_min = models.FloatField(default=30.0, help_text="% air saturation (lower alert limit)")
    do_alerts = models.BooleanField(default=True, help_text="False for anaerobic / microaerophilic organisms (DO rules are skipped)")
    mu_max = models.FloatField(help_text="1/h")
    ks = models.FloatField(help_text="g/L")
    yxs = models.FloatField(help_text="g/g")
    ypx = models.FloatField(help_text="g product / g biomass (base model)")
    kd = models.FloatField(default=0.0, help_text="1/h")
    m = models.FloatField(default=0.0, help_text="g substrate / g biomass / h")
    a = models.FloatField(default=0.0, help_text="Luedeking-Piret growth-associated, g/g")
    b = models.FloatField(default=0.0, help_text="Luedeking-Piret non-growth-associated, g/g/h")
    lag_lambda = models.FloatField(default=0.0, help_text="lag time constant lambda, h")
    product_name = models.CharField(max_length=80, blank=True)
    theoretical_yps = models.FloatField(null=True, blank=True, help_text="g product / g substrate; blank when no simple stoichiometric maximum applies")
    gdcw_per_od = models.FloatField(default=0.4, help_text="g DCW/L per OD600 unit (strain/instrument specific)")
    notes = models.CharField(max_length=300, blank=True, default="typical defaults, edit for your strain")
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["name"]

    def __str__(self) -> str:
        return self.name


class Batch(models.Model):
    """Represents a fermentation batch monitored in Ferovia."""

    batch_code = models.CharField(max_length=40, unique=True)
    name = models.CharField(max_length=150)
    organism = models.CharField(max_length=120)  # display name; kept in step with organism_ref when that is set
    organism_ref = models.ForeignKey(
        Organism, on_delete=models.SET_NULL, null=True, blank=True, related_name="batches",
        help_text="Organism preset (ranges, kinetic defaults). Linked automatically by name when left empty.",
    )
    substrate_name = models.CharField(max_length=80, default="Glucose")
    s0_g_l = models.FloatField(null=True, blank=True, validators=[MinValueValidator(0.0), MaxValueValidator(1000.0)], help_text="initial substrate, g/L")
    x0_g_l = models.FloatField(null=True, blank=True, validators=[MinValueValidator(0.0), MaxValueValidator(500.0)], help_text="initial biomass, g/L")
    mode = models.CharField(max_length=12, choices=BatchMode.choices, default=BatchMode.BATCH)
    setpoint_do = models.FloatField(default=30.0, validators=[MinValueValidator(0.0), MaxValueValidator(100.0)], help_text="% air saturation")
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
    afie_last_reading_id = models.PositiveIntegerField(default=0, editable=False, help_text="highest Reading id already evaluated by the AFIE rules")
    kpi_snapshot = models.JSONField(null=True, blank=True, editable=False, help_text="KPIs frozen when the batch was set to Completed")
    kpi_frozen_at = models.DateTimeField(null=True, blank=True, editable=False)
    # release sign-off (QC): who and when; the name is text so the record survives if the account is deleted
    released_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, editable=False, on_delete=models.SET_NULL, related_name="+")
    released_by_name = models.CharField(max_length=254, blank=True, editable=False)
    released_at = models.DateTimeField(null=True, blank=True, editable=False)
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

    def save(self, *args, **kwargs):
        if self.organism_ref_id is None and self.organism:
            self.organism_ref = match_organism(self.organism)
        prev = Batch.objects.filter(pk=self.pk).values_list("status", flat=True).first() if self.pk else None
        super().save(*args, **kwargs)
        if self.status in LOCKED_STATUSES and prev not in LOCKED_STATUSES:
            self.freeze_kpis()
        elif self.status not in LOCKED_STATUSES and self.kpi_snapshot:
            Batch.objects.filter(pk=self.pk).update(kpi_snapshot=None, kpi_frozen_at=None)   # re-opened: KPIs are live again
            self.kpi_snapshot = self.kpi_frozen_at = None

    def freeze_kpis(self) -> None:
        """Store the KPIs computed from the samples so later edits do not change a completed batch's results.
        Not frozen while there are no samples (nothing to freeze); it is then computed live."""
        from django.utils import timezone

        from . import science

        if not self.samples.exists():
            return
        org = self.organism_ref
        snap = science.compute_kpis(science.batch_points(self), org.theoretical_yps if org else None)
        now = timezone.now()
        Batch.objects.filter(pk=self.pk).update(kpi_snapshot=snap, kpi_frozen_at=now)
        self.kpi_snapshot, self.kpi_frozen_at = snap, now

    def refresh_current(self) -> None:
        """Derive the 'current' card values from the latest reading/sample (product_yield is read-only and comes from here)."""
        r = self.online_readings.order_by("-time_h", "-id").first()
        sm = self.samples.order_by("-time_h", "-id").first()
        changed = []
        if r:
            self.current_temperature, self.current_ph, self.dissolved_oxygen = r.temperature_c, r.ph, r.do_pct
            changed += ["current_temperature", "current_ph", "dissolved_oxygen"]
        if sm:
            if sm.substrate_g_l is not None:
                self.substrate_concentration = sm.substrate_g_l; changed.append("substrate_concentration")
            if sm.biomass_value is not None:
                self.biomass_concentration = sm.biomass_value; changed.append("biomass_concentration")
            if sm.product_g_l is not None:
                self.product_yield = sm.product_g_l; changed.append("product_yield")
        if changed:
            self.save(update_fields=changed + ["updated_at"])

    @property
    def phase(self) -> str:
        """Growth phase computed from the batch's samples (see phases.py); status-based when there is too little data."""
        from .phases import batch_phase

        return batch_phase(self)


from .organism_defaults import KEYWORDS as ORGANISM_KEYWORDS  # noqa: E402


def match_organism(name: str):
    """Find the Organism preset for a free-text organism name (keyword match); None when there is none."""
    low = (name or "").strip().lower()
    for kw, preset in ORGANISM_KEYWORDS:
        if kw in low:
            return Organism.objects.filter(name=preset).first()
    return Organism.objects.filter(name__iexact=name.strip()).first() if name else None


class ReadingSource(models.TextChoices):
    MANUAL = "manual", "Manual"
    CSV = "csv", "CSV import"
    SENSOR = "sensor", "Sensor"


class Reading(models.Model):
    """Online (probe) time series of a batch: temperature, pH, DO. Hours since the batch start."""

    batch = models.ForeignKey(Batch, on_delete=models.CASCADE, related_name="online_readings")
    time_h = models.FloatField(validators=[MinValueValidator(0.0), MaxValueValidator(5000.0)], help_text="h since batch start")
    temperature_c = models.FloatField(validators=[MinValueValidator(-10.0), MaxValueValidator(120.0)], help_text="deg C")
    ph = models.FloatField(validators=[MinValueValidator(0.0), MaxValueValidator(14.0)])
    do_pct = models.FloatField(validators=[MinValueValidator(0.0), MaxValueValidator(100.0)], help_text="% air saturation")
    agitation_rpm = models.FloatField(null=True, blank=True, validators=[MinValueValidator(0.0), MaxValueValidator(5000.0)], help_text="rpm")
    source = models.CharField(max_length=10, choices=ReadingSource.choices, default=ReadingSource.MANUAL)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["time_h", "id"]
        indexes = [models.Index(fields=["batch", "time_h"])]

    def __str__(self) -> str:
        return f"{self.batch.batch_code} reading @ {self.time_h} h"


class BiomassMethod(models.TextChoices):
    OD600 = "OD600", "OD600"
    DCW = "DCW", "Dry cell weight"


class Sample(models.Model):
    """Offline (lab) analysis of a batch: biomass, substrate, product at a time point."""

    batch = models.ForeignKey(Batch, on_delete=models.CASCADE, related_name="samples")
    time_h = models.FloatField(validators=[MinValueValidator(0.0), MaxValueValidator(5000.0)], help_text="h since batch start")
    biomass_g_l = models.FloatField(null=True, blank=True, validators=[MinValueValidator(0.0), MaxValueValidator(500.0)], help_text="g DCW/L (measured)")
    biomass_method = models.CharField(max_length=8, choices=BiomassMethod.choices, default=BiomassMethod.OD600)
    od600 = models.FloatField(null=True, blank=True, validators=[MinValueValidator(0.0), MaxValueValidator(1000.0)], help_text="AU")
    substrate_g_l = models.FloatField(null=True, blank=True, validators=[MinValueValidator(0.0), MaxValueValidator(1000.0)], help_text="g/L")
    product_g_l = models.FloatField(null=True, blank=True, validators=[MinValueValidator(0.0), MaxValueValidator(500.0)], help_text="g/L")
    method_note = models.CharField(max_length=200, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    # QC sign-off: who and when. The name is kept as text so the record survives if the account is deleted.
    qc_verified_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, editable=False, on_delete=models.SET_NULL, related_name="+")
    qc_verified_by_name = models.CharField(max_length=254, blank=True, editable=False)
    qc_verified_at = models.DateTimeField(null=True, blank=True, editable=False)
    # QC rejection (with a reason). A sample is either verified or rejected, never both: the latest decision stands.
    qc_rejected_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, editable=False, on_delete=models.SET_NULL, related_name="+")
    qc_rejected_by_name = models.CharField(max_length=254, blank=True, editable=False)
    qc_rejected_at = models.DateTimeField(null=True, blank=True, editable=False)
    qc_reject_reason = models.CharField(max_length=300, blank=True, editable=False)

    # changing any of these invalidates a QC sign-off
    MEASURED_FIELDS = ("time_h", "biomass_g_l", "biomass_method", "od600", "substrate_g_l", "product_g_l", "method_note")

    class Meta:
        ordering = ["time_h", "id"]
        indexes = [models.Index(fields=["batch", "time_h"])]

    def __str__(self) -> str:
        return f"{self.batch.batch_code} sample @ {self.time_h} h"

    def save(self, *args, **kwargs):
        """Done here (not in a view) so that every way of editing a sample clears its verification."""
        if self.pk and (self.qc_verified_at or self.qc_rejected_at):
            old = type(self).objects.filter(pk=self.pk).values(*self.MEASURED_FIELDS).first()
            if old and any(old[f] != getattr(self, f) for f in self.MEASURED_FIELDS):
                self.qc_verified_by, self.qc_verified_by_name, self.qc_verified_at = None, "", None
                self.qc_rejected_by, self.qc_rejected_by_name, self.qc_rejected_at, self.qc_reject_reason = None, "", None, ""
        super().save(*args, **kwargs)

    @property
    def qc_verified(self) -> bool:
        return self.qc_verified_at is not None

    @property
    def qc_rejected(self) -> bool:
        return self.qc_rejected_at is not None

    def gdcw_per_od(self) -> float:
        org = self.batch.organism_ref
        return org.gdcw_per_od if org else 0.4

    @property
    def biomass_value(self) -> float | None:
        """Biomass in g/L: the measured value, else OD600 x gDCW_per_OD (then `biomass_estimated` is True)."""
        if self.biomass_g_l is not None:
            return self.biomass_g_l
        if self.od600 is not None:
            return round(self.od600 * self.gdcw_per_od(), 4)
        return None

    @property
    def biomass_estimated(self) -> bool:
        return self.biomass_g_l is None and self.od600 is not None


# the upstream records live in upstream.py; importing them here registers them with Django
from .downstream import DownstreamStep, ProductQC  # noqa: E402,F401
from .upstream import (MediaComponent, MediaRecord, ProbeCalibration, SeedTrain, SterilisationRecord, StrainReference)  # noqa: E402,F401
