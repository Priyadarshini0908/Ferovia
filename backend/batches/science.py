"""Process-science calculations on BatchReading time series (pure functions, no DB access).

Definitions are documented in docs/SCIENCE.md. Concentrations are g/L, time is hours since the first reading.
"""

from __future__ import annotations

import math
from bisect import bisect_left
from dataclasses import dataclass

# ---- specification limits used for "% time in spec" (documented in docs/SCIENCE.md) ----
TEMP_TOLERANCE_C = 1.0      # |T - setpoint| <= 1.0 deg C
PH_TOLERANCE = 0.2          # |pH - setpoint| <= 0.2
DO_MIN_PERCENT = 20.0       # dissolved oxygen >= 20 % air saturation (no setpoint, lower limit only)

# OD600 -> dry cell weight (g DCW/L per OD unit). A *typical* value; real calibration is strain/instrument specific.
OD_TO_DCW = 0.4

# minimum substrate consumed (g/L) before a yield per substrate is reported (avoids dividing by ~0)
MIN_SUBSTRATE_DELTA = 0.5

PLOT_VARIABLES = {
    "temperature": "deg C",
    "ph": "pH",
    "dissolved_oxygen": "% air sat.",
    "od600": "AU",
    "biomass_g_l": "g/L",
    "glucose_g_l": "g/L",
    "product_g_l": "g/L",
}


@dataclass
class Point:
    """One time point (hours since batch start). Online fields (T, pH, DO) come from Readings (interpolated), offline
    fields (OD600, substrate, product) from Samples (exact values, None where no sample was taken)."""

    t: float
    temperature: float | None
    ph: float | None
    dissolved_oxygen: float | None
    od600: float | None
    glucose_g_l: float | None
    product_g_l: float | None
    biomass_g_l: float | None = None  # measured DCW, or OD600 x gDCW_per_OD (then biomass_estimated)
    biomass_estimated: bool = False


def _interp_online(rows, t: float, attr: str) -> float | None:
    """Linear interpolation of an online series at t (None outside the recorded range or without readings)."""
    if not rows or t < rows[0].time_h - 1e-9 or t > rows[-1].time_h + 1e-9:
        return None
    ts = [r.time_h for r in rows]
    i = bisect_left(ts, t)
    if i < len(ts) and abs(ts[i] - t) < 1e-9:
        return getattr(rows[i], attr)
    if i == 0:
        return getattr(rows[0], attr)
    if i >= len(ts):
        return getattr(rows[-1], attr)
    (r0, r1) = rows[i - 1], rows[i]
    v0, v1 = getattr(r0, attr), getattr(r1, attr)
    return v0 + (v1 - v0) * (t - r0.time_h) / (r1.time_h - r0.time_h)


def to_points(readings, samples=()) -> list[Point]:
    """Merge a batch's online Readings and offline Samples into Points on the union of their time stamps."""
    rd = sorted(readings, key=lambda r: (r.time_h, r.id or 0))
    sm = sorted(samples, key=lambda s: (s.time_h, s.id or 0))
    sample_at = {round(s.time_h, 6): s for s in sm}
    times = sorted({round(r.time_h, 6) for r in rd} | set(sample_at))
    out = []
    for t in times:
        s = sample_at.get(t)
        out.append(Point(
            t=t,
            temperature=_interp_online(rd, t, "temperature_c"), ph=_interp_online(rd, t, "ph"), dissolved_oxygen=_interp_online(rd, t, "do_pct"),
            od600=s.od600 if s else None, glucose_g_l=s.substrate_g_l if s else None, product_g_l=s.product_g_l if s else None,
            biomass_g_l=s.biomass_value if s else None, biomass_estimated=bool(s and s.biomass_estimated),
        ))
    return out


def batch_points(batch) -> list[Point]:
    return to_points(batch.online_readings.all(), batch.samples.filter(qc_rejected_at__isnull=True))   # a sample QC rejected is not data


def _r(x: float | None, nd: int = 3) -> float | None:
    return None if x is None else round(x, nd)


def yield_kpis(points: list[Point]) -> dict:
    """Yp/s, Yx/s, titre and volumetric productivity from first/last readings.

    * Yp/s (g/g)   = (P_end - P_0) / (S_0 - S_end)           product formed per substrate consumed
    * Yx/s (g/g)   = (X_end - X_0) / (S_0 - S_end)           X = OD600 * OD_TO_DCW (estimate; needs OD600)
    * titre (g/L)   = P_end                                   product concentration at the last reading
    * Qp (g/L/h)    = (P_end - P_0) / (t_end - t_0)           volumetric productivity
    Concentration-based (batch-mode) approximation: feed streams are not in the readings, so fed-batch yields
    are only indicative. Returns null for anything that cannot be computed from the data.
    """
    points = [p for p in points if p.glucose_g_l is not None and p.product_g_l is not None]   # sample time points only
    out = {"yp_s": None, "yx_s": None, "titre": None, "productivity": None, "duration_h": None, "readings": len(points)}
    if len(points) < 2:
        if points:
            out["titre"] = _r(points[-1].product_g_l)
        return out
    first, last = points[0], points[-1]
    dur = last.t - first.t
    out["duration_h"] = _r(dur, 2)
    out["titre"] = _r(last.product_g_l)
    d_s = first.glucose_g_l - last.glucose_g_l
    d_p = last.product_g_l - first.product_g_l
    if d_s >= MIN_SUBSTRATE_DELTA:
        out["yp_s"] = _r(d_p / d_s)
        if first.od600 is not None and last.od600 is not None:
            out["yx_s"] = _r((last.od600 - first.od600) * OD_TO_DCW / d_s)
    if dur > 0:
        out["productivity"] = _r(d_p / dur)
    return out


def compute_kpis(points: list[Point], theoretical_yps: float | None = None) -> dict:
    """All batch KPIs from the sample points (units in `KPI_UNITS`); anything not computable is None.

    * titre (g/L)                  P_end
    * Yp/s (g/g)                   (P_end - P0) / (S0 - S_end)
    * % of theoretical             Yp/s / theoretical_Yps x 100            (only when the organism has a theoretical yield)
    * Yx/s (g/g)                   (X_end - X0) / (S0 - S_end), X = DCW or OD600 x gDCW_per_OD (`biomass_estimated`)
    * productivity (g/L/h)         (P_end - P0) / (t_end - t0)
    * substrate conversion (%)     (S0 - S_end) / S0 x 100
    * max observed mu (1/h)        largest ln(X2/X1)/(t2-t1) between consecutive biomass samples
    * doubling time (h)            ln 2 / max observed mu
    * check_data                   true when Yp/s exceeds the theoretical yield (physically impossible, so the data are suspect)
    """
    from .phases import observed_mu

    base = yield_kpis(points)
    sp = [p for p in points if p.glucose_g_l is not None and p.product_g_l is not None]
    out = {
        **base, "samples": len(sp), "pct_of_theoretical": None, "substrate_conversion_pct": None,
        "max_mu_obs": None, "doubling_time_h": None, "theoretical_yps": theoretical_yps,
        "biomass_estimated": any(p.biomass_estimated for p in points), "check_data": False, "check_data_reasons": [], "check_data_samples": [],
    }
    if len(sp) >= 2:
        first, last = sp[0], sp[-1]
        d_s = first.glucose_g_l - last.glucose_g_l
        if first.glucose_g_l > 0:
            out["substrate_conversion_pct"] = _r(100 * d_s / first.glucose_g_l, 1)
        if d_s >= MIN_SUBSTRATE_DELTA and first.biomass_g_l is not None and last.biomass_g_l is not None:
            out["yx_s"] = _r((last.biomass_g_l - first.biomass_g_l) / d_s)       # supersedes the OD-only estimate
    if out["yp_s"] is not None and theoretical_yps:
        out["pct_of_theoretical"] = _r(100 * out["yp_s"] / theoretical_yps, 1)
        if out["yp_s"] > theoretical_yps:
            out["check_data"] = True
            # Yp/s = (P_end - P_0) / (S_0 - S_end): it comes from the first and the last sample that have both substrate and product.
            first, last = sp[0], sp[-1]
            out["check_data_samples"] = [{"time_h": first.t, "role": "first"}, {"time_h": last.t, "role": "last"}]
            out["check_data_reasons"].append(
                f"Yp/s {out['yp_s']} g/g is above the theoretical maximum {theoretical_yps} g/g. It is calculated from the product and substrate of the samples at "
                f"t = {first.t:g} h (product {first.product_g_l:g}, substrate {first.glucose_g_l:g} g/L) and t = {last.t:g} h (product {last.product_g_l:g}, "
                f"substrate {last.glucose_g_l:g} g/L): product rose {last.product_g_l - first.product_g_l:.1f} g/L while substrate fell {first.glucose_g_l - last.glucose_g_l:.1f} g/L. "
                f"Most likely the product value of the t = {last.t:g} h sample is too high: check the data in those two samples.")
    xs = [(p.t, p.biomass_g_l) for p in points if p.biomass_g_l]
    mus = [m for _, m in observed_mu([t for t, _ in xs], [x for _, x in xs])]
    if mus:
        out["max_mu_obs"] = _r(max(mus), 4)
        if max(mus) > 0:
            out["doubling_time_h"] = _r(math.log(2) / max(mus), 2)
    return out


KPI_UNITS = {
    "titre": "g/L", "yp_s": "g/g", "yx_s": "g/g", "productivity": "g/L/h", "pct_of_theoretical": "%",
    "substrate_conversion_pct": "%", "max_mu_obs": "1/h", "doubling_time_h": "h", "duration_h": "h",
}


def batch_kpis(batch) -> dict:
    """KPIs of a batch: the frozen snapshot once the batch is Completed, otherwise computed live from its samples."""
    if batch.kpi_snapshot:
        return {**batch.kpi_snapshot, "frozen": True, "frozen_at": batch.kpi_frozen_at.isoformat() if batch.kpi_frozen_at else None}
    org = batch.organism_ref
    return {**compute_kpis(batch_points(batch), org.theoretical_yps if org else None), "frozen": False, "frozen_at": None}


# Organisms with a different dissolved-oxygen lower limit (microaerophilic).
ORGANISM_DO_MIN = {"lactobacillus plantarum": 5.0}


def do_min_for(organism: str) -> float:
    return ORGANISM_DO_MIN.get((organism or "").strip().lower(), DO_MIN_PERCENT)


def spec_kpis(points: list[Point], target_temperature: float, target_ph: float, do_min: float = DO_MIN_PERCENT) -> dict:
    """Time-weighted % time in spec and deviation from setpoint.

    Each reading represents the interval until the next reading (the last one reuses the previous interval).
    Deviation = |measured - setpoint|: mean (time-weighted) and maximum.
    """
    keys = ("temperature", "ph", "dissolved_oxygen", "overall")
    out = {f"pct_in_spec_{k}": None for k in keys}
    out.update({"mean_abs_dev_temperature": None, "max_abs_dev_temperature": None,
                "mean_abs_dev_ph": None, "max_abs_dev_ph": None})
    points = [p for p in points if p.temperature is not None and p.ph is not None and p.dissolved_oxygen is not None]   # online data only
    if not points:
        return out
    if len(points) == 1:
        w = [1.0]
    else:
        w = [points[i + 1].t - points[i].t for i in range(len(points) - 1)]
        w.append(w[-1])
    total = sum(w) or 1.0
    in_t = in_p = in_o = in_all = 0.0
    dev_t = dev_p = 0.0
    for p, wi in zip(points, w):
        ok_t = abs(p.temperature - target_temperature) <= TEMP_TOLERANCE_C
        ok_p = abs(p.ph - target_ph) <= PH_TOLERANCE
        ok_o = p.dissolved_oxygen >= do_min
        in_t += wi * ok_t
        in_p += wi * ok_p
        in_o += wi * ok_o
        in_all += wi * (ok_t and ok_p and ok_o)
        dev_t += wi * abs(p.temperature - target_temperature)
        dev_p += wi * abs(p.ph - target_ph)
    out["pct_in_spec_temperature"] = _r(100 * in_t / total, 1)
    out["pct_in_spec_ph"] = _r(100 * in_p / total, 1)
    out["pct_in_spec_dissolved_oxygen"] = _r(100 * in_o / total, 1)
    out["pct_in_spec_overall"] = _r(100 * in_all / total, 1)
    out["mean_abs_dev_temperature"] = _r(dev_t / total)
    out["max_abs_dev_temperature"] = _r(max(abs(p.temperature - target_temperature) for p in points))
    out["mean_abs_dev_ph"] = _r(dev_p / total, 3)
    out["max_abs_dev_ph"] = _r(max(abs(p.ph - target_ph) for p in points), 3)
    return out


def interpolate(points: list[Point], variable: str, hours: list[float]) -> list[float | None]:
    """Linear interpolation of a variable at the given elapsed hours; None outside the batch's time range."""
    series = [(p.t, getattr(p, variable)) for p in points if getattr(p, variable) is not None]
    if not series:
        return [None] * len(hours)
    ts = [t for t, _ in series]
    out: list[float | None] = []
    for h in hours:
        if h < ts[0] - 1e-9 or h > ts[-1] + 1e-9:
            out.append(None)
            continue
        i = bisect_left(ts, h)
        if i == 0:
            out.append(_r(series[0][1]))
        elif i >= len(ts):
            out.append(_r(series[-1][1]))
        else:
            (t0, v0), (t1, v1) = series[i - 1], series[i]
            out.append(_r(v0 if t1 == t0 else v0 + (v1 - v0) * (h - t0) / (t1 - t0)))
    return out


def time_grid(max_hours: float, n: int = 25) -> list[float]:
    if max_hours <= 0:
        return [0.0]
    step = max_hours / (n - 1)
    return [round(i * step, 3) for i in range(n)]


def envelope(golden_series: list[list[float | None]]) -> dict:
    """Per-time-point min / mean / max across golden batches (None where fewer than one golden batch has data).

    With only two golden batches per organism the band is simply the range between them; it is a reference
    corridor, not a statistical confidence interval (documented in docs/SCIENCE.md).
    """
    n = len(golden_series[0]) if golden_series else 0
    lo, mean, hi = [], [], []
    for i in range(n):
        vals = [s[i] for s in golden_series if s[i] is not None]
        if vals:
            lo.append(_r(min(vals)))
            hi.append(_r(max(vals)))
            mean.append(_r(sum(vals) / len(vals)))
        else:
            lo.append(None)
            hi.append(None)
            mean.append(None)
    return {"min": lo, "mean": mean, "max": hi}


GLOSSARY = [
    {"term": "Yp/s", "unit": "g/g", "definition": "Product yield on substrate: grams of product formed per gram of substrate (glucose) consumed. (P_end - P_0) / (S_0 - S_end), concentration-based; indicative only for fed-batch runs because feed is not in the readings."},
    {"term": "Yx/s", "unit": "g/g", "definition": "Biomass yield on substrate: grams of dry cell weight formed per gram of substrate consumed. Biomass is the measured dry cell weight, or OD600 x gDCW_per_OD of the organism (typical factor 0.4 g/L per OD unit, needs per-strain calibration), then labelled estimated; not reported without either."},
    {"term": "% of theoretical yield", "unit": "%", "definition": "Yp/s divided by the organism's theoretical maximum Yp/s (ethanol 0.511 g/g, citric acid 1.067 g/g, lactic acid 1.0 g/g) x 100. Shown only for organisms with a stoichiometric maximum. A Yp/s above the maximum is flagged 'check data'."},
    {"term": "Substrate conversion", "unit": "%", "definition": "Share of the initial substrate consumed: (S0 - S_end) / S0 x 100, from the first and last samples."},
    {"term": "Max observed mu", "unit": "1/h", "definition": "Largest specific growth rate ln(X2/X1)/(t2-t1) between two consecutive biomass samples. Noisy with few samples. It is an observation, not a fitted mu_max."},
    {"term": "Doubling time", "unit": "h", "definition": "ln 2 / max observed mu."},
    {"term": "Frozen KPIs", "unit": "", "definition": "When a batch is set to Completed its KPIs are stored; later edits or samples do not change them. Re-opening the batch makes them live again."},
    {"term": "Titre", "unit": "g/L", "definition": "Product concentration at the last reading of the run (end-of-run titre)."},
    {"term": "Volumetric productivity", "unit": "g/L/h", "definition": "Product formed per litre of broth per hour: (P_end - P_0) / elapsed hours. Qp."},
    {"term": "% time in spec", "unit": "%", "definition": "Share of run time (time-weighted) with temperature within +/-1.0 deg C and pH within +/-0.2 of setpoint and dissolved oxygen at or above 20 % (5 % for the microaerophilic Lactobacillus plantarum). 'Overall' requires all three at once."},
    {"term": "Deviation from setpoint", "unit": "deg C / pH", "definition": "Absolute difference between measured value and setpoint: time-weighted mean and maximum over the run."},
    {"term": "Golden batch", "unit": "", "definition": "A completed reference run that met specification. Two golden batches per organism define the reference envelope (min-max corridor) that other runs of the same organism are compared against."},
    {"term": "Envelope", "unit": "", "definition": "Corridor between the lowest and highest golden-batch value at each elapsed hour. With two golden batches it is their range, not a statistical confidence interval."},
    {"term": "OD600", "unit": "AU", "definition": "Optical density at 600 nm, a quick proxy for cell density."},
    {"term": "DO", "unit": "% air saturation", "definition": "Dissolved oxygen as a percentage of air saturation."},
]

DEFAULT_SPEC = {
    "temperature_tolerance_c": TEMP_TOLERANCE_C,
    "ph_tolerance": PH_TOLERANCE,
    "dissolved_oxygen_min_percent": DO_MIN_PERCENT,
    "od600_to_dcw_g_l": OD_TO_DCW,
}
