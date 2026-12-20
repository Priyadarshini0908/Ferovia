"""Deterministic, kinetically plausible demo time series for the seeded batches (used by `seed_demo`).

Curves: logistic growth, product formation lagging growth, substrate consumed in proportion to both so that the
resulting Yp/s equals the organism's yield parameter. Noise is seeded per batch code, so every deploy is identical.
These are SYNTHETIC demo data, not measurements.
"""

from __future__ import annotations

import math
import random
import zlib

STEP_H = 0.5
OD_PER_DCW = 1 / 0.4  # inverse of science.OD_TO_DCW

# organism -> process parameters (golden / reference run)
PROFILES = {
    "Saccharomyces cerevisiae": dict(code="SCE", T=30.0, pH=5.0, dur=24, P=20.0, X=7.0, Yps=0.44, S_res=2.0, DO=35.0, V=500.0, product="ethanol"),
    "Escherichia coli": dict(code="ECO", T=37.0, pH=7.0, dur=24, P=10.0, X=12.0, Yps=0.25, S_res=2.0, DO=28.0, V=1200.0, product="recombinant protein"),
    "Aspergillus niger": dict(code="ANI", T=28.0, pH=4.2, dur=24, P=44.0, X=15.0, Yps=0.70, S_res=3.0, DO=50.0, V=2500.0, product="citric acid"),
    "Lactobacillus plantarum": dict(code="LPL", T=35.0, pH=5.8, dur=24, P=30.0, X=9.5, Yps=0.88, S_res=2.0, DO=12.0, V=300.0, product="lactic acid"),
    "Pichia pastoris": dict(code="PPA", T=29.0, pH=6.0, dur=24, P=12.0, X=18.0, Yps=0.15, S_res=4.0, DO=40.0, V=750.0, product="secreted protein"),
    "Corynebacterium glutamicum": dict(code="CGL", T=32.0, pH=6.8, dur=36, P=14.0, X=6.0, Yps=0.55, S_res=2.0, DO=30.0, V=400.0, product="succinate"),
    "Bacillus subtilis": dict(code="BSU", T=37.0, pH=7.2, dur=24, P=2.4, X=4.0, Yps=0.10, S_res=2.0, DO=25.0, V=1000.0, product="riboflavin"),
}

# per-seeded-batch scenario: run length, quality (amplitude), optional end drift, OD600 available?
SCENARIOS = {
    "FERM-2026-001": dict(hours=18, q=0.98),
    "FERM-2026-002": dict(hours=12, q=0.92, end_T=38.6, end_pH=6.7, end_DO=24.0, drift_from=0.55),
    "FERM-2026-003": dict(hours=24, q=0.97),
    "FERM-2026-004": dict(hours=24, q=1.0, no_od=True),
    "FERM-2026-006": dict(hours=20, q=0.80, end_T=31.5, end_pH=6.6, drift_from=0.7),
    "FERM-2026-007": dict(hours=24, q=0.45, end_T=41.8, end_pH=8.1, end_DO=10.0, drift_from=0.6),
    "FERM-2026-008": dict(hours=10, q=1.02),
    "FERM-2026-009": dict(hours=24, q=0.99),
    "FERM-2026-010": dict(hours=24, q=1.0),
}
GOLD_QUALITY = {"A": 1.0, "B": 0.97}


def _logistic(s: float, centre: float, k: float = 9.0) -> float:
    f = lambda x: 1.0 / (1.0 + math.exp(-k * (x - centre)))  # noqa: E731
    return (f(min(max(s, 0.0), 1.0)) - f(0.0)) / (f(1.0) - f(0.0))


def generate(profile: dict, hours: float, rng: random.Random, *, q: float = 1.0, volume: float | None = None,
             end_T: float | None = None, end_pH: float | None = None, end_DO: float | None = None,
             drift_from: float = 0.6, no_od: bool = False, golden_wobble: float = 0.0) -> list[dict]:
    """Return dicts of reading values at STEP_H spacing from t=0 to `hours` (inclusive)."""
    full = float(profile["dur"])
    n = int(round(hours / STEP_H))
    d_s_total = profile["P"] / profile["Yps"]
    s0 = d_s_total + profile["S_res"]
    x0, p0 = 0.3, 0.0
    vol = volume or profile["V"]
    rows = []
    for i in range(n + 1):
        t = i * STEP_H
        s = t / full
        fx = _logistic(min(1.0, s * 1.3), 0.35)       # growth finishes earlier
        fp = _logistic(max(0.0, s - 0.08) / 0.92, 0.5)  # product lags growth
        x = x0 + (profile["X"] * q - x0) * fx
        p = p0 + profile["P"] * q * fp
        sub = max(s0 - d_s_total * q * (0.35 * fx + 0.65 * fp), 0.0)
        bump = math.exp(-(((s - 0.45) / 0.28) ** 2))
        do = 95.0 - (95.0 - profile["DO"]) * bump
        temp, ph = profile["T"], profile["pH"]
        last = i == n
        if end_T is not None and t / hours > drift_from:
            r = (t / hours - drift_from) / (1 - drift_from)
            temp += (end_T - profile["T"]) * r
            ph += (end_pH - profile["pH"]) * r if end_pH is not None else 0.0
            if end_DO is not None:
                do += (end_DO - do) * r
        noise = 0.0 if last and end_T is not None else 1.0
        temp += rng.gauss(0, 0.15) * noise + golden_wobble * math.sin(t / 3)
        ph += rng.gauss(0, 0.03) * noise
        do += rng.gauss(0, 1.0) * noise
        if last and end_T is not None:
            temp, ph = end_T, end_pH if end_pH is not None else ph
            if end_DO is not None:
                do = end_DO
        rows.append(
            dict(
                t=t, temperature=round(temp, 2), ph=round(ph, 3), dissolved_oxygen=round(min(max(do, 0.5), 100.0), 1),
                od600=None if no_od else round(max(x * OD_PER_DCW * (1 + rng.gauss(0, 0.02)), 0.0), 2),
                glucose_g_l=round(max(sub * (1 + rng.gauss(0, 0.01)), 0.0), 2),
                product_g_l=round(max(p * (1 + rng.gauss(0, 0.01)), 0.0), 3), volume_l=round(vol, 1), x_dcw=round(x, 3),
            )
        )
    return rows


def rng_for(code: str) -> random.Random:
    return random.Random(zlib.crc32(code.encode()))


SAMPLE_EVERY = 4   # offline lab samples every 2 h (online readings every 0.5 h), plus the last point


def build_series(batch, rows):
    """Split generated rows into online Readings (every row) and offline Samples (every SAMPLE_EVERY-th row and the last)."""
    from .models import Reading, Sample

    readings = [
        Reading(batch=batch, time_h=r["t"], temperature_c=r["temperature"], ph=r["ph"], do_pct=r["dissolved_oxygen"], source="manual")
        for r in rows
    ]
    last = len(rows) - 1
    samples = [
        Sample(
            batch=batch, time_h=r["t"], biomass_method="OD600", od600=r["od600"], substrate_g_l=r["glucose_g_l"], product_g_l=r["product_g_l"],
            biomass_g_l=None if r["od600"] is not None else round(r["x_dcw"], 3), method_note="synthetic demo data",
        )
        for i, r in enumerate(rows) if i % SAMPLE_EVERY == 0 or i == last
    ]
    return readings, samples
