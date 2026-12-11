"""P0 cross-module regression flows (marker: regression)."""
import pytest

from automation.pages.screens import BatchDetailPage, BatchFormPage, BatchesPage, DashboardPage, LoginPage, NavBar, TwinPage
from automation.utils.tc import unique

M = "Regression"
pytestmark = pytest.mark.regression


@pytest.mark.tc(id="TC_REG_P0_001", module=M, name="Full batch lifecycle: create -> search -> edit -> delete", priority="P0", critical=True,
                steps="Operator creates, finds, edits, then deletes a batch", expected="Each step visible in UI and backend")
def test_batch_lifecycle(operator_app, api):
    nav = NavBar(operator_app)
    nav.go("batches")
    page = BatchesPage(operator_app).wait_loaded()
    code = unique("RG")
    page.tap(page.ADD)
    f = BatchFormPage(operator_app).wait_loaded()
    f.fill(code=code, name="Lifecycle", organism="Yeast")
    f.save()
    page.wait_visible("batches_title_text")
    page.search(code)
    page.wait_count(1)
    page.open_first()
    d = BatchDetailPage(operator_app).wait_loaded()
    d.tap(d.EDIT)
    f = BatchFormPage(operator_app).wait_loaded()
    f.fill(name="Lifecycle Edited")
    f.save()
    page.wait_visible("batches_title_text")
    res = api.list_batches(search=code)
    assert res["results"][0]["name"] == "Lifecycle Edited"
    page.open_first()
    BatchDetailPage(operator_app).wait_loaded().delete_confirm()
    page.wait_visible("batches_title_text")
    assert api.list_batches(search=code)["count"] == 0


@pytest.mark.tc(id="TC_REG_P0_002", module=M, name="Viewer cannot modify data anywhere in the UI", priority="P0", critical=True,
                expected="No write controls on batches/detail/alerts")
def test_viewer_readonly(viewer_app):
    nav = NavBar(viewer_app)
    nav.go("batches")
    page = BatchesPage(viewer_app).wait_loaded()
    assert not page.is_visible(page.ADD, 2) and not page.is_visible(page.IMPORT_CSV, 2)
    page.open_first()
    d = BatchDetailPage(viewer_app).wait_loaded()
    assert not d.is_visible(d.EDIT, 2) and not d.is_visible(d.DELETE, 2)
    d.back()
    nav.go("alerts")
    assert not nav.exists("alerts_item_0_mark_read_btn")


@pytest.mark.tc(id="TC_REG_P0_003", module=M, name="Login -> dashboard -> logout -> login round trip", priority="P0", critical=True,
                expected="Back on dashboard")
def test_auth_roundtrip(admin_app):
    nav = NavBar(admin_app)
    nav.go("profile")
    nav.tap("profile_logout_btn")
    from automation.config import settings
    LoginPage(admin_app).wait_loaded().login(*settings.creds("admin"))
    DashboardPage(admin_app).wait_loaded()


@pytest.mark.tc(id="TC_REG_P0_004", module=M, name="Every main tab opens without an error banner", priority="P0", critical=True,
                expected="No *_error_banner on any tab")
def test_all_tabs_clean(admin_app):
    nav = NavBar(admin_app)
    for name in ["dashboard", "batches", "alerts", "twin", "afie", "profile"]:
        nav.go(name)
        assert not any(nav.exists(f"{p}_error_banner") for p in ("dashboard", "batches", "alerts", "twin", "afie", "profile")), name


@pytest.mark.tc(id="TC_REG_P0_005", module=M, name="Seeded data is visible: 8+ batches, KPI and list agree", priority="P0", critical=True,
                expected="Dashboard total == list count")
def test_dashboard_list_agree(admin_app, api):
    total = api.list_batches()["count"]
    assert str(total) in DashboardPage(admin_app).card_text("dashboard_total_card").split()
    NavBar(admin_app).go("batches")
    assert BatchesPage(admin_app).wait_loaded().count() == total


@pytest.mark.tc(id="TC_REG_P0_006", module=M, name="Digital Twin run works for a viewer and operator", priority="P0", critical=True,
                expected="Result cards for both roles")
def test_twin_roles(login_as):
    for role in ("viewer", "operator"):
        app = login_as(role)
        NavBar(app).go("twin")
        p = TwinPage(app)
        p.run()
        p.wait_visible("twin_final_x_card", 30)
        NavBar(app).go("profile")
        app.find_element("id", "profile_logout_btn").click()
        LoginPage(app).wait_loaded()


@pytest.mark.tc(id="TC_REG_P0_007", module=M, name="Role enforcement is also enforced by backend for viewer writes", priority="P0", critical=True,
                expected="Backend rejects viewer batch creation with 403")
def test_backend_enforces_viewer(api):
    import requests
    from automation.config import settings
    email, pw = settings.creds("viewer")
    tok = requests.post(f"{api.base}/api/auth/login/", json={"email": email, "password": pw}, timeout=15).json()["access"]
    r = requests.post(f"{api.base}/api/batches/", headers={"Authorization": f"Bearer {tok}"}, timeout=15,
                      json={"batch_code": unique("VW"), "name": "n", "organism": "o"})
    assert r.status_code == 403


@pytest.mark.tc(id="TC_REG_P0_008", module=M, name="Alert badge, list and backend unread count agree", priority="P0", critical=True,
                expected="Badge == backend unread")
def test_alert_consistency(admin_app, api):
    nav = NavBar(admin_app)
    nav.go("alerts")
    from automation.pages.screens import AlertsPage
    AlertsPage(admin_app).wait_loaded()
    assert nav.badge_count() == api.unread_count()
