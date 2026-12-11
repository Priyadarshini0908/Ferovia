"""Kinetic Simulator (batch mode only): base and extended Monod-type kinetics integrated with RK4.

State: X biomass (g/L), S limiting substrate (g/L), P product (g/L). Constant working volume. NO pH or dissolved-oxygen
dependence, NO substrate inhibition, NO feeding. Documented in docs/SCIENCE.md (Part B).

Base model:      mu = mu_max S/(Ks+S);  dX/dt = mu X;  dS/dt = -mu X/Yxs;  dP/dt = Ypx mu X
Extended model:  alpha(t) = 1 - exp(-t/lambda);  mu = mu_max(T) S/(Ks+S) alpha(t)   (mu_max(T): Rosso CTMI, T from readings)
                 dX/dt = (mu - kd) X;  dS/dt = -mu X/Yxs - m X;  dP/dt = a mu X + b X          (Luedeking-Piret)
Parameter names in code: mu_opt = mu_max (at Topt), alpha = a (= Ypx in the base model), beta = b, ms = m, lag_h = lambda.
"""

from __future__ import annotations

import math
from bisect import bisect_right

MAX_STEPS = 2000
MAX_SUBSTEPS = 300_000  # total internal RK4 steps per request (protects CPU)
MODELS = ("base", "extended")

DEFAULTS = dict(
    model="base",
    mu_opt=0.45, ks=2.5, t_min=5.0, t_opt=30.0, t_max=45.0,
    lag_h=0.0, kd=0.0, ms=0.0, y_xs=0.5, alpha=0.35, beta=0.0,
    x0=1.0, s0=25.0, p0=0.0, temperature=None,
    duration_hours=24.0, dt=0.5,
)

PARAMETER_DOC = {
    "model": ("-", "base (Monod) or extended (lag, cardinal temperature, death, maintenance, Luedeking-Piret)"),
    "mu_opt": ("1/h", "mu_max: maximum specific growth rate (at Topt in the extended model)"),
    "ks": ("g/L", "substrate half-saturation constant"),
    "t_min": ("deg C", "Rosso minimum temperature for growth (extended only)"),
    "t_opt": ("deg C", "Rosso optimum temperature (extended only)"),
    "t_max": ("deg C", "Rosso maximum temperature for growth (extended only)"),
    "lag_h": ("h", "lambda: lag time constant, alpha(t) = 1 - exp(-t/lambda); 0 = no lag (extended only)"),
    "kd": ("1/h", "specific death rate (extended only)"),
    "ms": ("g S/g X/h", "m: maintenance coefficient (extended only)"),
    "y_xs": ("g/g", "Yxs: biomass yield on substrate"),
    "alpha": ("g P/g X", "base model: Ypx (product per biomass formed); extended model: a (growth-associated Luedeking-Piret term)"),
    "beta": ("g P/g X/h", "b: non-growth-associated product formation (extended only)"),
    "x0": ("g/L", "initial biomass"), "s0": ("g/L", "initial substrate"), "p0": ("g/L", "initial product"),
    "temperature": ("deg C", "constant temperature (null = t_opt); replaced by the batch's measured temperature readings when a batch is selected (extended only)"),
    "duration_hours": ("h", "simulated time"), "dt": ("h", "output step (RK4 sub-steps internally)"),
}


# ------------------------------------------------------------------ environmental factors
def f_temperature(t: float, t_min: float, t_opt: float, t_max: float) -> float:
    """Rosso cardinal temperature model (CTMI): 0 outside (Tmin, Tmax), 1 at Topt."""
    if t <= t_min or t >= t_max:
        return 0.0
    num = (t - t_max) * (t - t_min) ** 2
    den = (t_opt - t_min) * ((t_opt - t_min) * (t - t_opt) - (t_opt - t_max) * (t_opt + t_min - 2.0 * t))
    return max(0.0, min(1.0, num / den))


# ------------------------------------------------------------------ input profiles
def make_profile(points: list[tuple[float, float]] | None, constant: float):
    """Piecewise-linear function of time (clamped at the ends); a constant when no points are given."""
    if not points:
        return lambda t: constant
    pts = sorted((float(a), float(b)) for a, b in points)
    ts = [a for a, _ in pts]

    def fn(t: float) -> float:
        if t <= ts[0]:
            return pts[0][1]
        if t >= ts[-1]:
            return pts[-1][1]
        i = bisect_right(ts, t)
        (t0, v0), (t1, v1) = pts[i - 1], pts[i]
        return v0 if t1 == t0 else v0 + (v1 - v0) * (t - t0) / (t1 - t0)

    return fn


# ------------------------------------------------------------------ model
def _validate(p: dict) -> None:
    if p["model"] not in MODELS:
        raise ValueError(f"model must be one of {', '.join(MODELS)}.")
    if not (p["t_min"] < p["t_opt"] < p["t_max"]):
        raise ValueError("Temperature cardinals must satisfy t_min < t_opt < t_max.")
    if p["mu_opt"] <= 0 or p["ks"] <= 0 or p["y_xs"] <= 0:
        raise ValueError("mu_opt, ks and y_xs must be positive.")
    if min(p["lag_h"], p["kd"], p["ms"], p["alpha"], p["beta"]) < 0:
        raise ValueError("lag_h, kd, ms, alpha and beta must be >= 0.")
    if p["x0"] <= 0 or p["s0"] < 0 or p["p0"] < 0:
        raise ValueError("Initial conditions must satisfy X0 > 0, S0 >= 0, P0 >= 0.")
    if p["duration_hours"] <= 0 or p["dt"] <= 0 or p["dt"] > p["duration_hours"]:
        raise ValueError("duration_hours and dt must be positive with dt <= duration_hours.")
    if int(round(p["duration_hours"] / p["dt"])) > MAX_STEPS:
        raise ValueError("Too many integration steps; increase dt or reduce duration_hours.")


def lag_alpha(t: float, lag_h: float) -> float:
    """alpha(t) = 1 - exp(-t/lambda); lambda = 0 -> no lag (alpha = 1)."""
    return 1.0 if lag_h <= 0 else 1.0 - math.exp(-t / lag_h)


def make_rates(p: dict, temp_fn):
    """Right-hand side rates(t, [X, S, P]) -> ([dX, dS, dP], diagnostics) for the model in `p` (also used by the tests and, later, the fitter)."""
    extended = p["model"] == "extended"

    def rates(t: float, y: list[float]) -> tuple[list[float], dict]:
        x, s, pr = max(y[0], 0.0), max(y[1], 0.0), max(y[2], 0.0)
        temp = temp_fn(t)
        if extended:
            mu = p["mu_opt"] * f_temperature(temp, p["t_min"], p["t_opt"], p["t_max"]) * (s / (p["ks"] + s) if s > 0 else 0.0) * lag_alpha(t, p["lag_h"])
            dx = (mu - p["kd"]) * x
            ds = -(mu / p["y_xs"] + (p["ms"] if s > 0 else 0.0)) * x       # S clamped at 0: growth AND maintenance stop, death continues
            dp = (p["alpha"] * mu + p["beta"]) * x
        else:  # base model: mu = mu_max S/(Ks+S); dP/dt = Ypx mu X (alpha is Ypx here)
            mu = p["mu_opt"] * (s / (p["ks"] + s) if s > 0 else 0.0)
            dx, ds, dp = mu * x, -mu * x / p["y_xs"], p["alpha"] * mu * x
        return [dx, ds, dp], {"mu": mu, "temperature": temp}

    return rates


def simulate(params: dict | None = None, profiles: dict | None = None) -> dict:
    """Run the batch-mode kinetic model (base or extended). `profiles` may hold {"temperature": [(t_hours, deg C), ...]}."""
    p = {**DEFAULTS, **(params or {})}
    if p["temperature"] is None:
        p["temperature"] = p["t_opt"]
    _validate(p)
    extended = p["model"] == "extended"
    temp_fn = make_profile((profiles or {}).get("temperature"), p["temperature"]) if extended else (lambda t: p["t_opt"])

    rates = make_rates(p, temp_fn)

    def clamp(y):
        return [max(v, 0.0) for v in y]

    steps = int(round(p["duration_hours"] / p["dt"]))
    dt = p["dt"]
    y = [float(p["x0"]), float(p["s0"]), float(p["p0"])]
    t = 0.0
    out = {k: [] for k in ("time_hours", "biomass_X", "substrate_S", "product_P", "mu", "temperature")}

    def record(t, y):
        _, diag = rates(t, y)
        out["time_hours"].append(round(t, 4))
        out["biomass_X"].append(round(y[0], 5)); out["substrate_S"].append(round(y[1], 5)); out["product_P"].append(round(y[2], 5))
        out["mu"].append(round(diag["mu"], 5)); out["temperature"].append(round(diag["temperature"], 3))

    record(t, y)
    substeps_total = 0

    def stiffness(t_, y_):
        """Local rate scale lambda (1/h) sizing internal RK4 steps (explicit RK4 is stable for h*lambda < ~2.8)."""
        x, s_ = max(y_[0], 0.0), max(y_[1], 0.0)
        _, d_ = rates(t_, y_)
        mu_pot = p["mu_opt"]
        lam = (mu_pot / p["y_xs"]) * x * p["ks"] / (p["ks"] + s_) ** 2 + d_["mu"] + (p["kd"] if extended else 0.0) + 1e-6
        return lam

    for i in range(steps):
        t_target = (i + 1) * dt
        while t_target - t > 1e-12:
            h = min(t_target - t, 0.3 / stiffness(t, y), dt)
            h = max(h, min(1e-5, t_target - t))
            k1, _ = rates(t, y)
            k2, _ = rates(t + h / 2, clamp([a + h / 2 * b for a, b in zip(y, k1)]))
            k3, _ = rates(t + h / 2, clamp([a + h / 2 * b for a, b in zip(y, k2)]))
            k4, _ = rates(t + h, clamp([a + h * b for a, b in zip(y, k3)]))
            y = clamp([a + h / 6 * (b1 + 2 * b2 + 2 * b3 + b4) for a, b1, b2, b3, b4 in zip(y, k1, k2, k3, k4)])
            t += h
            substeps_total += 1
            if substeps_total > MAX_SUBSTEPS:
                raise ValueError("Simulation is too stiff for the requested settings; shorten the duration or change the parameters.")
        t = t_target
        if any(math.isnan(v) or math.isinf(v) for v in y):
            raise ValueError("Simulation became numerically unstable.")
        record(t, y)

    dur = out["time_hours"][-1]
    d_s = p["s0"] - out["substrate_S"][-1]
    d_p = out["product_P"][-1] - p["p0"]
    summary = {
        "final_X": out["biomass_X"][-1], "final_S": out["substrate_S"][-1], "final_P": out["product_P"][-1],
        "peak_growth_rate": round(max(out["mu"]), 5), "points": len(out["time_hours"]),
        "titre": out["product_P"][-1],
        "productivity": round(d_p / dur, 5) if dur > 0 else None,
        "yp_s": round(d_p / d_s, 4) if d_s >= 0.5 else None,
        "time_to_95pct_substrate_h": time_to_fraction_consumed(out["time_hours"], out["substrate_S"], p["s0"], 0.95),
        "internal_steps": substeps_total,
    }
    return {"parameters": p, **out, "summary": summary}


# ------------------------------------------------------------------ measured vs simulated
def time_to_fraction_consumed(times: list[float], substrate: list[float], s0: float, fraction: float = 0.95) -> float | None:
    """First time (h, linear interpolation) at which `fraction` of the initial substrate is consumed; None if never reached."""
    if s0 <= 0:
        return None
    target = s0 * (1.0 - fraction)
    for i in range(1, len(times)):
        if substrate[i] <= target:
            s_prev, s_now = substrate[i - 1], substrate[i]
            if s_prev <= target or s_prev == s_now:
                return round(times[i], 3)
            return round(times[i - 1] + (times[i] - times[i - 1]) * (s_prev - target) / (s_prev - s_now), 3)
    return None


def organism_params(org, model: str) -> dict:
    """Model parameters from an Organism preset (typical defaults, not fitted). alpha = Ypx (base) or a (extended)."""
    return dict(
        mu_opt=org.mu_max, ks=org.ks, y_xs=org.yxs, alpha=org.a if model == "extended" else org.ypx, beta=org.b, kd=org.kd, ms=org.m,
        lag_h=org.lag_lambda, t_min=org.t_min, t_opt=org.t_opt, t_max=org.t_max,
    )


def interp(ts: list[float], vs: list[float], t: float) -> float:
    return make_profile(list(zip(ts, vs)), vs[0])(t)


def compare_with_measured(sim: dict, measured: dict) -> dict:
    """RMSE (same units as the variable, g/L) between the simulation and measured points, for X, S and P."""
    out = {}
    for key, sim_key in (("biomass_X", "biomass_X"), ("substrate_S", "substrate_S"), ("product_P", "product_P")):
        pairs = [(t, m) for t, m in zip(measured["time_hours"], measured[key]) if m is not None]
        pairs = [(t, m) for t, m in pairs if 0 <= t <= sim["time_hours"][-1] + 1e-9]
        if not pairs:
            out[f"rmse_{key.split('_')[1]}"] = None
            continue
        err = [(interp(sim["time_hours"], sim[sim_key], t) - m) ** 2 for t, m in pairs]
        out[f"rmse_{key.split('_')[1]}"] = round(math.sqrt(sum(err) / len(err)), 4)
    out["n_points"] = len(measured["time_hours"])
    return out


# ------------------------------------------------------------------ presets (literature-style, NOT fitted)
PRESETS = {
    "yeast_ethanol_batch": {
        "label": "Yeast / ethanol (batch)",
        "organism": "Saccharomyces cerevisiae",
        "description": "Glucose to ethanol batch. Growth-associated ethanol (a ~ Yp/x) plus a small non-growth term. No ethanol inhibition is modelled.",
        "params": dict(
            model="extended", mu_opt=0.40, ks=1.0, t_min=5.0, t_opt=33.0, t_max=45.0, lag_h=1.5, kd=0.005, ms=0.02, y_xs=0.10, alpha=4.2, beta=0.03,
            x0=0.5, s0=100.0, p0=0.0, temperature=30.0, duration_hours=30.0, dt=0.5,
        ),
    },
    "ecoli_protein_batch": {
        "label": "E. coli / recombinant protein (batch)",
        "organism": "Escherichia coli",
        "description": "Defined-medium glucose batch; mostly growth-associated protein. No acetate overflow and no feeding are modelled.",
        "params": dict(
            model="extended", mu_opt=0.65, ks=0.05, t_min=8.0, t_opt=40.0, t_max=48.0, lag_h=0.5, kd=0.005, ms=0.04, y_xs=0.45, alpha=0.06, beta=0.002,
            x0=0.2, s0=10.0, p0=0.0, temperature=37.0, duration_hours=12.0, dt=0.25,
        ),
    },
    "penicillium_penicillin_batch": {
        "label": "Penicillium / penicillin (batch, secondary metabolite)",
        "organism": "Penicillium chrysogenum",
        "description": "Slow filamentous growth; penicillin is non-growth-associated (b-dominant). Batch only: no feeding, no pH shift, no catabolite repression.",
        "params": dict(
            model="extended", mu_opt=0.16, ks=0.3, t_min=10.0, t_opt=27.0, t_max=37.0, lag_h=6.0, kd=0.003, ms=0.02, y_xs=0.50, alpha=0.0, beta=0.006,
            x0=0.5, s0=40.0, p0=0.0, temperature=25.0, duration_hours=160.0, dt=1.0,
        ),
    },
}


def get_preset(name: str) -> dict:
    if name not in PRESETS:
        raise ValueError(f"Unknown preset '{name}'. Use one of: {', '.join(PRESETS)}.")
    return PRESETS[name]
