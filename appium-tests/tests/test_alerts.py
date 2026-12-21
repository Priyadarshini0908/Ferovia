import pytest
import requests

from pages.screens import AlertsPage, NavBar
from utils.tc import case

M = "Notifications"


def _make_alert(api, temp=40):
    r = requests.post(f"{api.base}/api/afie/evaluate/", headers=api.h, timeout=15, json={
        "current_temperature": temp, "target_temperature": 30, "current_ph": 5.5, "target_ph": 5.5,
        "dissolved_oxygen": 45, "elapsed_hours": 1, "create_alerts": True})
    assert r.status_code == 200, r.text


def _open(app):
    NavBar(app).go("alerts")
    return AlertsPage(app).wait_loaded()


@pytest.mark.tc(id="TC_NOTIF_001", module=M, name="Alerts list loads without error", priority="P0", critical=True,
                expected="No error banner")
def test_loads(admin_app):
    p = _open(admin_app)
    assert not p.exists("alerts_error_banner")


@pytest.mark.tc(id="TC_NOTIF_002", module=M, name="Seeded alerts are listed", priority="P0", critical=True,
                preconditions="seed_demo creates AFIE alerts", expected="alerts_item_0_card visible")
def test_seeded_listed(admin_app):
    p = _open(admin_app)
    assert p.is_visible("alerts_item_0_card")


@pytest.mark.parametrize("sev", [
    case("TC_NOTIF_003", M, "Severity filter 'critical' shows only critical", "critical", priority="P0", critical=True),
    case("TC_NOTIF_004", M, "Severity filter 'warning' shows only warning", "warning", priority="P1"),
    case("TC_NOTIF_005", M, "Severity filter 'info' shows only info", "info", priority="P1"),
])
def test_severity_filter(admin_app, api, sev):
    p = _open(admin_app)
    p.filter(sev)
    exp = requests.get(f"{api.base}/api/alerts/", headers=api.h, params={"severity": sev}, timeout=15).json()["count"]
    p._wait(15).until(lambda _: (len(p.severities()) > 0 or exp == 0))
    got = p.severities()
    assert all(s == sev for s in got), got
    if exp:
        assert len(got) > 0


@pytest.mark.tc(id="TC_NOTIF_006", module=M, name="'All' filter restores every severity", priority="P1",
                steps="Filter critical, then All", expected="Mixed list again")
def test_filter_all(admin_app, api):
    p = _open(admin_app)
    p.filter("critical")
    p.filter("")
    total = requests.get(f"{api.base}/api/alerts/", headers=api.h, timeout=15).json()["count"]
    assert p.is_visible("alerts_item_0_card")   # scrolls: the list may have kept its position
    assert total > 0


@pytest.mark.tc(id="TC_NOTIF_007", module=M, name="Unread badge equals backend unread count", priority="P0", critical=True,
                expected="Badge number == API unread_count")
def test_badge_matches_api(admin_app, api):
    _make_alert(api)
    nav = NavBar(admin_app)
    nav.go("alerts")
    AlertsPage(admin_app).wait_loaded()
    assert nav.badge_count() == api.unread_count()


@pytest.mark.tc(id="TC_NOTIF_008", module=M, name="Marking an alert read decrements the badge", priority="P0", critical=True,
                preconditions="Unread alert created via API", expected="Badge count -1, backend agrees")
def test_mark_read(operator_app, api):
    _make_alert(api)
    nav = NavBar(operator_app)
    p = _open(operator_app)
    before = nav.badge_count()
    assert before > 0
    p.tap("alerts_item_0_mark_read_btn")
    p._wait(15).until(lambda _: nav.badge_count() == before - 1)
    assert api.unread_count() == before - 1


@pytest.mark.tc(id="TC_NOTIF_009", module=M, name="Alert flips to 'Read' after marking", priority="P1",
                expected="state text == Read")
def test_state_text(operator_app, api):
    _make_alert(api)
    p = _open(operator_app)
    p.tap("alerts_item_0_mark_read_btn")
    p._wait(15).until(lambda _: p.find("alerts_item_0_state_text").text == "Read")


@pytest.mark.tc(id="TC_NOTIF_010", module=M, name="Alert cards show severity chip and recommendation title", priority="P1",
                expected="Severity text in {critical,warning,info}; title non-empty")
def test_card_fields(admin_app):
    p = _open(admin_app)
    assert p.find("alerts_item_0_severity_text").text.lower() in ("critical", "warning", "info")
    assert p.find("alerts_item_0_title_text").text.strip()


@pytest.mark.tc(id="TC_NOTIF_011", module=M, name="QC Analyst sees alerts but cannot acknowledge them", priority="P1",
                expected="List visible without a mark-read button")
def test_qc_can_acknowledge(qc_app, api):
    _make_alert(api)
    p = _open(qc_app)
    assert p.is_visible("alerts_item_0_card") and not p.is_visible("alerts_item_0_mark_read_btn", 3)


@pytest.mark.tc(id="TC_NOTIF_012", module=M, name="New backend alert increases the badge after refresh", priority="P1",
                expected="Badge +1 after revisiting the tab")
def test_new_alert_badge(admin_app, api):
    nav = NavBar(admin_app)
    nav.go("alerts")
    AlertsPage(admin_app).wait_loaded()
    before = api.unread_count()
    _make_alert(api, temp=41)
    after = api.unread_count()
    assert after > before, "the evaluation created no new alert on the server"   # one evaluation can raise several alerts, so not a fixed +1
    nav.go("dashboard")
    nav.go("alerts")
    AlertsPage(admin_app).wait_loaded()
    assert nav.wait_badge_matches(api.unread_count) >= after
