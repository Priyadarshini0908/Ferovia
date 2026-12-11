import pytest

from automation.pages.screens import DashboardPage, NavBar
from automation.utils.tc import case

M = "Dashboard"
CARDS = list(zip(DashboardPage.CARDS, ["Total batches", "Active", "Completed", "Avg yield", "Avg temp", "Avg pH"]))


@pytest.mark.parametrize("tag,label", [
    case(f"TC_DASH_{i + 1:03d}", M, f"KPI card '{lbl}' is displayed with its label", tag, lbl, priority="P1")
    for i, (tag, lbl) in enumerate(CARDS)
])
def test_kpi_card_label(admin_app, tag, label):
    p = DashboardPage(admin_app)
    assert label.lower() in p.card_text(tag).lower()


@pytest.mark.tc(id="TC_DASH_007", module=M, name="Total batches KPI equals backend count", priority="P0", critical=True,
                expected="UI total == API count")
def test_total_matches_api(admin_app, api):
    total = api.list_batches()["count"]
    text = DashboardPage(admin_app).card_text("dashboard_total_card")
    assert str(total) in text.split()


@pytest.mark.tc(id="TC_DASH_008", module=M, name="Active batches KPI equals backend active count", priority="P0", critical=True,
                expected="UI active == API filter count")
def test_active_matches_api(admin_app, api):
    active = api.list_batches(status="active")["count"]
    assert str(active) in DashboardPage(admin_app).card_text("dashboard_active_card").split()


@pytest.mark.tc(id="TC_DASH_009", module=M, name="Completed batches KPI equals backend completed count", priority="P1",
                expected="UI completed == API filter count")
def test_completed_matches_api(admin_app, api):
    done = api.list_batches(status="completed")["count"]
    assert str(done) in DashboardPage(admin_app).card_text("dashboard_completed_card").split()


@pytest.mark.parametrize("tag", [
    case(f"TC_DASH_{10 + i:03d}", M, f"Chart '{t}' is rendered", t, priority="P1")
    for i, t in enumerate(DashboardPage.CHARTS)
])
def test_chart_visible(admin_app, tag):
    p = DashboardPage(admin_app).wait_loaded()
    p.scroll_to(tag)
    assert p.is_visible(tag)


@pytest.mark.tc(id="TC_DASH_014", module=M, name="Dashboard KPI increases after creating a batch", priority="P1",
                steps="Create batch via API; reopen dashboard", expected="Total +1")
def test_total_updates(admin_app, api, temp_batch):
    before = api.list_batches()["count"]
    temp_batch()
    nav = NavBar(admin_app)
    nav.go("batches")
    nav.go("dashboard")
    page = DashboardPage(admin_app)
    page.wait_loaded()
    assert str(before + 1) in page.card_text("dashboard_total_card").split()


@pytest.mark.tc(id="TC_DASH_015", module=M, name="No error banner on healthy dashboard load", priority="P0", critical=True,
                expected="No dashboard_error_banner")
def test_no_error_banner(admin_app):
    p = DashboardPage(admin_app).wait_loaded()
    assert not p.exists("dashboard_error_banner")


@pytest.mark.tc(id="TC_DASH_016", module=M, name="Viewer can see the dashboard", priority="P0", critical=True,
                expected="KPI cards visible for viewer")
def test_viewer_dashboard(viewer_app):
    assert DashboardPage(viewer_app).wait_loaded().is_visible("dashboard_total_card")
