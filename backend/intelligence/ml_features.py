"""Feature definitions shared by the trainer (ml/train_model.py) and the API (/api/ml/predict/).

Kept free of scikit-learn so that importing it can never fail on a machine without the library.
"""

from __future__ import annotations

import math

# Inputs of the two random-forest regressors (all known BEFORE a batch ends).
FEATURES = [
    "s0", "x0", "temperature", "duration_h",                 # the run: start substrate (g/L), start biomass (g/L), mean temperature (C), run time (h)
    "mu_opt", "ks", "y_xs", "alpha", "beta", "kd", "ms", "lag_h",   # kinetic parameters of the organism (preset values, as in the simulator)
    "t_min", "t_opt", "t_max",                                # cardinal temperatures of the organism
]
# Inputs of the isolation forest: how far the batch is from what the forest predicts, plus where it runs on the temperature scale.
ANOMALY_FEATURES = ["log_titre_ratio", "log_yps_ratio", "temp_position"]

TARGETS = ("titre", "yp_s")
MIN_SUBSTRATE_DELTA = 0.5        # g/L: below this, Yp/s is not defined (same rule as batches.science)


def organism_features(org) -> dict:
    """The organism-dependent features from an Organism row (extended-model meaning, as the simulator uses them)."""
    return {"mu_opt": org.mu_max, "ks": org.ks, "y_xs": org.yxs, "alpha": org.a, "beta": org.b, "kd": org.kd, "ms": org.m,
            "lag_h": org.lag_lambda, "t_min": org.t_min, "t_opt": org.t_opt, "t_max": org.t_max}


def vector(values: dict) -> list[float]:
    return [float(values[f]) for f in FEATURES]


def temp_position(temperature: float, t_min: float, t_opt: float, t_max: float) -> float:
    """-1 at t_min, 0 at t_opt, +1 at t_max (piecewise linear)."""
    if temperature >= t_opt:
        return (temperature - t_opt) / max(t_max - t_opt, 1e-9)
    return (temperature - t_opt) / max(t_opt - t_min, 1e-9)


def anomaly_vector(obs_titre: float, obs_yps: float, pred_titre: float, pred_yps: float, position: float) -> list[float]:
    eps = 1e-3
    return [math.log((max(obs_titre, 0.0) + eps) / (max(pred_titre, 0.0) + eps)),
            math.log((max(obs_yps, 0.0) + eps) / (max(pred_yps, 0.0) + eps)), position]


def batch_inputs(batch) -> dict:
    """Features + the observations to compare with, from a batch's lab samples and online readings.

    The run is "from the first to the last lab sample", so a batch that is still running is handled the same way as a finished one.
    Raises ValueError with a plain-words reason when the data are not enough.
    """
    from . import twin_v2  # noqa: F401  (kept for symmetry with the simulator's definitions)
    from batches import science

    org = batch.organism_ref
    if org is None:
        raise ValueError("The batch has no organism preset, so its kinetic parameters are unknown.")
    pts = [p for p in science.batch_points(batch) if p.glucose_g_l is not None and p.product_g_l is not None and p.biomass_g_l is not None]
    if len(pts) < 2:
        raise ValueError("At least two lab samples with biomass, substrate and product are needed.")
    first, last = pts[0], pts[-1]
    duration = last.t - first.t
    if duration <= 0:
        raise ValueError("The first and last lab samples are at the same time.")
    if first.biomass_g_l <= 0 or first.glucose_g_l <= 0:
        raise ValueError("The first lab sample needs biomass and substrate above zero.")
    temps = [p.temperature for p in pts if p.temperature is not None]
    temperature = sum(temps) / len(temps) if temps else float(batch.target_temperature)
    d_s = first.glucose_g_l - last.glucose_g_l
    feats = {"s0": first.glucose_g_l, "x0": first.biomass_g_l, "temperature": temperature, "duration_h": duration, **organism_features(org)}
    return {
        "features": feats,
        "observed": {"titre": last.product_g_l, "yp_s": (last.product_g_l - first.product_g_l) / d_s if d_s >= MIN_SUBSTRATE_DELTA else None},
        "temperature_source": "mean of the online readings" if temps else "batch target temperature (no online readings)",
        "samples_used": len(pts),
    }
