import pytest

from automation.pages.screens import BatchDetailPage, BatchesPage, NavBar
from automation.utils.tc import case, tc

M = "Authorization"


@pytest.mark.parametrize("role,expected", [
    case("TC_AUTHZ_001", M, "Admin profile shows ADMIN role", "admin", "ADMIN", priority="P0", critical=True),
    case("TC_AUTHZ_002", M, "Operator profile shows OPERATOR role", "operator", "OPERATOR", priority="P0", critical=True),
    case("TC_AUTHZ_003", M, "Viewer profile shows VIEWER role", "viewer", "VIEWER", priority="P0", critical=True),
])
def test_role_badge(login_as, role, expected):
    app = login_as(role)
    nav = NavBar(app)
    nav.go("profile")
    assert nav.wait_visible("profile_role_text").text.strip().upper() == expected


@pytest.mark.parametrize("role,can_add", [
    case("TC_AUTHZ_004", M, "Admin sees Add batch button", "admin", True, priority="P0", critical=True),
    case("TC_AUTHZ_005", M, "Operator sees Add batch button", "operator", True, priority="P0", critical=True),
    case("TC_AUTHZ_006", M, "Viewer does NOT see Add batch button", "viewer", False, priority="P0", critical=True),
])
def test_add_button_by_role(login_as, role, can_add):
    app = login_as(role)
    NavBar(app).go("batches")
    page = BatchesPage(app).wait_loaded()
    assert page.is_visible(page.ADD, 4) is can_add


@pytest.mark.parametrize("role,can_import", [
    case("TC_AUTHZ_007", M, "Admin sees CSV import", "admin", True, priority="P1"),
    case("TC_AUTHZ_008", M, "Operator sees CSV import", "operator", True, priority="P1"),
    case("TC_AUTHZ_009", M, "Viewer does NOT see CSV import", "viewer", False, priority="P1"),
])
def test_import_by_role(login_as, role, can_import):
    app = login_as(role)
    NavBar(app).go("batches")
    page = BatchesPage(app).wait_loaded()
    assert page.is_visible(page.IMPORT_CSV, 4) is can_import


@pytest.mark.parametrize("role,can_edit", [
    case("TC_AUTHZ_010", M, "Admin sees Edit/Delete/Upload on detail", "admin", True, priority="P0", critical=True),
    case("TC_AUTHZ_011", M, "Operator sees Edit/Delete/Upload on detail", "operator", True, priority="P0", critical=True),
    case("TC_AUTHZ_012", M, "Viewer sees NO Edit/Delete/Upload on detail", "viewer", False, priority="P0", critical=True),
])
def test_detail_actions_by_role(login_as, role, can_edit):
    app = login_as(role)
    NavBar(app).go("batches")
    BatchesPage(app).wait_loaded().open_first()
    d = BatchDetailPage(app).wait_loaded()
    for tag in (d.EDIT, d.DELETE, d.UPLOAD):
        assert d.is_visible(tag, 3) is can_edit, tag


@pytest.mark.parametrize("role,sees_admin", [
    case("TC_AUTHZ_013", M, "Admin sees user-management card", "admin", True, priority="P0", critical=True),
    case("TC_AUTHZ_014", M, "Operator does not see user-management", "operator", False, priority="P0", critical=True),
    case("TC_AUTHZ_015", M, "Viewer does not see user-management", "viewer", False, priority="P0", critical=True),
])
def test_admin_card_by_role(login_as, role, sees_admin):
    app = login_as(role)
    nav = NavBar(app)
    nav.go("profile")
    assert nav.is_visible("profile_admin_users_card", 8) is sees_admin


@pytest.mark.tc(id="TC_AUTHZ_016", module=M, name="Viewer has no mark-read buttons on alerts", priority="P0", critical=True,
                expected="No mark_read buttons displayed")
def test_viewer_no_mark_read(viewer_app):
    nav = NavBar(viewer_app)
    nav.go("alerts")
    nav.wait_visible("alerts_title_text")
    assert not nav.exists("alerts_item_0_mark_read_btn")


@pytest.mark.tc(id="TC_AUTHZ_017", module=M, name="Operator sees mark-read for unread alert", priority="P0", critical=True,
                preconditions="At least one unread alert (created through API)", expected="mark_read button on an unread alert")
def test_operator_mark_read_visible(operator_app, api):
    api_alert = __import__("requests").post(f"{api.base}/api/afie/evaluate/", headers=api.h, timeout=15, json={
        "current_temperature": 45, "target_temperature": 30, "current_ph": 5.5, "target_ph": 5.5,
        "dissolved_oxygen": 45, "elapsed_hours": 1, "create_alerts": True})
    assert api_alert.status_code == 200
    nav = NavBar(operator_app)
    nav.go("alerts")
    from automation.pages.screens import AlertsPage
    AlertsPage(operator_app).wait_loaded()
    assert nav.is_visible("alerts_item_0_mark_read_btn", 6)
