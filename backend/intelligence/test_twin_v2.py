"""Digital Twin v2: closed-form checks of every model term, mass balance, equivalence with v1 Monod, presets, API."""

import math
from datetime import datetime, timedelta, timezone as dt_tz

import pytest
from rest_framework.test import APIClient

from batches.models import Batch, BatchReading
from core.models import User, UserRole
from intelligence import twin_v2 as m
from intelligence.digital_twin import simulate_monod_rk4

# A set of parameters under which growth is switched off (temperature at/above t_max) -> isolates other terms.
NO_GROWTH = dict(temperature=45.0, t_max=45.0)


def approx(a, b, rel=1e-3, abs_=1e-9):
    return abs(a - b) <= max(abs_, rel * abs(b))


# ---------------- environmental factors (hand-computed) ----------------
def test_rosso_temperature_values():
    assert m.f_temperature(30, 0, 30, 40) == pytest.approx(1.0)
    assert m.f_temperature(0, 0, 30, 40) == 0.0 and m.f_temperature(-5, 0, 30, 40) == 0.0 and m.f_temperature(40, 0, 30, 40) == 0.0
    # T=20: (20-40)(20-0)^2 / (30*((30)(-10) - (-10)(-10))) = -8000 / -12000
    assert m.f_temperature(20, 0, 30, 40) == pytest.approx(2 / 3, rel=1e-9)
    left = [m.f_temperature(t, 0, 30, 40) for t in range(1, 31)]
    right = [m.f_temperature(t, 0, 30, 40) for t in range(30, 40)]
    assert left == sorted(left) and right == sorted(right, reverse=True)


def test_rosso_ph_values():
    assert m.f_ph(7, 4, 7, 9) == pytest.approx(1.0)
    assert m.f_ph(4, 4, 7, 9) == 0.0 and m.f_ph(9.5, 4, 7, 9) == 0.0
    assert m.f_ph(6, 4, 7, 9) == pytest.approx(6 / 7, rel=1e-9)   # (2)(-3)=-6 ; -6/(-6-1)


def test_haldane_and_monod_and_oxygen():
    assert m.f_substrate(1.0, 1.0, None) == pytest.approx(0.5)            # Monod at S=Ks
    assert m.f_substrate(10.0, 1.0, 10.0) == pytest.approx(10 / 21)        # Haldane: 10/(1+10+100/10)
    best = max(range(1, 400), key=lambda s: m.f_substrate(s / 10, 1.0, 10.0)) / 10
    assert best == pytest.approx(math.sqrt(1.0 * 10.0), abs=0.15)          # optimum at sqrt(Ks*Ki)
    assert m.f_substrate(0, 1, 10) == 0.0
    assert m.f_oxygen(5.0, 5.0) == 0.5 and m.f_oxygen(0.0, 5.0) == 0.0 and m.f_oxygen(0.0, 0.0) == 1.0


def test_baranyi_initial_lag_factor_and_extrapolated_lag_time():
    mu, lam = 0.45, 3.0
    h0 = mu * lam
    assert m.lag_factor(m.baranyi_q0(mu, lam)) == pytest.approx(math.exp(-h0), rel=1e-9)
    # unlimited exponential growth: ln X(t) -> ln X0 + mu (t - lag) for t >> lag (that IS the definition of lambda)
    r = m.simulate(dict(mu_opt=mu, ks=1e-4, s0=500.0, x0=1e-3, y_xs=0.5, alpha=0.0, lag_h=lam, duration_hours=20.0, dt=0.1))
    x_end, t_end = r["biomass_X"][-1], r["time_hours"][-1]
    assert math.log(x_end / 1e-3) == pytest.approx(mu * (t_end - lam), abs=2e-3)
    assert r["lag_factor"][0] < 0.3 and r["lag_factor"][-1] > 0.999


# ---------------- closed-form checks of each equation ----------------
def test_neutral_model_equals_v1_monod():
    """Neutral v2 == v1 Monod. Reference: v1 at a 10x finer step (v1's own dt=0.5 is inaccurate as S -> 0; v2 sub-steps internally)."""
    ref = simulate_monod_rk4(mu_max=0.45, ks=2.5, y_xs=0.5, y_px=0.35, x0=1.0, s0=25.0, p0=0.0, duration_hours=24.0, dt=0.05)
    v2 = m.simulate(dict(mu_opt=0.45, ks=2.5, y_xs=0.5, alpha=0.35, x0=1.0, s0=25.0, p0=0.0, duration_hours=24.0, dt=0.5))
    for key in ("biomass_X", "substrate_S", "product_P"):
        for i, b in enumerate(v2[key]):
            a = ref[key][i * 10]
            assert abs(a - b) <= max(5e-3, 1e-3 * abs(a)), (key, v2["time_hours"][i], a, b)


def test_death_is_exponential_decay():
    r = m.simulate({**NO_GROWTH, "kd": 0.05, "x0": 4.0, "s0": 10.0, "duration_hours": 20.0, "dt": 0.5})
    assert r["biomass_X"][-1] == pytest.approx(4.0 * math.exp(-0.05 * 20), rel=1e-4)


def test_maintenance_consumes_substrate_without_growth():
    r = m.simulate({**NO_GROWTH, "ms": 0.03, "x0": 5.0, "s0": 50.0, "duration_hours": 10.0, "dt": 0.5})
    assert 50.0 - r["substrate_S"][-1] == pytest.approx(0.03 * 5.0 * 10.0, rel=0.01)
    assert r["biomass_X"][-1] == pytest.approx(5.0, rel=1e-6)
    # without substrate nothing can be consumed (S never negative)
    r0 = m.simulate({**NO_GROWTH, "ms": 0.5, "x0": 5.0, "s0": 0.0, "duration_hours": 5.0})
    assert min(r0["substrate_S"]) >= 0.0


def test_luedeking_piret_growth_linked_and_non_growth_linked():
    g = m.simulate(dict(mu_opt=0.4, ks=1.0, x0=0.5, s0=30.0, alpha=2.0, beta=0.0, duration_hours=20.0, dt=0.25))
    assert g["product_P"][-1] == pytest.approx(2.0 * (g["biomass_X"][-1] - 0.5), rel=2e-3)   # dP = alpha dX
    ng = m.simulate({**NO_GROWTH, "alpha": 3.0, "beta": 0.02, "x0": 4.0, "s0": 5.0, "duration_hours": 25.0, "dt": 0.5})
    assert ng["product_P"][-1] == pytest.approx(0.02 * 4.0 * 25.0, rel=1e-4)                  # dP = beta X t (alpha term needs mu)


def test_catabolite_repression_scales_product_formation():
    base = {**NO_GROWTH, "beta": 0.02, "x0": 4.0, "s0": 3.0, "duration_hours": 10.0, "dt": 0.5}
    free = m.simulate(base)
    rep = m.simulate({**base, "kr": 1.0})
    assert rep["product_P"][-1] == pytest.approx(free["product_P"][-1] * 1.0 / (1.0 + 3.0), rel=1e-4)   # Kr/(Kr+S)


def test_constant_feed_volume_and_dilution_without_cells():
    r = m.simulate({**NO_GROWTH, "x0": 0.001, "s0": 5.0, "v0": 10.0, "feed_mode": "constant", "feed_f0": 0.5, "feed_sf": 100.0, "duration_hours": 8.0, "dt": 0.25})
    v = r["volume_L"][-1]
    assert v == pytest.approx(10.0 + 0.5 * 8.0, rel=1e-6)
    s_expected = 100.0 - (100.0 - 5.0) * 10.0 / v          # S*V = S0*V0 + Sf*(V - V0)
    assert r["substrate_S"][-1] == pytest.approx(s_expected, rel=1e-4)


def test_exponential_feed_volume():
    r = m.simulate({**NO_GROWTH, "x0": 0.001, "v0": 10.0, "feed_mode": "exponential", "feed_f0": 0.1, "feed_mu": 0.2, "feed_sf": 50.0,
                    "feed_start_h": 2.0, "duration_hours": 12.0, "dt": 0.1})
    assert r["volume_L"][-1] == pytest.approx(10.0 + 0.1 / 0.2 * (math.exp(0.2 * 10.0) - 1), rel=1e-3)   # feed switches on inside an RK4 step (kink at t_start): O(dt) error
    assert r["feed_rate"][0] == 0.0 and r["feed_rate"][-1] == pytest.approx(0.1 * math.exp(2.0), rel=1e-4)   # no feed before t_start


def test_v_max_stops_feeding():
    r = m.simulate({**NO_GROWTH, "x0": 0.001, "v0": 10.0, "v_max": 12.0, "feed_mode": "constant", "feed_f0": 1.0, "feed_sf": 50.0, "duration_hours": 10.0, "dt": 0.25})
    assert 12.0 <= r["volume_L"][-1] <= 12.0 + 1.0 * 0.25 + 1e-6
    assert r["feed_rate"][-1] == 0.0


@pytest.mark.parametrize("mode,kw", [("constant", dict(feed_f0=0.3)), ("exponential", dict(feed_f0=0.05, feed_mu=0.1))])
def test_fed_batch_mass_balance_biomass_vs_substrate(mode, kw):
    """With kd = ms = 0: d(XV)/dt = mu X V and d(SV)/dt = -mu X V / Y + F Sf  =>  X V gain = Y x substrate consumed (exactly)."""
    p = dict(mu_opt=0.5, ks=0.1, y_xs=0.45, x0=0.5, s0=8.0, v0=10.0, feed_mode=mode, feed_sf=200.0, feed_start_h=4.0,
             duration_hours=20.0, dt=0.25, **kw)
    r = m.simulate(p)
    v_end = r["volume_L"][-1]
    consumed = p["s0"] * p["v0"] + p["feed_sf"] * (v_end - p["v0"]) - r["substrate_S"][-1] * v_end
    xv_gain = r["biomass_X"][-1] * v_end - p["x0"] * p["v0"]
    assert xv_gain == pytest.approx(0.45 * consumed, rel=5e-3)
    assert r["summary"]["substrate_consumed_g"] == pytest.approx(consumed, rel=1e-3)


def test_fed_batch_stiff_case_stays_physical():
    """Small Ks + high cell density is stiff for explicit RK4; the internal sub-stepping must keep S >= 0 and conserve mass."""
    r = m.simulate(dict(mu_opt=0.65, ks=0.01, y_xs=0.45, x0=5.0, s0=1.0, v0=10.0, feed_mode="constant", feed_f0=0.5, feed_sf=400.0,
                        duration_hours=10.0, dt=0.5))
    assert min(r["substrate_S"]) >= 0.0 and all(math.isfinite(x) for x in r["biomass_X"])
    v_end = r["volume_L"][-1]
    consumed = 1.0 * 10 + 400 * (v_end - 10) - r["substrate_S"][-1] * v_end
    assert (r["biomass_X"][-1] * v_end - 5.0 * 10) == pytest.approx(0.45 * consumed, rel=5e-3)


def test_temperature_and_ph_limit_growth_and_profiles_work():
    base = dict(mu_opt=0.4, ks=1.0, x0=0.5, s0=50.0, duration_hours=12.0, dt=0.25)
    opt = m.simulate(base)["biomass_X"][-1]
    cold = m.simulate({**base, "temperature": 15.0})["biomass_X"][-1]
    acid = m.simulate({**base, "ph": 3.5})["biomass_X"][-1]
    dead = m.simulate({**base, "temperature": 45.0})["biomass_X"][-1]
    assert dead == pytest.approx(0.5) and cold < opt and acid < opt
    # a temperature profile that drops to a lethal value half-way stops growth afterwards
    prof = m.simulate(base, {"temperature": [(0, 30.0), (5.99, 30.0), (6.0, 46.0), (12, 46.0)]})
    half = m.simulate({**base, "duration_hours": 6.0})["biomass_X"][-1]
    assert prof["biomass_X"][-1] == pytest.approx(half, rel=0.02)
    assert prof["temperature"][0] == 30.0 and prof["temperature"][-1] == 46.0


def test_oxygen_limitation_slows_growth():
    base = dict(mu_opt=0.4, ks=1.0, x0=0.5, s0=50.0, duration_hours=10.0, dt=0.25, k_o=10.0)
    assert m.simulate({**base, "dissolved_oxygen": 5.0})["biomass_X"][-1] < m.simulate({**base, "dissolved_oxygen": 80.0})["biomass_X"][-1]


def test_substrate_inhibition_slows_start_at_high_s0():
    base = dict(mu_opt=0.4, ks=1.0, ki=5.0, x0=0.5, duration_hours=3.0, dt=0.1)
    assert m.simulate({**base, "s0": 100.0})["mu"][0] < m.simulate({**base, "s0": 3.0})["mu"][0]


def test_validation_errors():
    for bad in (dict(t_min=30, t_opt=20), dict(ph_opt=9, ph_max=8), dict(feed_mode="constant"), dict(feed_mode="bogus"),
                dict(dt=0.001, duration_hours=100), dict(x0=0), dict(ki=-1), dict(duration_hours=10, dt=20)):
        with pytest.raises(ValueError):
            m.simulate(bad)


# ---------------- presets ----------------
@pytest.mark.parametrize("name", list(m.PRESETS))
def test_presets_are_physical(name):
    pr = m.PRESETS[name]
    r = m.simulate(pr["params"], pr.get("profiles"))
    assert min(r["substrate_S"]) >= 0 and min(r["biomass_X"]) > 0 and min(r["product_P"]) >= 0
    assert all(math.isfinite(x) for x in r["biomass_X"] + r["product_P"])
    assert r["volume_L"][-1] >= pr["params"]["v0"]


def test_preset_yeast_batch_yield_below_theoretical_ethanol_maximum():
    r = m.simulate(**{"params": m.PRESETS["yeast_ethanol_batch"]["params"]})
    assert r["summary"]["final_V"] == r["parameters"]["v0"]                 # batch: volume constant
    assert 0.30 < r["summary"]["yp_s_mass"] <= 0.511                         # Gay-Lussac maximum 0.511 g ethanol / g glucose
    assert 5 < r["summary"]["final_X"] < 15 and r["summary"]["final_S"] < 1.0


def test_preset_ecoli_exponential_feed_holds_mu_near_setpoint():
    pr = m.PRESETS["ecoli_protein_fedbatch"]
    r = m.simulate(pr["params"])
    late = r["mu"][-1]
    assert late == pytest.approx(pr["params"]["feed_mu"], rel=0.1)           # quasi-steady: mu follows the feed rate constant
    assert r["summary"]["final_V"] > pr["params"]["v0"] and r["summary"]["final_V"] <= pr["params"]["v_max"] + 1
    assert r["substrate_S"][-1] < 0.1                                        # substrate-limited feeding


def test_preset_penicillin_is_non_growth_associated_with_ph_shift():
    pr = m.PRESETS["penicillium_penicillin_fedbatch"]
    assert pr["params"]["alpha"] == 0.0 and pr["params"]["beta"] > 0
    r = m.simulate(pr["params"], pr["profiles"])
    i_shift = next(i for i, t in enumerate(r["time_hours"]) if t >= 70)
    assert r["ph"][0] == 6.5 and r["ph"][i_shift] == 7.2                    # pH shift is applied
    # product accumulates mostly AFTER growth has slowed (mu small, P still rising)
    i_slow = next(i for i, mu in enumerate(r["mu"]) if i > 30 and mu < 0.02)
    assert r["product_P"][-1] > 3 * r["product_P"][i_slow] and r["mu"][-1] < 0.02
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
def test_presets_endpoint(viewer):
    d = viewer.get("/api/digital-twin/v2/presets/").json()
    assert {p["key"] for p in d["presets"]} == set(m.PRESETS)
    assert d["parameters"]["mu_opt"]["unit"] == "1/h" and d["parameters"]["k_o"]["unit"] == "% air sat."
    assert APIClient().get("/api/digital-twin/v2/presets/").status_code == 401


@pytest.mark.django_db
def test_simulate_defaults_equal_v1_endpoint(viewer):
    v1 = viewer.post("/api/digital-twin/simulate/", {"mu_max": 0.45, "ks": 2.5, "y_xs": 0.5, "y_px": 0.35, "x0": 1, "s0": 25, "p0": 0, "duration_hours": 24, "dt": 0.5}, format="json").json()
    v2 = viewer.post("/api/digital-twin/v2/simulate/", {"mu_opt": 0.45, "ks": 2.5, "y_xs": 0.5, "alpha": 0.35, "x0": 1, "s0": 25, "p0": 0, "duration_hours": 24, "dt": 0.5}, format="json").json()
    assert abs(v1["summary"]["final_P"] - v2["summary"]["final_P"]) < 0.02 * v1["summary"]["final_P"]
    assert v2["inputs_source"] == "parameters" and v2["measured"] is None and v2["fit"] is None


@pytest.mark.django_db
def test_simulate_with_preset_and_override(viewer):
    r = viewer.post("/api/digital-twin/v2/simulate/", {"preset": "ecoli_protein_fedbatch", "duration_hours": 12}, format="json")
    assert r.status_code == 200
    d = r.json()
    assert d["preset"] == "ecoli_protein_fedbatch" and d["parameters"]["feed_mode"] == "exponential" and d["time_hours"][-1] == 12.0
    assert len(d["mu"]) == len(d["time_hours"]) == len(d["volume_L"])
    assert viewer.post("/api/digital-twin/v2/simulate/", {"preset": "nope"}, format="json").status_code == 400


@pytest.mark.django_db
def test_simulate_validation_errors(viewer):
    url = "/api/digital-twin/v2/simulate/"
    assert viewer.post(url, {"mu_opt": -1}, format="json").status_code == 400
    assert viewer.post(url, {"t_min": 40, "t_opt": 30}, format="json").status_code == 400
    assert viewer.post(url, {"feed_mode": "constant"}, format="json").status_code == 400
    assert viewer.post(url, {"feed_mode": "weird"}, format="json").status_code == 400
    assert viewer.post(url, {"dt": 0.01, "duration_hours": 100}, format="json").status_code == 400
    assert viewer.post(url, {"profiles": {"salinity": [[0, 1]]}}, format="json").status_code == 400
    assert viewer.post(url, {"batch_id": 99999}, format="json").status_code == 404
    assert APIClient().post(url, {}, format="json").status_code == 401


@pytest.mark.django_db
def test_simulate_from_batch_readings_overlays_measured_and_reports_fit(viewer):
    b = Batch.objects.create(batch_code="TW1", name="tw", organism="Saccharomyces cerevisiae", target_temperature=30, target_ph=5)
    t0 = datetime(2026, 1, 1, tzinfo=dt_tz.utc)
    rows = [(0, 30.0, 5.0, 80, 2.0, 60.0, 0.0), (6, 30.5, 5.1, 60, 6.0, 45.0, 6.0), (12, 31.0, 5.0, 40, 14.0, 20.0, 18.0), (18, 30.0, 5.0, 40, 20.0, 5.0, 28.0)]
    BatchReading.objects.bulk_create(
        BatchReading(batch=b, timestamp=t0 + timedelta(hours=h), temperature=t, ph=p, dissolved_oxygen=do, od600=od, glucose_g_l=g, product_g_l=pr, volume_l=100)
        for h, t, p, do, od, g, pr in rows
    )
    d = viewer.post("/api/digital-twin/v2/simulate/", {"batch_id": b.id, "mu_opt": 0.4, "ks": 1.0, "y_xs": 0.1, "alpha": 4.0}, format="json").json()
    assert d["inputs_source"] == "readings"
    p = d["parameters"]
    assert (p["x0"], p["s0"], p["p0"], p["v0"]) == (0.8, 60.0, 0.0, 100.0)     # od600 2.0 * 0.4 g/L per OD
    assert d["time_hours"][-1] == 18.0
    # T / pH / DO inputs follow the measured readings
    assert d["temperature"][0] == 30.0 and d["temperature"][-1] == 30.0 and max(d["temperature"]) == pytest.approx(31.0, abs=0.01)
    assert d["dissolved_oxygen"][0] == 80.0 and d["dissolved_oxygen"][-1] == 40.0
    # measured points overlay + RMSE
    assert d["measured"]["time_hours"] == [0.0, 6.0, 12.0, 18.0] and d["measured"]["product_P"][-1] == 28.0
    assert d["fit"]["n_points"] == 4 and all(d["fit"][k] is not None and d["fit"][k] >= 0 for k in ("rmse_X", "rmse_S", "rmse_P"))
    # an explicit constant beats the measured profile; use_readings=false falls back to batch fields
    d2 = viewer.post("/api/digital-twin/v2/simulate/", {"batch_id": b.id, "temperature": 35.0}, format="json").json()
    assert set(d2["temperature"]) == {35.0}
    d3 = viewer.post("/api/digital-twin/v2/simulate/", {"batch_id": b.id, "use_readings": False}, format="json").json()
    assert d3["inputs_source"] == "batch_fields" and d3["measured"] is None


@pytest.mark.django_db
def test_batch_without_readings_uses_batch_fields(viewer):
    b = Batch.objects.create(batch_code="TW2", name="tw", organism="E. coli", biomass_concentration=3.0, substrate_concentration=12.0, product_yield=1.0, volume_liters=50)
    d = viewer.post("/api/digital-twin/v2/simulate/", {"batch_id": b.id}, format="json").json()
    assert d["inputs_source"] == "batch_fields" and (d["parameters"]["x0"], d["parameters"]["s0"], d["parameters"]["v0"]) == (3.0, 12.0, 50.0)


@pytest.mark.django_db
def test_clear_resets_optional_parameters_to_null(viewer):
    d = viewer.post("/api/digital-twin/v2/simulate/", {"preset": "penicillium_penicillin_fedbatch", "duration_hours": 20, "clear": ["ki", "kr", "v_max"]}, format="json").json()
    p = d["parameters"]
    assert p["ki"] is None and p["kr"] is None and p["v_max"] is None
    assert viewer.post("/api/digital-twin/v2/simulate/", {"clear": ["mu_opt"]}, format="json").status_code == 400
