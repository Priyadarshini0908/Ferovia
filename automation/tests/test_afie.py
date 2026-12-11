import pytest
import requests

from automation.pages.screens import AfiePage, NavBar
from automation.utils.tc import case

M = "AFIE"
BASE = dict(current_temp=30, target_temp=30, current_ph=5.5, target_ph=5.5, do=45, elapsed=0)


def _open(app):
    NavBar(app).go("afie")
    return AfiePage(app)


def _api(api, **p):
    v = {**BASE, **p}
    r = requests.post(f"{api.base}/api/afie/evaluate/", headers=api.h, timeout=15, json={
        "current_temperature": v["current_temp"], "target_temperature": v["target_temp"], "current_ph": v["current_ph"],
        "target_ph": v["target_ph"], "dissolved_oxygen": v["do"], "elapsed_hours": v["elapsed"]})
    assert r.status_code == 200, r.text
    return r.json()


SCENARIOS = [
    ("nominal telemetry", {}),
    ("temp +1.0 (below warning)", dict(current_temp=31.0)),
    ("temp +1.5 (warning)", dict(current_temp=31.5)),
    ("temp -2 (warning)", dict(current_temp=28)),
    ("temp +3 (critical)", dict(current_temp=33)),
    ("temp -5 (critical)", dict(current_temp=25)),
    ("pH +0.3 (below warning)", dict(current_ph=5.8)),
    ("pH +0.5 (warning)", dict(current_ph=6.0)),
    ("pH -0.9 (critical)", dict(current_ph=4.6)),
    ("DO 25 (warning)", dict(do=25)),
    ("DO 15 (critical)", dict(do=15)),
    ("DO 95 (info)", dict(do=95)),
    ("elapsed 80h (warning)", dict(elapsed=80)),
    ("elapsed 130h (critical)", dict(elapsed=130)),
    ("multiple deviations", dict(current_temp=34, current_ph=4.0, do=10, elapsed=130)),
]


@pytest.mark.parametrize("label,vals", [
    case(f"TC_AFIE_{i + 1:03d}", M, f"AFIE verdict matches backend: {lbl}", lbl, vals, priority="P0" if i < 5 else "P1",
         critical=i < 5, test_data=str(vals), expected="Overall status and finding count equal backend result")
    for i, (lbl, vals) in enumerate(SCENARIOS)
])
def test_evaluate_matches_backend(admin_app, api, label, vals):
    exp = _api(api, **vals)
    p = _open(admin_app)
    p.set(**vals)
    p.evaluate()
    txt = p.wait_visible(p.OVERALL, 20).text
    assert f"Overall: {exp['overall_status']}" in txt
    assert f"({exp['findings_count']} findings)" in txt


@pytest.mark.tc(id="TC_AFIE_016", module=M, name="Finding card shows severity chip and title", priority="P1",
                test_data="temp +3", expected="critical chip on first finding")
def test_finding_card(admin_app):
    p = _open(admin_app)
    p.set(current_temp=33)
    p.evaluate()
    assert p.wait_visible("afie_finding_0_severity_text").text.lower() == "critical"
    assert "temperature" in p.text("afie_finding_0_title_text").lower()


@pytest.mark.parametrize("label,vals,fragment", [
    case("TC_AFIE_017", M, "Rejects pH above 14", "ph>14", dict(current_ph=14.5), "pH", priority="P1"),
    case("TC_AFIE_018", M, "Rejects negative target pH", "ph<0", dict(target_ph=-1), "pH", priority="P1"),
    case("TC_AFIE_019", M, "Rejects DO above 100", "do>100", dict(do=101), "oxygen", priority="P1"),
    case("TC_AFIE_020", M, "Rejects temperature above 120", "t>120", dict(current_temp=121), "temperature", priority="P1"),
    case("TC_AFIE_021", M, "Rejects non-numeric DO", "do=abc", dict(do="abc"), "oxygen", priority="P1"),
    case("TC_AFIE_022", M, "Rejects negative elapsed hours", "el<0", dict(elapsed=-1), "elapsed", priority="P2"),
])
def test_invalid(admin_app, label, vals, fragment):
    p = _open(admin_app)
    p.set(**vals)
    p.evaluate()
    assert fragment.lower() in p.wait_visible(p.ERROR).text.lower()
    assert not p.exists(p.OVERALL)


@pytest.mark.tc(id="TC_AFIE_023", module=M, name="AI recommendation returns a result with source label", priority="P0", critical=True,
                expected="source is 'fallback' or 'claude'; at least one recommendation")
def test_ai_recommendation(admin_app):
    p = _open(admin_app)
    p.tap(p.AI)
    src = p.wait_visible("afie_ai_source_text", 40).text
    assert src.split(":")[-1].strip() in ("fallback", "claude")
    assert p.is_visible("afie_ai_rec_0_text")


@pytest.mark.tc(id="TC_AFIE_024", module=M, name="AI recommendation reacts to a hot, low-oxygen scenario", priority="P1",
                test_data="temp 36 vs 30, DO 15", expected="Risk shown as high")
def test_ai_high_risk(admin_app):
    p = _open(admin_app)
    p.set(current_temp=36, do=15)
    p.tap(p.AI)
    assert "risk: high" in p.wait_visible("afie_ai_summary_text", 40).text.lower()


@pytest.mark.tc(id="TC_AFIE_025", module=M, name="AI rejects invalid telemetry before calling backend", priority="P2",
                test_data="pH 20", expected="AI error banner")
def test_ai_invalid(admin_app):
    p = _open(admin_app)
    p.set(current_ph=20)
    p.tap(p.AI)
    assert p.wait_visible("afie_ai_error_banner")


@pytest.mark.tc(id="TC_AFIE_026", module=M, name="Viewer can evaluate AFIE (read-only analysis)", priority="P1",
                expected="Overall text visible")
def test_viewer_evaluate(viewer_app):
    p = _open(viewer_app)
    p.evaluate()
    assert p.wait_visible(p.OVERALL, 20)
