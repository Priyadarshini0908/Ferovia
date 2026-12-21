"""Growth-phase detection from biomass samples (pure functions; rules documented in docs/SCIENCE.md).

mu_obs = ln(X2/X1)/(t2 - t1) (1/h) between consecutive samples with X > 0.
Reference mu_max comes from the organism preset (or, later, from the batch's fit).

* death:        the last two intervals are both negative and below -0.1*mu_max (negative beyond the noise band;
                the spec says "mu_obs < 0 for 2 intervals" - the band keeps a noisy plateau from being called death)
* lag:          no exponential interval seen yet and mu_obs < 0.1*mu_max
* exponential:  mu_obs >= 0.5*mu_max
* deceleration: 0.1*mu_max <= mu_obs < 0.5*mu_max
* stationary:   |mu_obs| < 0.1*mu_max after an exponential interval had been seen
"""

from __future__ import annotations

import math

LAG, EXPONENTIAL, DECELERATION, STATIONARY, DEATH = "lag", "exponential", "deceleration", "stationary", "death"
UNKNOWN = "unknown"


def observed_mu(times: list[float], biomass: list[float]) -> list[tuple[float, float]]:
    """[(t_mid, mu_obs)] for consecutive pairs with positive biomass and increasing time."""
    out = []
    for (t1, x1), (t2, x2) in zip(zip(times, biomass), zip(times[1:], biomass[1:])):
        if x1 and x2 and x1 > 0 and x2 > 0 and t2 > t1:
            out.append(((t1 + t2) / 2, math.log(x2 / x1) / (t2 - t1)))
    return out


def classify_interval(mu: float, mu_max: float, seen_exponential: bool) -> str:
    if mu >= 0.5 * mu_max:
        return EXPONENTIAL
    if mu >= 0.1 * mu_max:
        return DECELERATION
    if abs(mu) < 0.1 * mu_max:
        return STATIONARY if seen_exponential else LAG
    return DEATH if seen_exponential else LAG   # strongly negative before any growth: treated as lag (noise / inoculum decay)


def detect_phase(times: list[float], biomass: list[float], mu_max: float) -> str:
    """Current growth phase (the phase of the latest interval, with the death rule over the last two)."""
    mus = [m for _, m in observed_mu(times, biomass)]
    if not mus or mu_max <= 0:
        return UNKNOWN
    seen_exp = False
    phases = []
    for m in mus:
        ph = classify_interval(m, mu_max, seen_exp)
        if ph == EXPONENTIAL:
            seen_exp = True
        phases.append(ph)
    if len(mus) >= 2 and seen_exp and mus[-1] < -0.1 * mu_max and mus[-2] < -0.1 * mu_max:
        return DEATH
    return phases[-1] if phases[-1] != DEATH else STATIONARY


def phase_series(times: list[float], biomass: list[float], mu_max: float) -> list[dict]:
    """Per-interval phases (for charts): [{t_start, t_end, mu_obs, phase}]."""
    out, seen_exp = [], False
    for (t1, x1), (t2, x2) in zip(zip(times, biomass), zip(times[1:], biomass[1:])):
        if not (x1 and x2 and x1 > 0 and x2 > 0 and t2 > t1):
            continue
        mu = math.log(x2 / x1) / (t2 - t1)
        ph = classify_interval(mu, mu_max, seen_exp)
        if ph == EXPONENTIAL:
            seen_exp = True
        out.append({"t_start": t1, "t_end": t2, "mu_obs": round(mu, 4), "phase": ph})
    return out


def batch_phase(batch) -> str:
    """Growth phase of a batch, detected from its biomass samples. Blank before the run starts (planned, prepared): those are
    lifecycle stages, not growth phases. Finished batches show the phase they ended in."""
    status = getattr(batch, "status", "")
    if status in ("planned", "prepared"):
        return ""
    org = getattr(batch, "organism_ref", None)
    mu_max = org.mu_max if org else 0.4
    rows = [(s.time_h, s.biomass_value) for s in batch.samples.all() if s.biomass_value]
    if len(rows) < 2:
        return UNKNOWN
    return detect_phase([t for t, _ in rows], [x for _, x in rows], mu_max)
