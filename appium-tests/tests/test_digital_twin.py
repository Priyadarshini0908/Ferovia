import pytest
import requests

from pages.screens import NavBar, TwinPage
from utils.tc import case

M = "Kinetic Simulator"
DEFAULTS = dict(mu_max=0.45, ks=2.5, y_xs=0.5, y_px=0.35, x0=1, s0=25, p0=0, duration=24, dt=0.5)


def _open(app):
    NavBar(app).go("twin")
    return TwinPage(app)


# The simulator form's field names differ from the v2 API's (the app maps them in TwinScreen.kt, CORE_PARAM). The API ignores names it does
# not know, so sending "mu_max"/"y_px" made the expected value the default run's, not the run being tested.
API_NAMES = {"mu_max": "mu_opt", "y_px": "alpha", "duration": "duration_hours"}


def _api_sim(api, **p):
    body = {API_NAMES.get(k, k): v for k, v in {**DEFAULTS, **p}.items()}
    r = requests.post(f"{api.base}/api/digital-twin/v2/simulate/", headers=api.h, json=body, timeout=30)
    assert r.status_code == 200, r.text
    return r.json()["summary"]


def _wait_result(page):
    page.wait_visible("twin_final_x_card", 30)


@pytest.mark.tc(id="TC_TWIN_001", module=M, name="Twin screen shows title and all nine parameter inputs", priority="P0", critical=True,
                expected="All inputs visible")
def test_inputs_present(admin_app):
    p = _open(admin_app)
    for k in DEFAULTS:
        assert p.is_visible(f"twin_{k}_input"), k


@pytest.mark.tc(id="TC_TWIN_002", module=M, name="Default parameters pre-filled", priority="P1", expected="mu_max=0.45")
def test_defaults(admin_app):
    p = _open(admin_app)
    assert p.attr("twin_mu_max_input", "text") == "0.45"


@pytest.mark.tc(id="TC_TWIN_003", module=M, name="Run simulation with defaults shows four result cards", priority="P0", critical=True,
                expected="X, S, P, peak mu cards visible")
def test_run_defaults(admin_app):
    p = _open(admin_app)
    p.run()
    _wait_result(p)
    for tag in ("twin_final_x_card", "twin_final_s_card", "twin_final_p_card", "twin_peak_mu_card"):
        assert p.is_visible(tag), tag


@pytest.mark.tc(id="TC_TWIN_004", module=M, name="Simulation chart rendered after run", priority="P0", critical=True,
                expected="twin_chart visible")
def test_chart(admin_app):
    p = _open(admin_app)
    p.run()
    _wait_result(p)
    p.scroll_to("twin_chart")
    assert p.is_visible("twin_chart")


@pytest.mark.parametrize("params", [
    case("TC_TWIN_005", M, "Final biomass matches backend: defaults", {}, priority="P0", critical=True),
    case("TC_TWIN_006", M, "Final biomass matches backend: high mu_max", dict(mu_max=1.2)),
    case("TC_TWIN_007", M, "Final biomass matches backend: low mu_max", dict(mu_max=0.05)),
    case("TC_TWIN_008", M, "Final biomass matches backend: long duration", dict(duration=72)),
    case("TC_TWIN_009", M, "Final biomass matches backend: fine step", dict(dt=0.1, duration=12)),
    case("TC_TWIN_010", M, "Final biomass matches backend: substrate rich", dict(s0=200)),
    case("TC_TWIN_011", M, "Final biomass matches backend: substrate poor", dict(s0=1)),
    case("TC_TWIN_012", M, "Final biomass matches backend: high Ks", dict(ks=50)),
    case("TC_TWIN_013", M, "Final biomass matches backend: low yield Yxs", dict(y_xs=0.1)),
    case("TC_TWIN_014", M, "Final biomass matches backend: Ypx zero", dict(y_px=0)),
])
def test_results_match_backend(admin_app, api, params):
    exp = _api_sim(api, **params)
    p = _open(admin_app)
    p.set(**params)
    p.run()
    _wait_result(p)
    assert f"{exp['final_X']:.3f}" in p.text("twin_final_x_card")
    assert f"{exp['final_S']:.3f}" in p.text("twin_final_s_card")
    assert f"{exp['final_P']:.3f}" in p.text("twin_final_p_card")


INVALID = [
    ("mu_max zero", dict(mu_max=0), "μmax"),
    ("mu_max above 5", dict(mu_max=5.1), "μmax"),
    ("Ks zero", dict(ks=0), "Ks"),
    ("Ks above 200", dict(ks=201), "Ks"),
    ("Yxs zero", dict(y_xs=0), "Yxs"),
    ("Yxs above 5", dict(y_xs=6), "Yxs"),
    ("Ypx negative", dict(y_px=-1), "Ypx"),
    ("X0 zero", dict(x0=0), "X0"),
    ("S0 negative", dict(s0=-1), "S0"),
    ("S0 above 500", dict(s0=501), "S0"),
    ("duration below 0.5", dict(duration=0.4), "Duration"),
    ("duration above 500", dict(duration=501), "Duration"),   # the limit is 500 h (app TWIN_FIELDS and API max_value)
    ("dt below 0.05", dict(dt=0.01), "dt"),
    ("dt above 4", dict(dt=5), "dt"),
    ("non-numeric mu_max", dict(mu_max="abc"), "μmax"),
]


@pytest.mark.parametrize("label,params,fragment", [
    case(f"TC_TWIN_{15 + i:03d}", M, f"Rejects invalid input: {lbl}", lbl, params, frag, priority="P1",
         test_data=str(params), expected=f"Error mentioning {frag}; no result")
    for i, (lbl, params, frag) in enumerate(INVALID)
])
def test_invalid_inputs(admin_app, label, params, fragment):
    p = _open(admin_app)
    p.set(**params)
    p.run()
    assert fragment in p.wait_visible("twin_error_banner").text
    assert not p.exists("twin_final_x_card")


@pytest.mark.tc(id="TC_TWIN_030", module=M, name="QC Analyst has no Simulator tab", priority="P1", critical=True,
                expected="nav_digital_twin_tab absent")
def test_qc_can_simulate(qc_app):
    nav = NavBar(qc_app)
    nav.go("alerts")
    assert not nav.exists("nav_digital_twin_tab")


@pytest.mark.tc(id="TC_TWIN_031", module=M, name="Biomass grows: final X exceeds initial X0 for default run", priority="P1",
                expected="final_X > 1")
def test_biomass_grows(admin_app):
    p = _open(admin_app)
    p.run()
    _wait_result(p)
    val = float(p.text("twin_final_x_card").split()[-1])
    assert val > 1.0
