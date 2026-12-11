"""AFIE Layer 1: organism- and phase-aware range rules with hysteresis and one open alert per variable per batch.

Advisory only: it creates / updates / closes Alert rows; it never changes a batch or a setpoint.
Definitions are documented in docs/SCIENCE.md (AFIE Layer 1).

Band per variable (the "range")
  temperature : setpoint +/- 1.0 deg C. Above the organism's T_max -> Critical regardless of distance (below T_min -> High at least).
  pH          : setpoint +/- half-width, half-width = (pH_max - pH_min)/2 of the organism (+/-0.2 when the batch has no organism preset).
  DO          : lower limit = organism DO_min (30 % for the aerobic presets); no upper rule.
Rules that do not apply
  DO is skipped for anaerobic and microaerophilic organisms, when the preset has DO alerts switched off, and for facultative
  organisms (the yeast ethanol phase) outside the lag phase.
Hysteresis
  An open alert closes only when the value is back inside the band by a margin (0.5 deg C, 0.1 pH, 5 %-points DO).
De-duplication
  At most one open alert per (batch, variable). A repeat updates occurrences, last_seen_at, last_time_h, value and level.
Level (Low -> Critical)
  excess = distance beyond the band edge / reference width (T: 1.0 deg C, pH: band half-width, DO: 10 %-points);
  excess < 0.5 low, < 1 medium, < 2 high, else critical. Staying out of range for >= 1 h raises the level by one step, >= 3 h by two.
  Alert.severity (info / warning / critical, used by the apps' filters) is derived: low -> info, medium/high -> warning, critical -> critical.
"""

from __future__ import annotations

from django.utils import timezone

from batches import phases
from batches.models import Batch, Reading

from .models import Alert, AlertCategory, AlertLevel, AlertSeverity, AlertState

TEMP_BAND_C = 1.0
TEMP_MARGIN_C = 0.5
PH_MARGIN = 0.1
DO_MARGIN = 5.0
DO_SCALE = 10.0
DEFAULT_PH_HALF_WIDTH = 0.2
LEVELS = [AlertLevel.LOW, AlertLevel.MEDIUM, AlertLevel.HIGH, AlertLevel.CRITICAL]
SEVERITY = {AlertLevel.LOW: AlertSeverity.INFO, AlertLevel.MEDIUM: AlertSeverity.WARNING, AlertLevel.HIGH: AlertSeverity.WARNING, AlertLevel.CRITICAL: AlertSeverity.CRITICAL}
CATEGORY = {"temperature": AlertCategory.TEMPERATURE, "ph": AlertCategory.PH, "dissolved_oxygen": AlertCategory.DISSOLVED_OXYGEN}
UNIT = {"temperature": "°C", "ph": "pH", "dissolved_oxygen": "%"}


def do_rule_applies(org, phase: str) -> bool:
    """Whether dissolved-oxygen alerts make sense for this organism in this growth phase."""
    if org is None:
        return True
    if not org.do_alerts or org.oxygen_requirement in ("anaerobic", "microaerophilic"):
        return False
    if org.oxygen_requirement == "facultative" and phase != phases.LAG:
        return False
    return True


def bands(batch) -> dict:
    """{variable: (low, high, reference_width, margin)}; high/low None = no limit on that side."""
    org = batch.organism_ref
    half = (org.ph_max - org.ph_min) / 2 if org else DEFAULT_PH_HALF_WIDTH
    half = max(half, 0.05)
    out = {
        "temperature": (batch.target_temperature - TEMP_BAND_C, batch.target_temperature + TEMP_BAND_C, TEMP_BAND_C, TEMP_MARGIN_C),
        "ph": (batch.target_ph - half, batch.target_ph + half, half, PH_MARGIN),
    }
    do_min = org.do_min if org else 30.0
    out["dissolved_oxygen"] = (do_min, None, DO_SCALE, DO_MARGIN)
    return out


def excess(value: float, low, high, ref: float) -> float:
    """Distance beyond the nearer violated band edge in units of `ref` (0 when inside)."""
    if low is not None and value < low:
        return (low - value) / ref
    if high is not None and value > high:
        return (value - high) / ref
    return 0.0


def inside_with_margin(value: float, low, high, margin: float) -> bool:
    return (low is None or value >= low + margin) and (high is None or value <= high - margin)


def level_for(exc: float, duration_h: float, hard_critical: bool = False, floor: str | None = None) -> str:
    idx = 0 if exc < 0.5 else 1 if exc < 1 else 2 if exc < 2 else 3
    idx += 2 if duration_h >= 3 else 1 if duration_h >= 1 else 0
    if floor == AlertLevel.HIGH:
        idx = max(idx, 2)
    if hard_critical:
        idx = 3
    return LEVELS[min(idx, 3)]


def _texts(variable: str, value: float, batch, level: str, exc_dir: str, hard: str | None):
    sp = {"temperature": batch.target_temperature, "ph": batch.target_ph, "dissolved_oxygen": None}[variable]
    unit = UNIT[variable]
    if variable == "dissolved_oxygen":
        title = f"Low dissolved oxygen: {value:.1f} {unit}"
        msg = "Dissolved oxygen is below the lower limit for this organism."
        rec = "Check agitation and aeration; this is a suggestion only, nothing is changed automatically."
    else:
        label = "Temperature" if variable == "temperature" else "pH"
        title = f"{label} {exc_dir} range: {value:.2f} {unit} (setpoint {sp})"
        msg = f"{label} {value:.2f} {unit} is outside the allowed band around setpoint {sp}." + (f" {hard}" if hard else "")
        rec = "Check the probe calibration and the control loop; this is a suggestion only, nothing is changed automatically."
    return title, msg, rec


def _evaluate_value(batch, variable: str, value: float, time_h: float, phase: str, now) -> str | None:
    """Apply the rules of one variable to one reading. Returns 'opened' / 'updated' / 'closed' / None."""
    low, high, ref, margin = bands(batch)[variable]
    open_alert = Alert.objects.filter(batch=batch, variable=variable, state=AlertState.OPEN).first()
    exc = excess(value, low, high, ref)
    if exc > 0:
        org = batch.organism_ref
        hard_msg = None
        hard = False
        floor = None
        if variable == "temperature" and org is not None:
            if value > org.t_max:
                hard, hard_msg = True, f"It is above the organism's T_max ({org.t_max} °C)."
            elif value < org.t_min:
                floor, hard_msg = AlertLevel.HIGH, f"It is below the organism's T_min ({org.t_min} °C)."
        first_h = open_alert.first_time_h if open_alert and open_alert.first_time_h is not None else time_h
        level = level_for(exc, max(time_h - first_h, 0.0), hard, floor)
        direction = "below" if (low is not None and value < low) else "above"
        title, msg, rec = _texts(variable, value, batch, level, direction, hard_msg)
        if open_alert is None:
            Alert.objects.create(
                batch=batch, variable=variable, category=CATEGORY[variable], severity=SEVERITY[level], level=level, title=title, message=msg,
                recommendation=rec, metric_value=value, threshold_value=low if direction == "below" else high, occurrences=1,
                first_time_h=time_h, last_time_h=time_h, last_seen_at=now, phase=phase, state=AlertState.OPEN,
            )
            return "opened"
        # never downgrade within one episode (hysteresis keeps the episode open until the value is well inside)
        if LEVELS.index(level) < LEVELS.index(open_alert.level or AlertLevel.LOW):
            level = open_alert.level
        open_alert.occurrences += 1
        open_alert.last_seen_at, open_alert.last_time_h = now, time_h
        open_alert.metric_value, open_alert.level, open_alert.severity = value, level, SEVERITY[level]
        open_alert.title, open_alert.message, open_alert.phase = title, msg, phase
        open_alert.save()
        return "updated"
    if open_alert is not None and inside_with_margin(value, low, high, margin):
        open_alert.state, open_alert.closed_at = AlertState.CLOSED, now
        open_alert.save()
        return "closed"
    return None   # inside the band but not by the margin: the open alert stays open, nothing is counted


def evaluate_new_readings(batch: Batch) -> dict:
    """Run Layer 1 over the batch's readings not evaluated yet (in time order) and advance the pointer. Idempotent."""
    rows = list(Reading.objects.filter(batch=batch, id__gt=batch.afie_last_reading_id).order_by("time_h", "id"))
    summary = {"evaluated": len(rows), "opened": 0, "updated": 0, "closed": 0, "skipped_variables": []}
    if not rows:
        return summary
    samples = [(s.time_h, s.biomass_value) for s in batch.samples.all() if s.biomass_value]
    mu_max = batch.organism_ref.mu_max if batch.organism_ref else 0.4
    now = timezone.now()
    for r in rows:
        known = [(t, x) for t, x in samples if t <= r.time_h + 1e-9]
        phase = phases.detect_phase([t for t, _ in known], [x for _, x in known], mu_max) if len(known) >= 2 else phases.UNKNOWN
        checks = [("temperature", r.temperature_c), ("ph", r.ph)]
        if do_rule_applies(batch.organism_ref, phase):
            checks.append(("dissolved_oxygen", r.do_pct))
        elif "dissolved_oxygen" not in summary["skipped_variables"]:
            summary["skipped_variables"].append("dissolved_oxygen")
        for variable, value in checks:
            res = _evaluate_value(batch, variable, value, r.time_h, phase, now)
            if res:
                summary[res] += 1
    Batch.objects.filter(pk=batch.pk).update(afie_last_reading_id=rows[-1].id if rows[-1].id > batch.afie_last_reading_id else batch.afie_last_reading_id)
    batch.afie_last_reading_id = max(r.id for r in rows)
    return summary
