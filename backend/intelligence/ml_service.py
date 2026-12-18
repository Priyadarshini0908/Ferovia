"""Loads the trained model bundle once and answers predictions. Everything here fails soft: a missing library or file means
`MlUnavailable`, never a crash of the rest of the API (scikit-learn is imported only when a prediction is asked for)."""

from __future__ import annotations

import json
from pathlib import Path

from . import ml_features as F

MODEL_DIR = Path(__file__).resolve().parent / "ml_model"
MODEL_FILE = MODEL_DIR / "ferovia_ml.joblib"
_bundle = None


class MlUnavailable(Exception):
    pass


def load():
    global _bundle
    if _bundle is not None:
        return _bundle
    try:
        import joblib

        bundle = joblib.load(MODEL_FILE)
    except FileNotFoundError as exc:
        raise MlUnavailable("The model file is not installed on this server.") from exc
    except Exception as exc:  # noqa: BLE001 - scikit-learn missing, version mismatch, corrupt file ...
        raise MlUnavailable(f"The model could not be loaded ({type(exc).__name__}).") from exc
    if bundle.get("features") != F.FEATURES or bundle.get("anomaly_features") != F.ANOMALY_FEATURES:
        raise MlUnavailable("The model file does not match this version of the code.")
    _bundle = bundle
    return bundle


def model_info() -> dict:
    b = load()
    m = b["meta"]
    return {"version": m["version"], "trained_at": m["trained_at"], "n_simulated": m["n_simulated"], "n_real": m["n_real"],
            "scikit_learn": m["sklearn_version"], "note": "Trained mostly on the Kinetic Simulator with noise; see docs/ML_MODEL.md."}


def _forest_stats(rf, x):
    """Mean prediction and the 10th/90th percentile over the trees (spread of the forest, NOT a calibrated interval)."""
    import numpy as np

    preds = np.array([t.predict(x)[0] for t in rf.estimators_])
    return float(preds.mean()), float(np.percentile(preds, 10)), float(np.percentile(preds, 90))


def predict(features: dict, observed: dict | None = None) -> dict:
    b = load()
    x = [F.vector(features)]
    titre, t_lo, t_hi = _forest_stats(b["titre"], x)
    yps, y_lo, y_hi = _forest_stats(b["yp_s"], x)
    out = {
        "titre_g_l": round(max(titre, 0.0), 3), "titre_range_g_l": [round(max(t_lo, 0.0), 3), round(max(t_hi, 0.0), 3)],
        "yp_s_g_g": round(max(yps, 0.0), 4), "yp_s_range_g_g": [round(max(y_lo, 0.0), 4), round(max(y_hi, 0.0), 4)],
        "range_meaning": "10th to 90th percentile over the forest's trees: a spread, not a calibrated confidence interval",
    }
    anomaly = None
    if observed and observed.get("yp_s") is not None:
        pos = F.temp_position(features["temperature"], features["t_min"], features["t_opt"], features["t_max"])
        v = F.anomaly_vector(observed["titre"], observed["yp_s"], titre, yps, pos)
        iso = b["anomaly"]
        score = float(iso.decision_function([v])[0])          # < 0 = more unusual than the cut-off
        anomaly = {"is_anomaly": score < b["anomaly_threshold"], "score": round(score, 4), "threshold": round(b["anomaly_threshold"], 4),
                   "titre_observed_over_predicted": round(2.718281828 ** v[0], 3), "yp_s_observed_over_predicted": round(2.718281828 ** v[1], 3)}
    return {"predictions": out, "anomaly": anomaly}


def metrics() -> dict:
    p = MODEL_DIR / "metrics.json"
    return json.loads(p.read_text(encoding="utf-8")) if p.exists() else {}
