"""Digital Twin v2: environment-aware growth/product kinetics integrated with RK4 (documented in docs/SCIENCE.md, Part B).

State: X biomass (g/L), S substrate (g/L), P product (g/L), V volume (L), q = ln Q (Baranyi lag state).

    f_T(T)   Rosso cardinal temperature model
    f_pH(pH) Rosso cardinal pH model
    mu       = mu_opt * f_T * f_pH * S/(Ks + S + S^2/Ki) * DO/(K_O + DO) * a(t)      [1/h]
    a(t)     = Q/(1+Q), dQ/dt = nu*Q, Q0 = 1/(exp(nu*lag) - 1), nu = mu_opt          (Baranyi-Roberts lag)
    D        = F/V (dilution rate)
    dX/dt    = (mu - kd) X - D X
    dS/dt    = -(mu/Yxs + ms * S/(S + Km)) X + D (Sf - S)
    dP/dt    = (alpha mu + beta) X * Kr/(Kr + S) - D P                              (Luedeking-Piret + catabolite repression)
    dV/dt    = F(t)

With the neutral defaults (T,pH at optimum, Ki=Kr=None, K_O=0, lag=0, kd=ms=beta=0, batch) it reduces exactly to the
v1 Monod model (mu_opt=mu_max, alpha=Ypx), which the unit tests verify.
These are SYNTHETIC/textbook-style kinetics; parameters of the presets are literature-style orders of magnitude, not fitted.
"""

from __future__ import annotations

import math
from bisect import bisect_right

MAX_STEPS = 2000
MAX_SUBSTEPS = 300_000  # total internal RK4 steps per request (protects CPU)
KM_MAINTENANCE = 0.01  # g/L: maintenance only draws substrate while some is present (keeps S >= 0, smooth at S -> 0)

FEED_MODES = ("none", "constant", "exponential")
ENV_VARS = ("temperature", "ph", "dissolved_oxygen")

# Defaults = neutral model (equivalent to v1 Monod)
DEFAULTS = dict(
    mu_opt=0.45, ks=2.5, ki=None, k_o=0.0,
    t_min=5.0, t_opt=30.0, t_max=45.0, ph_min=3.0, ph_opt=5.5, ph_max=8.0,
    lag_h=0.0, kd=0.0, ms=0.0, y_xs=0.5, alpha=0.35, beta=0.0, kr=None,
    x0=1.0, s0=25.0, p0=0.0, v0=10.0,
    feed_mode="none", feed_f0=0.0, feed_sf=0.0, feed_mu=0.0, feed_start_h=0.0, v_max=None,
    temperature=None, ph=None, dissolved_oxygen=100.0,
    duration_hours=24.0, dt=0.5,
)

PARAMETER_DOC = {
    "mu_opt": ("1/h", "maximum specific growth rate at optimal T, pH, non-limiting substrate and oxygen"),
    "ks": ("g/L", "substrate half-saturation constant (Monod/Haldane)"),
    "ki": ("g/L", "substrate inhibition constant (Haldane); null = no inhibition"),
    "k_o": ("% air sat.", "oxygen half-saturation constant (dual Monod); 0 = oxygen never limits"),
    "t_min": ("deg C", "Rosso minimum temperature for growth"),
    "t_opt": ("deg C", "Rosso optimum temperature"),
    "t_max": ("deg C", "Rosso maximum temperature for growth"),
    "ph_min": ("pH", "Rosso minimum pH for growth"),
    "ph_opt": ("pH", "Rosso optimum pH"),
    "ph_max": ("pH", "Rosso maximum pH for growth"),
    "lag_h": ("h", "Baranyi lag time lambda (physiological state h0 = mu_opt * lag); 0 = no lag"),
    "kd": ("1/h", "specific death/decay rate"),
    "ms": ("g S/g X/h", "maintenance coefficient (substrate used for maintenance)"),
    "y_xs": ("g/g", "biomass yield on substrate for growth (true yield)"),
    "alpha": ("g P/g X", "growth-associated product coefficient (Luedeking-Piret)"),
    "beta": ("g P/g X/h", "non-growth-associated product coefficient (Luedeking-Piret)"),
    "kr": ("g/L", "catabolite-repression constant: product formation scaled by Kr/(Kr+S); null = no repression"),
    "x0": ("g/L", "initial biomass"), "s0": ("g/L", "initial substrate"), "p0": ("g/L", "initial product"),
    "v0": ("L", "initial working volume"),
    "feed_mode": ("-", "none (batch) | constant | exponential"),
    "feed_f0": ("L/h", "feed rate (constant) or initial feed rate F0 (exponential: F = F0 exp(feed_mu (t - t_start)))"),
    "feed_sf": ("g/L", "substrate concentration of the feed"),
    "feed_mu": ("1/h", "exponential feed rate constant (set specific growth rate)"),
    "feed_start_h": ("h", "time at which feeding starts"),
    "v_max": ("L", "feeding stops once the working volume reaches v_max; null = no limit"),
    "temperature": ("deg C", "constant temperature (null = t_opt); overridden by a profile / measured readings"),
    "ph": ("pH", "constant pH (null = ph_opt); overridden by a profile / measured readings"),
    "dissolved_oxygen": ("% air sat.", "constant dissolved oxygen; overridden by a profile / measured readings"),
    "duration_hours": ("h", "simulated time"), "dt": ("h", "RK4 step"),
}


# ------------------------------------------------------------------ environmental factors
def f_temperature(t: float, t_min: float, t_opt: float, t_max: float) -> float:
    """Rosso cardinal temperature model (CTMI): 0 outside (Tmin, Tmax), 1 at Topt."""
    if t <= t_min or t >= t_max:
        return 0.0
    num = (t - t_max) * (t - t_min) ** 2
    den = (t_opt - t_min) * ((t_opt - t_min) * (t - t_opt) - (t_opt - t_max) * (t_opt + t_min - 2.0 * t))
    return max(0.0, min(1.0, num / den))


def f_ph(ph: float, ph_min: float, ph_opt: float, ph_max: float) -> float:
    """Rosso cardinal pH model (CPM): 0 outside (pHmin, pHmax), 1 at pHopt."""
    if ph <= ph_min or ph >= ph_max:
        return 0.0
    a = (ph - ph_min) * (ph - ph_max)
    return max(0.0, min(1.0, a / (a - (ph - ph_opt) ** 2)))


def f_substrate(s: float, ks: float, ki: float | None) -> float:
    """Monod, or Haldane when ki is given: S/(Ks + S + S^2/Ki)."""
    if s <= 0.0:
        return 0.0
    return s / (ks + s + (s * s / ki if ki else 0.0))


def f_oxygen(do: float, k_o: float) -> float:
    """Oxygen saturation term DO/(K_O + DO); K_O = 0 disables it."""
    if k_o <= 0.0:
        return 1.0
    return max(do, 0.0) / (k_o + max(do, 0.0))


def baranyi_q0(mu_opt: float, lag_h: float) -> float:
    """ln Q0 for the Baranyi-Roberts lag: Q0 = 1/(exp(h0) - 1), h0 = nu * lambda with nu = mu_opt."""
    h0 = mu_opt * lag_h
    return -math.log(math.expm1(h0))


def lag_factor(q: float) -> float:
    return 1.0 / (1.0 + math.exp(-max(-60.0, min(60.0, q))))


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
    if not (p["t_min"] < p["t_opt"] < p["t_max"]):
        raise ValueError("Temperature cardinals must satisfy t_min < t_opt < t_max.")
    if not (p["ph_min"] < p["ph_opt"] < p["ph_max"]):
        raise ValueError("pH cardinals must satisfy ph_min < ph_opt < ph_max.")
    if p["mu_opt"] <= 0 or p["ks"] <= 0 or p["y_xs"] <= 0:
        raise ValueError("mu_opt, ks and y_xs must be positive.")
    if p["ki"] is not None and p["ki"] <= 0:
        raise ValueError("ki must be positive (or null).")
    if p["kr"] is not None and p["kr"] <= 0:
        raise ValueError("kr must be positive (or null).")
    if min(p["lag_h"], p["kd"], p["ms"], p["alpha"], p["beta"], p["k_o"]) < 0:
        raise ValueError("lag_h, kd, ms, alpha, beta and k_o must be >= 0.")
    if p["x0"] <= 0 or p["s0"] < 0 or p["p0"] < 0 or p["v0"] <= 0:
        raise ValueError("Initial conditions must satisfy X0 > 0, S0 >= 0, P0 >= 0, V0 > 0.")
    if p["feed_mode"] not in FEED_MODES:
        raise ValueError(f"feed_mode must be one of {', '.join(FEED_MODES)}.")
    if p["feed_mode"] != "none" and (p["feed_f0"] <= 0 or p["feed_sf"] <= 0):
        raise ValueError("Fed-batch needs feed_f0 > 0 and feed_sf > 0.")
    if p["duration_hours"] <= 0 or p["dt"] <= 0 or p["dt"] > p["duration_hours"]:
        raise ValueError("duration_hours and dt must be positive with dt <= duration_hours.")
    if int(round(p["duration_hours"] / p["dt"])) > MAX_STEPS:
        raise ValueError("Too many integration steps; increase dt or reduce duration_hours.")


def simulate(params: dict | None = None, profiles: dict | None = None) -> dict:
    """Run the v2 model. `profiles` maps temperature/ph/dissolved_oxygen to [(t_hours, value), ...]."""
    p = {**DEFAULTS, **(params or {})}
    if p["temperature"] is None:
        p["temperature"] = p["t_opt"]
    if p["ph"] is None:
        p["ph"] = p["ph_opt"]
    _validate(p)
    profiles = profiles or {}
    temp_fn = make_profile(profiles.get("temperature"), p["temperature"])
    ph_fn = make_profile(profiles.get("ph"), p["ph"])
    do_fn = make_profile(profiles.get("dissolved_oxygen"), p["dissolved_oxygen"])
    use_lag = p["lag_h"] > 0
    q0 = baranyi_q0(p["mu_opt"], p["lag_h"]) if use_lag else 0.0
    nu = p["mu_opt"]

    def feed(t: float, v: float) -> float:
        if p["feed_mode"] == "none" or t < p["feed_start_h"]:
            return 0.0
        if p["v_max"] is not None and v >= p["v_max"]:
            return 0.0
        if p["feed_mode"] == "constant":
            return p["feed_f0"]
        return p["feed_f0"] * math.exp(p["feed_mu"] * (t - p["feed_start_h"]))

    def rates(t: float, y: list[float]) -> tuple[list[float], dict]:
        x, s, pr, v, q = max(y[0], 0.0), max(y[1], 0.0), max(y[2], 0.0), max(y[3], 1e-9), y[4]
        temp, ph, do = temp_fn(t), ph_fn(t), do_fn(t)
        a = lag_factor(q) if use_lag else 1.0
        mu = (p["mu_opt"] * f_temperature(temp, p["t_min"], p["t_opt"], p["t_max"]) * f_ph(ph, p["ph_min"], p["ph_opt"], p["ph_max"])
              * f_substrate(s, p["ks"], p["ki"]) * f_oxygen(do, p["k_o"]) * a)
        f = feed(t, v)
        d = f / v
        dx = (mu - p["kd"]) * x - d * x
        maint = p["ms"] * s / (s + KM_MAINTENANCE) if p["ms"] > 0 else 0.0
        ds = -(mu / p["y_xs"] + maint) * x + d * (p["feed_sf"] - s)
        rep = p["kr"] / (p["kr"] + s) if p["kr"] else 1.0
        dp = (p["alpha"] * mu + p["beta"]) * x * rep - d * pr
        return [dx, ds, dp, f, nu if use_lag else 0.0], {
            "mu": mu, "lag": a, "temperature": temp, "ph": ph, "dissolved_oxygen": do, "feed": f,
        }

    def clamp(y):
        return [max(y[0], 0.0), max(y[1], 0.0), max(y[2], 0.0), max(y[3], 1e-9), y[4]]

    steps = int(round(p["duration_hours"] / p["dt"]))
    dt = p["dt"]
    y = [float(p["x0"]), float(p["s0"]), float(p["p0"]), float(p["v0"]), q0]
    t = 0.0
    out = {k: [] for k in ("time_hours", "biomass_X", "substrate_S", "product_P", "volume_L", "mu", "lag_factor",
                           "temperature", "ph", "dissolved_oxygen", "feed_rate")}

    def record(t, y):
        _, diag = rates(t, y)
        out["time_hours"].append(round(t, 4))
        out["biomass_X"].append(round(y[0], 5)); out["substrate_S"].append(round(y[1], 5))
        out["product_P"].append(round(y[2], 5)); out["volume_L"].append(round(y[3], 4))
        out["mu"].append(round(diag["mu"], 5)); out["lag_factor"].append(round(diag["lag"], 5))
        out["temperature"].append(round(diag["temperature"], 3)); out["ph"].append(round(diag["ph"], 3))
        out["dissolved_oxygen"].append(round(diag["dissolved_oxygen"], 2)); out["feed_rate"].append(round(diag["feed"], 5))

    record(t, y)
    substeps_total = 0

    def stiffness(t_, y_):
        """Local rate scale lambda (1/h) used to size internal RK4 steps (explicit RK4 is stable for h*lambda < ~2.8)."""
        x, s_, v = max(y_[0], 0.0), max(y_[1], 0.0), max(y_[3], 1e-9)
        _, d_ = rates(t_, y_)
        mu_pot = d_["mu"] / max(f_substrate(s_, p["ks"], p["ki"]), 1e-12) if d_["mu"] > 0 else p["mu_opt"]
        lam = (min(mu_pot, p["mu_opt"] * 1.0) / p["y_xs"]) * x * p["ks"] / (p["ks"] + s_) ** 2
        if p["ms"] > 0:
            lam += p["ms"] * x * KM_MAINTENANCE / (s_ + KM_MAINTENANCE) ** 2
        return lam + d_["feed"] / v + d_["mu"] + p["kd"] + 1e-6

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

    v_end = out["volume_L"][-1]
    fed_volume = v_end - p["v0"]
    consumed = p["s0"] * p["v0"] + p["feed_sf"] * fed_volume - out["substrate_S"][-1] * v_end
    dp_mass = out["product_P"][-1] * v_end - p["p0"] * p["v0"]
    dur = out["time_hours"][-1]
    summary = {
        "final_X": out["biomass_X"][-1], "final_S": out["substrate_S"][-1], "final_P": out["product_P"][-1],
        "final_V": v_end, "peak_growth_rate": round(max(out["mu"]), 5), "points": len(out["time_hours"]),
        "titre": out["product_P"][-1],
        "productivity": round((out["product_P"][-1] - p["p0"]) / dur, 5) if dur > 0 else None,
        "yp_s_mass": round(dp_mass / consumed, 4) if consumed > 0.5 else None,
        "internal_steps": substeps_total,
        "substrate_fed_g": round(p["feed_sf"] * fed_volume, 3),
        "substrate_consumed_g": round(consumed, 3),
        "product_mass_g": round(dp_mass, 3),
    }
    return {"parameters": p, **out, "summary": summary}


# ------------------------------------------------------------------ measured vs simulated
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
        "description": "Anaerobic-like glucose to ethanol batch. Growth-associated ethanol (alpha ~ Yp/x), small non-growth term, Haldane substrate inhibition at high glucose. No ethanol inhibition is modelled.",
        "params": dict(
            mu_opt=0.40, ks=1.0, ki=150.0, k_o=0.5, t_min=5.0, t_opt=33.0, t_max=45.0, ph_min=2.0, ph_opt=5.0, ph_max=8.0,
            lag_h=1.5, kd=0.005, ms=0.02, y_xs=0.10, alpha=4.2, beta=0.03, kr=None,
            x0=0.5, s0=100.0, p0=0.0, v0=1000.0, feed_mode="none", temperature=30.0, ph=5.0, dissolved_oxygen=20.0,
            duration_hours=30.0, dt=0.5,
        ),
    },
    "ecoli_protein_fedbatch": {
        "label": "E. coli / recombinant protein (fed-batch, exponential feed)",
        "organism": "Escherichia coli",
        "description": "Defined-medium glucose batch phase, then exponential glucose feed holding mu below the acetate-overflow threshold. Mostly growth-associated protein; oxygen via DO cascade.",
        "params": dict(
            mu_opt=0.65, ks=0.05, ki=200.0, k_o=0.5, t_min=8.0, t_opt=40.0, t_max=48.0, ph_min=4.2, ph_opt=7.0, ph_max=9.2,
            lag_h=0.5, kd=0.005, ms=0.04, y_xs=0.45, alpha=0.06, beta=0.002, kr=None,
            x0=0.2, s0=10.0, p0=0.0, v0=10.0, feed_mode="exponential", feed_f0=0.025, feed_sf=500.0, feed_mu=0.12,
            feed_start_h=8.0, v_max=20.0, temperature=37.0, ph=7.0, dissolved_oxygen=30.0, duration_hours=30.0, dt=0.25,
        ),
    },
    "penicillium_penicillin_fedbatch": {
        "label": "Penicillium / penicillin (fed-batch, pH shift, non-growth-associated)",
        "organism": "Penicillium chrysogenum",
        "description": "Slow filamentous growth phase at pH 6.5, then a pH shift to 7.2 and a constant glucose feed. Penicillin is a secondary metabolite: beta-dominant (non-growth-associated) with glucose catabolite repression.",
        "params": dict(
            mu_opt=0.16, ks=0.3, ki=120.0, k_o=5.0, t_min=10.0, t_opt=27.0, t_max=37.0, ph_min=3.0, ph_opt=6.5, ph_max=8.5,
            lag_h=6.0, kd=0.003, ms=0.02, y_xs=0.50, alpha=0.0, beta=0.006, kr=1.0,
            x0=0.5, s0=20.0, p0=0.0, v0=10.0, feed_mode="constant", feed_f0=0.012, feed_sf=300.0, feed_start_h=40.0,
            v_max=14.0, temperature=25.0, ph=6.5, dissolved_oxygen=40.0, duration_hours=200.0, dt=1.0,
        ),
        "profiles": {"ph": [[0, 6.5], [60, 6.5], [64, 7.2], [200, 7.2]], "temperature": [[0, 25.0], [200, 25.0]]},
    },
}


def get_preset(name: str) -> dict:
    if name not in PRESETS:
        raise ValueError(f"Unknown preset '{name}'. Use one of: {', '.join(PRESETS)}.")
    return PRESETS[name]
