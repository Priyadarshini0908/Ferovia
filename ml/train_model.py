"""Train the Ferovia ML models: RandomForestRegressor (final titre, Yp/s) and IsolationForest (anomalies).

Data: (1) the project's own Kinetic Simulator (backend/intelligence/twin_v2.py, Monod/Luedeking-Piret + RK4) run over
many parameter and process combinations, with noise added; (2) the batches in the database (needs DATABASE_URL), used as
an external check and added to the final training set.

Run (from D:\\First_Project, with the backend virtual environment):
    set DJANGO_SECRET_KEY=local-only  &  set DATABASE_URL=sqlite:///path/to/migrated-and-seeded.sqlite3
    backend\\.venv\\Scripts\\python.exe -I -s ml\\train_model.py            (see ml/README.md)

Writes backend/intelligence/ml_model/ferovia_ml.joblib and metrics.json (+ ml/reports/). Seeds are fixed: same inputs, same model.
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import math
import os
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
BACKEND = ROOT / "backend"
sys.path.insert(0, str(BACKEND))
os.environ.setdefault("DJANGO_SETTINGS_MODULE", "ferovia.settings")

import numpy as np  # noqa: E402
import django  # noqa: E402

django.setup()

import joblib  # noqa: E402
import sklearn  # noqa: E402
from sklearn.ensemble import IsolationForest, RandomForestRegressor  # noqa: E402
from sklearn.linear_model import Ridge  # noqa: E402
from sklearn.metrics import mean_absolute_error, mean_squared_error, r2_score  # noqa: E402
from sklearn.model_selection import GroupKFold, train_test_split  # noqa: E402

from intelligence import ml_features as F  # noqa: E402
from intelligence import twin_v2  # noqa: E402

VERSION = "1.0"
SEED = 20261218
OUT_MODEL = BACKEND / "intelligence" / "ml_model"
OUT_REPORT = ROOT / "ml" / "reports"

# noise model (documented in docs/ML_MODEL.md)
STRAIN_SIGMA = 0.25          # log-normal spread of every kinetic parameter around the organism preset (strain-to-strain variation)
INPUT_NOISE = dict(s0=0.03, x0=0.05, temperature=0.3)   # relative (s0, x0) / absolute C (temperature) measurement error on the inputs
TARGET_NOISE = 0.05          # relative (multiplicative) lab-assay error on titre and Yp/s


def organism_table():
    from batches.models import Organism
    return list(Organism.objects.all())


def draw_case(rng, org) -> dict:
    """One simulated batch: organism preset x strain variation, and a process that is plausible for it."""
    ln = lambda v, s=STRAIN_SIGMA: float(v * math.exp(rng.normal(0, s)))  # noqa: E731
    t_min, t_opt, t_max = org.t_min, org.t_opt, org.t_max
    p = dict(
        model="extended", mu_opt=ln(org.mu_max), ks=ln(org.ks), y_xs=min(ln(org.yxs), 0.9), alpha=ln(org.a), beta=ln(org.b) if org.b > 0 else 0.0,
        kd=ln(org.kd) if org.kd > 0 else 0.0, ms=ln(org.m) if org.m > 0 else 0.0, lag_h=ln(org.lag_lambda) if org.lag_lambda > 0 else 0.0,
        t_min=t_min, t_opt=t_opt, t_max=t_max,
        s0=float(rng.uniform(10, 120)), x0=float(math.exp(rng.uniform(math.log(0.1), math.log(3.0)))),
        duration_hours=float(rng.uniform(6, 48)),
    )
    temp = float(np.clip(t_opt + rng.normal(0, 3.0), t_min + 2, t_max - 2))
    p["temperature"] = temp
    p["dt"] = 0.5
    return p


def run_case(p: dict):
    """Simulate; returns (titre, yp_s or None, summary) or None if the simulator refuses the case."""
    try:
        sim = twin_v2.simulate(p)
    except ValueError:
        return None
    s = sim["summary"]
    return s["titre"], s["yp_s"], s


def feature_dict(p: dict) -> dict:
    return {"s0": p["s0"], "x0": p["x0"], "temperature": p["temperature"], "duration_h": p["duration_hours"], "mu_opt": p["mu_opt"], "ks": p["ks"],
            "y_xs": p["y_xs"], "alpha": p["alpha"], "beta": p["beta"], "kd": p["kd"], "ms": p["ms"], "lag_h": p["lag_h"],
            "t_min": p["t_min"], "t_opt": p["t_opt"], "t_max": p["t_max"]}


def build_dataset(n: int, orgs, rng):
    rows = []
    attempts = 0
    while len(rows) < n and attempts < n * 3:
        attempts += 1
        gi = int(rng.integers(len(orgs)))
        p = draw_case(rng, orgs[gi])
        res = run_case(p)
        if res is None:
            continue
        titre, yps, _ = res
        if yps is None:                      # fewer than 0.5 g/L substrate used: Yp/s is undefined, same rule as the app
            continue
        rows.append((p, titre, yps, gi))
    return rows


def noisy_inputs(rng, f: dict) -> dict:
    g = dict(f)
    g["s0"] = f["s0"] * (1 + rng.normal(0, INPUT_NOISE["s0"]))
    g["x0"] = max(f["x0"] * (1 + rng.normal(0, INPUT_NOISE["x0"])), 1e-3)
    g["temperature"] = f["temperature"] + rng.normal(0, INPUT_NOISE["temperature"])
    return g


def metrics(y, pred) -> dict:
    return {"r2": round(float(r2_score(y, pred)), 4), "mae": round(float(mean_absolute_error(y, pred)), 4),
            "rmse": round(float(math.sqrt(mean_squared_error(y, pred))), 4)}


def rf():
    return RandomForestRegressor(n_estimators=80, max_depth=14, min_samples_leaf=8, max_features=0.7, n_jobs=-1, random_state=SEED)


def real_batches():
    """(inputs, observed, batch_code, status) of every batch with enough lab data. Seeded demo batches are SYNTHETIC curves."""
    from batches.models import Batch
    out = []
    for b in Batch.objects.select_related("organism_ref").all():
        try:
            d = F.batch_inputs(b)
        except ValueError:
            continue
        if d["observed"]["yp_s"] is None:
            continue
        out.append((d, b.batch_code, b.status))
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--n", type=int, default=6000, help="number of simulated batches")
    ap.add_argument("--no-save", action="store_true")
    ap.add_argument("--fpr", type=float, default=0.05, help="share of healthy calibration runs the anomaly detector may flag (the operating point)")
    args = ap.parse_args()
    t0 = time.time()
    rng = np.random.default_rng(SEED)
    orgs = organism_table()
    if not orgs:
        sys.exit("No organism presets in the database (migrate + seed_demo first).")
    print(f"organism presets: {len(orgs)}; simulating {args.n} batches ...", flush=True)
    rows = build_dataset(args.n, orgs, rng)
    n = len(rows)
    print(f"  {n} usable simulated batches in {time.time() - t0:.0f}s", flush=True)

    truth = np.array([[r[1], r[2]] for r in rows])                           # noise-free simulator output
    groups = np.array([r[3] for r in rows])
    X_clean = np.array([F.vector(feature_dict(r[0])) for r in rows])
    X = np.array([F.vector(noisy_inputs(rng, feature_dict(r[0]))) for r in rows])            # what a sensor/lab would give
    Y = truth * (1 + rng.normal(0, TARGET_NOISE, truth.shape))                               # assay noise on the answers
    Y = np.clip(Y, 0, None)

    # ---------------------------------------------------------------- regression: honest hold-out
    idx = np.arange(n)
    tr, rest = train_test_split(idx, test_size=0.30, random_state=SEED)
    cal, te = train_test_split(rest, test_size=0.5, random_state=SEED)       # cal: used for the anomaly detector only; te: untouched test
    report = {"version": VERSION, "trained_at": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"), "seed": SEED,
              "n_simulated": n, "split": {"train": len(tr), "calibration": len(cal), "test": len(te)},
              "noise": {"strain_sigma_lognormal": STRAIN_SIGMA, "input_noise": INPUT_NOISE, "target_noise_relative": TARGET_NOISE},
              "versions": {"scikit_learn": sklearn.__version__, "numpy": np.__version__}}
    models = {}
    out = {}
    for k, name in enumerate(F.TARGETS):
        m = rf().fit(X[tr], Y[tr, k])
        models[name] = m
        pred = m.predict(X[te])
        base = Ridge(alpha=1.0).fit(X[tr], Y[tr, k]).predict(X[te])
        out[name] = {
            "vs_noisy_test_labels": metrics(Y[te, k], pred),
            "vs_noise_free_simulator": metrics(truth[te, k], pred),
            "baseline_mean_predictor": metrics(Y[te, k], np.full(len(te), Y[tr, k].mean())),
            "baseline_ridge_regression": metrics(Y[te, k], base),
            "test_label_mean": round(float(Y[te, k].mean()), 3), "test_label_std": round(float(Y[te, k].std()), 3),
        }
        print(f"  {name}: R2 {out[name]['vs_noisy_test_labels']['r2']}  MAE {out[name]['vs_noisy_test_labels']['mae']}  RMSE {out[name]['vs_noisy_test_labels']['rmse']}", flush=True)
    report["holdout"] = out

    # ---------------------------------------------------------------- harder: leave one organism preset out
    grp = {}
    for k, name in enumerate(F.TARGETS):
        scores = []
        for a, b in GroupKFold(n_splits=min(len(orgs), 6)).split(X, Y[:, k], groups):
            m = rf().fit(X[a], Y[a, k])
            scores.append(metrics(Y[b, k], m.predict(X[b])))
        grp[name] = {"r2_per_fold": [s["r2"] for s in scores], "r2_mean": round(float(np.mean([s["r2"] for s in scores])), 4),
                     "mae_mean": round(float(np.mean([s["mae"] for s in scores])), 4), "rmse_mean": round(float(np.mean([s["rmse"] for s in scores])), 4)}
    report["leave_one_organism_out"] = grp
    print("  leave-organism-out R2:", {k: v["r2_mean"] for k, v in grp.items()}, flush=True)

    # ---------------------------------------------------------------- anomaly detector (trained on healthy runs only)
    def anomaly_rows(idxs, params_fault=None):
        vecs = []
        for i in idxs:
            p, t_true, y_true, gi = rows[i]
            q = dict(p)
            if params_fault:
                q = params_fault(q, rng)
            res = run_case(q)
            if res is None or res[1] is None:
                continue
            obs_t, obs_y = res[0] * (1 + rng.normal(0, TARGET_NOISE)), res[1] * (1 + rng.normal(0, TARGET_NOISE))
            f = noisy_inputs(rng, feature_dict(p))            # what the operator knows: the NOMINAL organism and the measured conditions
            x = [F.vector(f)]
            pt, py = float(models["titre"].predict(x)[0]), float(models["yp_s"].predict(x)[0])
            pos = F.temp_position(f["temperature"], f["t_min"], f["t_opt"], f["t_max"])
            vecs.append(F.anomaly_vector(obs_t, obs_y, pt, py, pos))
        return np.array(vecs)

    healthy_cal = anomaly_rows(cal)
    iso = IsolationForest(n_estimators=200, contamination="auto", random_state=SEED).fit(healthy_cal)
    threshold = float(np.percentile(iso.decision_function(healthy_cal), 100 * args.fpr))   # about args.fpr of healthy calibration runs flagged
    healthy_te = anomaly_rows(te)
    fpr = float((iso.decision_function(healthy_te) < threshold).mean())
    faults = {
        "growth_stalled (mu_max x0.3: contamination, inhibition)": lambda q, r: {**q, "mu_opt": q["mu_opt"] * 0.3},
        "product_failure (product formation x0.25)": lambda q, r: {**q, "alpha": q["alpha"] * 0.25, "beta": q["beta"] * 0.25},
        "substrate_error (start substrate mis-recorded x1.8; sim runs with real one)": lambda q, r: {**q, "s0": q["s0"]},  # replaced below
        "wasteful_metabolism (biomass yield x0.4)": lambda q, r: {**q, "y_xs": q["y_xs"] * 0.4},
        "severe_cold_or_heat (T moved to t_min+2 C / t_max-1 C)": lambda q, r: {**q, "temperature": (q["t_min"] + 2) if r.random() < 0.5 else (q["t_max"] - 1)},
        "mild_drift (mu_max x0.8, product x0.85)": lambda q, r: {**q, "mu_opt": q["mu_opt"] * 0.8, "alpha": q["alpha"] * 0.85},
    }
    fault_report = {}
    for name, fn in faults.items():
        if name.startswith("substrate_error"):
            # observed titre/Yp/s computed from a run whose real S0 differs from the recorded one (the prediction uses the recorded value)
            def fn(q, r):  # noqa: F811
                return {**q, "s0": q["s0"] * 0.55}
        v = anomaly_rows(te, fn)
        rate = float((iso.decision_function(v) < threshold).mean()) if len(v) else None
        fault_report[name] = {"n": int(len(v)), "detected": None if rate is None else round(rate, 3)}
    report["anomaly"] = {"model": "IsolationForest(200 trees) on [log(titre obs/pred), log(Yp/s obs/pred), temperature position]",
                         "trained_on_healthy_runs": int(len(healthy_cal)), "threshold_decision_function": round(threshold, 4), "target_false_positive_rate": args.fpr,
                         "false_positive_rate_on_healthy_test": round(fpr, 4),
                         "synthetic_fault_detection_rate": fault_report,
                         "caveat": "faults are injected into the simulator, so this measures sensitivity to those fault types only; no real contaminated batch was available"}
    print("  anomaly: false-positive rate", round(fpr, 3), {k.split(' ')[0]: v["detected"] for k, v in fault_report.items()}, flush=True)

    # ---------------------------------------------------------------- the app's own batches
    real = real_batches()
    ext = []
    for d, code, status in real:
        x = [F.vector(d["features"])]
        pt, py = float(models["titre"].predict(x)[0]), float(models["yp_s"].predict(x)[0])
        pos = F.temp_position(d["features"]["temperature"], d["features"]["t_min"], d["features"]["t_opt"], d["features"]["t_max"])
        av = F.anomaly_vector(d["observed"]["titre"], d["observed"]["yp_s"], pt, py, pos)
        ext.append({"batch": code, "status": status, "titre_obs": round(d["observed"]["titre"], 3), "titre_pred": round(pt, 3),
                    "yp_s_obs": round(d["observed"]["yp_s"], 4), "yp_s_pred": round(py, 4), "flagged_unusual": bool(iso.decision_function([av])[0] < threshold)})
    ext_report = {"n_batches": len(ext), "batches": ext,
                  "note": "model trained on simulated data only for this check. The app's seeded batches are SYNTHETIC demo curves (backend/batches/seed_series.py), not plant measurements."}
    if len(ext) >= 3:
        for k, name, o, p_ in ((0, "titre", "titre_obs", "titre_pred"), (1, "yp_s", "yp_s_obs", "yp_s_pred")):
            ext_report[name] = metrics([e[o] for e in ext], [e[p_] for e in ext])
    report["real_batches_external_check"] = ext_report
    print("  real batches:", len(ext), {k: ext_report.get(k) for k in ("titre", "yp_s")}, flush=True)

    # ---------------------------------------------------------------- final fit: all simulated + the app's batches
    X_all, Y_all = X, Y
    if real:
        Xr = np.array([F.vector(d["features"]) for d, _, _ in real])
        Yr = np.array([[d["observed"]["titre"], d["observed"]["yp_s"]] for d, _, _ in real])
        X_all, Y_all = np.vstack([X, Xr]), np.vstack([Y, Yr])
    final = {name: rf().fit(X_all, Y_all[:, k]) for k, name in enumerate(F.TARGETS)}
    report["final_fit"] = {"rows_total": int(len(X_all)), "rows_real": len(real), "importance": {
        name: {f: round(float(v), 3) for f, v in sorted(zip(F.FEATURES, m.feature_importances_), key=lambda t: -t[1])[:6]} for name, m in final.items()}}
    # the anomaly detector stays the one fitted on healthy calibration runs (its inputs come from the split-trained forests)
    bundle = {"features": F.FEATURES, "anomaly_features": F.ANOMALY_FEATURES, "titre": models["titre"], "yp_s": models["yp_s"], "anomaly": iso,
              "anomaly_threshold": threshold,
              "meta": {"version": VERSION, "trained_at": report["trained_at"], "n_simulated": n, "n_real": len(real), "sklearn_version": sklearn.__version__}}
    # NOTE: serving uses the split-trained forests so the anomaly threshold stays valid for them; `final` is reported for transparency.
    report["serving_note"] = ("The served regressors are the ones trained on 70 % of the simulated data (the same forests the hold-out numbers, the anomaly detector and its "
                              "threshold were computed with). The real batches enter the final-fit importance check above and the external check; they are not mixed into the served forests, "
                              "because with 16 completed batches against thousands of simulated ones they would not change the model and would invalidate the anomaly calibration.")
    if not args.no_save:
        OUT_MODEL.mkdir(parents=True, exist_ok=True)
        OUT_REPORT.mkdir(parents=True, exist_ok=True)
        joblib.dump(bundle, OUT_MODEL / "ferovia_ml.joblib", compress=3)
        (OUT_MODEL / "metrics.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
        (OUT_REPORT / "metrics.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
        print(f"saved {OUT_MODEL / 'ferovia_ml.joblib'} ({(OUT_MODEL / 'ferovia_ml.joblib').stat().st_size / 1e6:.1f} MB)")
    print(f"done in {time.time() - t0:.0f}s")


if __name__ == "__main__":
    main()
