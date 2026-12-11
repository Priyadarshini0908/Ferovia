"""Kinetic Simulator (batch mode): closed-form checks of every model term, mass balance, base == v1 Monod, presets, API."""

import math
from datetime import datetime, timedelta, timezone as dt_tz

import pytest
from rest_framework.test import APIClient

from batches.models import Batch, BatchReading
from core.models import User, UserRole
from intelligence import twin_v2 as m
from intelligence.digital_twin import simulate_monod_rk4

EXT = {"model": "extended"}
NO_GROWTH = {"model": "extended", "temperature": 45.0, "t_max": 45.0}   # T at t_max -> mu = 0: isolates death / maintenance / product terms


# ---------------- model terms (hand-computed) ----------------
def test_rosso_temperature_values():
    assert m.f_temperature(30, 0, 30, 40) == pytest.approx(1.0)
    assert m.f_temperature(0, 0, 30, 40) == 0.0 and m.f_temperature(-5, 0, 30, 40) == 0.0 and m.f_temperature(40, 0, 30, 40) == 0.0
    assert m.f_temperature(20, 0, 30, 40) == pytest.approx(2 / 3, rel=1e-9)     # (20-40)(20)^2 / (30*(30*-10 - (-10)(-10)))
    left = [m.f_temperature(t, 0, 30, 40) for t in range(1, 31)]
    right = [m.f_temperature(t, 0, 30, 40) for t in range(30, 40)]
    assert left == sorted(left) and right == sorted(right, reverse=True)


def test_lag_alpha_values():
    assert m.lag_alpha(5.0, 0.0) == 1.0
    assert m.lag_alpha(0.0, 2.0) == 0.0
    assert m.lag_alpha(2.0, 2.0) == pytest.approx(1 - math.exp(-1))
    assert m.lag_alpha(50.0, 2.0) == pytest.approx(1.0, abs=1e-9)


def test_lag_closed_form_unlimited_growth():
    """S >> Ks: ln(X/X0) = mu * integral(alpha) = mu * (t - lambda (1 - exp(-t/lambda)))."""
    mu, lam = 0.45, 3.0
    r = m.simulate({**EXT, "mu_opt": mu, "ks": 1e-4, "s0": 900.0, "x0": 0.01, "y_xs": 0.5, "alpha": 0.0, "lag_h": lam, "duration_hours": 20.0, "dt": 0.1})
    for i in (20, 80, 150, 200):
        t = r["time_hours"][i]
        assert math.log(r["biomass_X"][i] / 0.01) == pytest.approx(mu * (t - lam * (1 - math.exp(-t / lam))), abs=2e-3)


def test_base_model_equals_v1_monod():
    """Base model == v1 Monod. Reference: v1 at a 10x finer step (v1's own dt=0.5 is inaccurate as S -> 0)."""
    ref = simulate_monod_rk4(mu_max=0.45, ks=2.5, y_xs=0.5, y_px=0.35, x0=1.0, s0=25.0, p0=0.0, duration_hours=24.0, dt=0.05)
    v2 = m.simulate(dict(model="base", mu_opt=0.45, ks=2.5, y_xs=0.5, alpha=0.35, x0=1.0, s0=25.0, p0=0.0, duration_hours=24.0, dt=0.5))
    for key in ("biomass_X", "substrate_S", "product_P"):
        for i, b in enumerate(v2[key]):
            a = ref[key][i * 10]
            assert abs(a - b) <= max(5e-3, 1e-3 * abs(a)), (key, v2["time_hours"][i], a, b)


def test_extended_neutral_parameters_equal_base_at_topt():
    """Extended with lambda = kd = m = b = 0 at T = Topt is the base model (a = Ypx)."""
    base = m.simulate(dict(model="base", mu_opt=0.45, ks=2.5, y_xs=0.5, alpha=0.35, x0=1.0, s0=25.0, duration_hours=24.0, dt=0.5))
    ext = m.simulate(dict(model="extended", mu_opt=0.45, ks=2.5, y_xs=0.5, alpha=0.35, x0=1.0, s0=25.0, temperature=30.0, t_opt=30.0, duration_hours=24.0, dt=0.5))
    for key in ("biomass_X", "substrate_S", "product_P"):
        assert max(abs(a - b) for a, b in zip(base[key], ext[key])) < 1e-6


def test_base_model_ignores_extended_terms():
    plain = m.simulate(dict(model="base", mu_opt=0.4, ks=1.0, x0=0.5, s0=30.0, alpha=1.0, duration_hours=10.0))
    noisy = m.simulate(dict(model="base", mu_opt=0.4, ks=1.0, x0=0.5, s0=30.0, alpha=1.0, duration_hours=10.0, kd=0.5, ms=0.5, beta=0.5, lag_h=5.0, temperature=44.0))
    assert plain["biomass_X"] == noisy["biomass_X"] and plain["product_P"] == noisy["product_P"]


# ---------------- spec tests ----------------
@pytest.mark.parametrize("model", ["base", "extended"])
def test_mass_balance_with_m_and_kd_zero(model):
    """X - X0 = Yxs (S0 - S) when maintenance and death are zero."""
    r = m.simulate(dict(model=model, mu_opt=0.5, ks=0.5, y_xs=0.45, x0=0.5, s0=20.0, kd=0.0, ms=0.0, temperature=30.0, t_opt=30.0, duration_hours=20.0, dt=0.25))
    for x, s in zip(r["biomass_X"], r["substrate_S"]):
        assert x - 0.5 == pytest.approx(0.45 * (20.0 - s), rel=2e-3, abs=2e-3)


def test_exponential_growth_when_substrate_much_greater_than_ks():
    mu = 0.4
    r = m.simulate(dict(model="base", mu_opt=mu, ks=1e-3, x0=1e-3, s0=1000.0, y_xs=0.5, alpha=0.0, duration_hours=10.0, dt=0.1))
    assert r["biomass_X"][-1] == pytest.approx(1e-3 * math.exp(mu * 10.0), rel=2e-3)


def test_death_is_exponential_decay_when_growth_stops():
    r = m.simulate({**NO_GROWTH, "kd": 0.05, "x0": 4.0, "s0": 10.0, "duration_hours": 20.0, "dt": 0.5})
    assert r["biomass_X"][-1] == pytest.approx(4.0 * math.exp(-0.05 * 20), rel=1e-4)


def test_maintenance_consumes_substrate_without_growth_and_stops_at_zero():
    r = m.simulate({**NO_GROWTH, "ms": 0.03, "x0": 5.0, "s0": 50.0, "duration_hours": 10.0, "dt": 0.5})
    assert 50.0 - r["substrate_S"][-1] == pytest.approx(0.03 * 5.0 * 10.0, rel=1e-3)
    r0 = m.simulate({**NO_GROWTH, "ms": 0.5, "x0": 5.0, "s0": 0.0, "duration_hours": 5.0})
    assert min(r0["substrate_S"]) == 0.0 and max(r0["substrate_S"]) == 0.0           # S clamped at 0
    # S = 0: growth stops but death continues
    r1 = m.simulate({**EXT, "x0": 4.0, "s0": 0.0, "kd": 0.05, "temperature": 30.0, "duration_hours": 10.0})
    assert r1["biomass_X"][-1] == pytest.approx(4.0 * math.exp(-0.5), rel=1e-4) and max(r1["mu"]) == 0.0


def test_luedeking_piret_terms():
    g = m.simulate({**EXT, "mu_opt": 0.4, "ks": 1.0, "x0": 0.5, "s0": 30.0, "alpha": 2.0, "beta": 0.0, "temperature": 30.0, "t_opt": 30.0, "duration_hours": 20.0, "dt": 0.25})
    assert g["product_P"][-1] == pytest.approx(2.0 * (g["biomass_X"][-1] - 0.5), rel=2e-3)     # dP = a dX (no death)
    ng = m.simulate({**NO_GROWTH, "alpha": 3.0, "beta": 0.02, "x0": 4.0, "s0": 5.0, "duration_hours": 25.0, "dt": 0.5})
    assert ng["product_P"][-1] == pytest.approx(0.02 * 4.0 * 25.0, rel=1e-4)                    # dP = b X t


def test_temperature_limits_growth_and_profile_is_used():
    base = {**EXT, "mu_opt": 0.4, "ks": 1.0, "x0": 0.5, "s0": 50.0, "duration_hours": 12.0, "dt": 0.25, "t_opt": 30.0}
    opt = m.simulate({**base, "temperature": 30.0})["biomass_X"][-1]
    cold = m.simulate({**base, "temperature": 15.0})["biomass_X"][-1]
    dead = m.simulate({**base, "temperature": 45.0})["biomass_X"][-1]
    assert dead == pytest.approx(0.5) and cold < opt
    prof = m.simulate({**base, "temperature": 30.0}, {"temperature": [(0, 30.0), (5.99, 30.0), (6.0, 46.0), (12, 46.0)]})
    half = m.simulate({**base, "temperature": 30.0, "duration_hours": 6.0})["biomass_X"][-1]
    assert prof["biomass_X"][-1] == pytest.approx(half, rel=0.02) and prof["temperature"][0] == 30.0 and prof["temperature"][-1] == 46.0


def test_removed_features_are_gone():
    """Honesty check: the simulator must not accept or report pH, DO, substrate inhibition, feeding or volume."""
    r = m.simulate(m.PRESETS["yeast_ethanol_batch"]["params"])
    for forbidden in ("ph", "dissolved_oxygen", "volume_L", "feed_rate", "lag_factor"):
        assert forbidden not in r
    for forbidden in ("ki", "k_o", "kr", "ph_opt", "feed_mode", "feed_f0", "v_max", "v0", "dissolved_oxygen"):
        assert forbidden not in m.DEFAULTS and forbidden not in m.PARAMETER_DOC


def test_validation_errors():
    for bad in (dict(t_min=30, t_opt=20), dict(model="fed-batch"), dict(dt=0.001, duration_hours=100), dict(x0=0), dict(duration_hours=10, dt=20), dict(mu_opt=0), dict(kd=-1)):
        with pytest.raises(ValueError):
            m.simulate(bad)


# ---------------- presets ----------------
@pytest.mark.parametrize("name", list(m.PRESETS))
def test_presets_are_physical_batch_runs(name):
    pr = m.PRESETS[name]
    assert pr["params"]["model"] == "extended" and not any(k.startswith("feed") for k in pr["params"])
    r = m.simulate(pr["params"])
    assert min(r["substrate_S"]) >= 0 and min(r["biomass_X"]) > 0 and min(r["product_P"]) >= 0
    assert all(math.isfinite(x) for x in r["biomass_X"] + r["product_P"])


def test_preset_yeast_yield_below_theoretical_ethanol_maximum():
    r = m.simulate(m.PRESETS["yeast_ethanol_batch"]["params"])
    assert 0.30 < r["summary"]["yp_s"] <= 0.511           # Gay-Lussac maximum 0.511 g ethanol / g glucose
    assert 5 < r["summary"]["final_X"] < 15 and r["summary"]["final_S"] < 1.0


def test_preset_penicillin_is_non_growth_associated():
    pr = m.PRESETS["penicillium_penicillin_batch"]
    assert pr["params"]["alpha"] == 0.0 and pr["params"]["beta"] > 0
    r = m.simulate(pr["params"])
    i_slow = next(i for i, mu in enumerate(r["mu"]) if i > 30 and mu < 0.02)
    assert r["product_P"][-1] > 3 * r["product_P"][i_slow] and r["mu"][-1] < 0.02       # product keeps rising after growth stops
    assert 3 < r["summary"]["titre"] < 40


# ---------------- API ----------------
PW = "TwinV2Pass!123"


def _client(email, role):
    User.objects.create_user(email=email, password=PW, full_name=email, role=role)
    c = APIClient()
    tok = c.post("/api/auth/login/", {"email": email, "password": PW}, format="json").json()["access"]
    c.credentials(HTTP_AUTHORIZATION=f"Bearer {tok}")
    return c


@pytest.fixture(autouse=True)
def _clear():
    from django.core.cache import cache
    cache.clear()


@pytest.fixture
def viewer(db):
    return _client("viewer@twin2.test", UserRole.VIEWER)


@pytest.mark.django_db
def test_presets_endpoint_states_limitations(viewer):
    d = viewer.get("/api/digital-twin/v2/presets/").json()
    assert {p["key"] for p in d["presets"]} == set(m.PRESETS)
    assert d["parameters"]["mu_opt"]["unit"] == "1/h" and "model" in d["parameters"]
    text = " ".join(d["notes"]).lower()
    assert "batch mode only" in text and "ph and dissolved oxygen are not part of the model" in text
    assert APIClient().get("/api/digital-twin/v2/presets/").status_code == 401


@pytest.mark.django_db
def test_simulate_base_equals_v1_endpoint(viewer):
    v1 = viewer.post("/api/digital-twin/simulate/", {"mu_max": 0.45, "ks": 2.5, "y_xs": 0.5, "y_px": 0.35, "x0": 1, "s0": 25, "p0": 0, "duration_hours": 24, "dt": 0.5}, format="json").json()
    v2 = viewer.post("/api/digital-twin/v2/simulate/", {"model": "base", "mu_opt": 0.45, "ks": 2.5, "y_xs": 0.5, "alpha": 0.35, "x0": 1, "s0": 25, "p0": 0, "duration_hours": 24, "dt": 0.5}, format="json").json()
    assert abs(v1["summary"]["final_P"] - v2["summary"]["final_P"]) < 0.02 * v1["summary"]["final_P"]
    assert v2["inputs_source"] == "parameters" and v2["measured"] is None and v2["fit"] is None


@pytest.mark.django_db
def test_simulate_with_preset_and_override(viewer):
    r = viewer.post("/api/digital-twin/v2/simulate/", {"preset": "ecoli_protein_batch", "duration_hours": 8}, format="json")
    assert r.status_code == 200
    d = r.json()
    assert d["preset"] == "ecoli_protein_batch" and d["parameters"]["model"] == "extended" and d["time_hours"][-1] == 8.0
    assert len(d["mu"]) == len(d["time_hours"])
    assert viewer.post("/api/digital-twin/v2/simulate/", {"preset": "nope"}, format="json").status_code == 400


@pytest.mark.django_db
def test_simulate_validation_and_removed_fields_rejected_or_ignored(viewer):
    url = "/api/digital-twin/v2/simulate/"
    assert viewer.post(url, {"mu_opt": -1}, format="json").status_code == 400
    assert viewer.post(url, {"t_min": 40, "t_opt": 30}, format="json").status_code == 400
    assert viewer.post(url, {"model": "fed-batch"}, format="json").status_code == 400
    assert viewer.post(url, {"dt": 0.01, "duration_hours": 100}, format="json").status_code == 400
    assert viewer.post(url, {"batch_id": 99999}, format="json").status_code == 404
    assert APIClient().post(url, {}, format="json").status_code == 401
    d = viewer.post(url, {"ph": 3.0, "feed_mode": "constant", "dissolved_oxygen": 5}, format="json").json()   # unknown fields have no effect
    assert "ph" not in d["parameters"] and "feed_mode" not in d["parameters"]


@pytest.mark.django_db
def test_simulate_from_batch_readings_overlays_measured_and_reports_fit(viewer):
    b = Batch.objects.create(batch_code="TW1", name="tw", organism="Saccharomyces cerevisiae", target_temperature=30, target_ph=5)
    t0 = datetime(2026, 1, 1, tzinfo=dt_tz.utc)
    rows = [(0, 30.0, 5.0, 80, 2.0, 60.0, 0.0), (6, 30.5, 5.1, 60, 6.0, 45.0, 6.0), (12, 31.0, 5.0, 40, 14.0, 20.0, 18.0), (18, 30.0, 5.0, 40, 20.0, 5.0, 28.0)]
    BatchReading.objects.bulk_create(
        BatchReading(batch=b, timestamp=t0 + timedelta(hours=h), temperature=t, ph=p, dissolved_oxygen=do, od600=od, glucose_g_l=g, product_g_l=pr, volume_l=100)
        for h, t, p, do, od, g, pr in rows
    )
    d = viewer.post("/api/digital-twin/v2/simulate/", {"batch_id": b.id, "model": "extended", "mu_opt": 0.4, "ks": 1.0, "y_xs": 0.1, "alpha": 4.0}, format="json").json()
    assert d["inputs_source"] == "readings"
    p = d["parameters"]
    assert (p["x0"], p["s0"], p["p0"]) == (0.8, 60.0, 0.0)                         # od600 2.0 * 0.4 g/L per OD
    assert d["time_hours"][-1] == 18.0
    assert d["temperature"][0] == 30.0 and max(d["temperature"]) == pytest.approx(31.0, abs=0.01)   # extended model follows the measured T
    assert "ph" not in d and "dissolved_oxygen" not in d                             # pH / DO readings are not model inputs
    assert d["measured"]["time_hours"] == [0.0, 6.0, 12.0, 18.0] and d["measured"]["product_P"][-1] == 28.0
    assert d["fit"]["n_points"] == 4 and all(d["fit"][k] is not None and d["fit"][k] >= 0 for k in ("rmse_X", "rmse_S", "rmse_P"))
    d2 = viewer.post("/api/digital-twin/v2/simulate/", {"batch_id": b.id, "model": "extended", "temperature": 35.0}, format="json").json()
    assert set(d2["temperature"]) == {35.0}
    d3 = viewer.post("/api/digital-twin/v2/simulate/", {"batch_id": b.id, "use_readings": False}, format="json").json()
    assert d3["inputs_source"] == "batch_fields" and d3["measured"] is None


@pytest.mark.django_db
def test_batch_without_readings_uses_batch_fields(viewer):
    b = Batch.objects.create(batch_code="TW2", name="tw", organism="E. coli", biomass_concentration=3.0, substrate_concentration=12.0, product_yield=1.0, volume_liters=50)
    d = viewer.post("/api/digital-twin/v2/simulate/", {"batch_id": b.id}, format="json").json()
    assert d["inputs_source"] == "batch_fields" and (d["parameters"]["x0"], d["parameters"]["s0"]) == (3.0, 12.0)


@pytest.mark.django_db
def test_clear_resets_temperature_to_topt(viewer):
    d = viewer.post("/api/digital-twin/v2/simulate/", {"preset": "yeast_ethanol_batch", "duration_hours": 5, "clear": ["temperature"]}, format="json").json()
    assert d["parameters"]["temperature"] == d["parameters"]["t_opt"]
    assert viewer.post("/api/digital-twin/v2/simulate/", {"clear": ["mu_opt"]}, format="json").status_code == 400
