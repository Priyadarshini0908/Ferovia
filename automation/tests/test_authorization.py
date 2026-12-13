import pytest

from automation.pages.screens import BatchDetailPage, BatchesPage, NavBar
from automation.utils.tc import case, tc

M = "Authorization"


@pytest.mark.parametrize("role,expected", [
    case("TC_AUTHZ_001", M, "Admin profile shows ADMIN badge", "admin", "ADMIN", priority="P0", critical=True),
    case("TC_AUTHZ_002", M, "Operator profile shows PROCESS OPERATOR", "operator", "PROCESS OPERATOR", priority="P0", critical=True),
    case("TC_AUTHZ_003", M, "QC profile shows QC ANALYST", "qc", "QC ANALYST", priority="P0", critical=True),
    case("TC_AUTHZ_030", M, "Engineer profile shows PROCESS ENGINEER", "engineer", "PROCESS ENGINEER", priority="P0", critical=True),
])
def test_role_badge(login_as, role, expected):
    app = login_as(role)
    nav = NavBar(app)
    nav.go("profile")
    assert nav.wait_visible("profile_role_text").text.strip().upper() == expected


@pytest.mark.parametrize("role,can_add", [
    case("TC_AUTHZ_004", M, "Admin sees Add batch button", "admin", True, priority="P0", critical=True),
    case("TC_AUTHZ_005", M, "Operator does NOT see Add batch button", "operator", False, priority="P0", critical=True),
    case("TC_AUTHZ_006", M, "QC Analyst does NOT see Add batch button", "qc", False, priority="P0", critical=True),
    case("TC_AUTHZ_031", M, "Engineer sees Add batch button", "engineer", True, priority="P0", critical=True),
])
def test_add_button_by_role(login_as, role, can_add):
    app = login_as(role)
    NavBar(app).go("batches")
    page = BatchesPage(app).wait_loaded()
    assert page.is_visible(page.ADD, 4) is can_add


@pytest.mark.parametrize("role,can_import", [
    case("TC_AUTHZ_007", M, "Admin sees CSV import", "admin", True, priority="P1"),
    case("TC_AUTHZ_008", M, "Operator does NOT see CSV import", "operator", False, priority="P1"),
    case("TC_AUTHZ_009", M, "QC Analyst does NOT see CSV import", "qc", False, priority="P1"),
])
def test_import_by_role(login_as, role, can_import):
    app = login_as(role)
    NavBar(app).go("batches")
    page = BatchesPage(app).wait_loaded()
    assert page.is_visible(page.IMPORT_CSV, 4) is can_import


@pytest.mark.parametrize("role,edit,delete,upload", [
    case("TC_AUTHZ_010", M, "Admin sees Edit, Delete and Upload", "admin", True, True, True, priority="P0", critical=True),
    case("TC_AUTHZ_011", M, "Operator sees no Edit/Delete/Upload", "operator", False, False, False, priority="P0", critical=True),
    case("TC_AUTHZ_012", M, "QC Analyst sees no Edit/Delete/Upload", "qc", False, False, False, priority="P0", critical=True),
    case("TC_AUTHZ_032", M, "Engineer sees Edit and Upload but no Delete", "engineer", True, False, True, priority="P0", critical=True),
])
def test_detail_actions_by_role(login_as, role, edit, delete, upload):
    app = login_as(role)
    NavBar(app).go("batches")
    BatchesPage(app).wait_loaded().open_first()
    d = BatchDetailPage(app).wait_loaded()
    for tag, expected in ((d.EDIT, edit), (d.DELETE, delete), (d.UPLOAD, upload)):
        assert d.is_visible(tag, 3) is expected, tag


@pytest.mark.parametrize("role,sees_admin,gear", [
    case("TC_AUTHZ_013", M, "Admin sees user-management card", "admin", True, True, priority="P0", critical=True),
    case("TC_AUTHZ_014", M, "Operator does not see user-management", "operator", False, False, priority="P0", critical=True),
    case("TC_AUTHZ_015", M, "QC Analyst does not see user-management", "qc", False, False, priority="P0", critical=True),
    case("TC_AUTHZ_033", M, "Engineer does not see user-management", "engineer", False, True, priority="P0", critical=True),
])
def test_admin_card_by_role(login_as, role, sees_admin, gear):
    app = login_as(role)
    nav = NavBar(app)
    nav.go("profile")
    assert nav.is_visible("settings_gear_btn", 8) is gear   # engineers get the gear for alert thresholds only
    if gear:
        nav.tap("settings_gear_btn")
        assert nav.is_visible("profile_admin_users_card", 15 if sees_admin else 3) is sees_admin


@pytest.mark.tc(id="TC_AUTHZ_016", module=M, name="QC Analyst has no AFIE tab (no ai.recommend)", priority="P0", critical=True,
                expected="nav_afie_tab absent")
def test_qc_has_no_afie_tab(qc_app):
    nav = NavBar(qc_app)
    nav.go("alerts")
    assert not nav.exists("nav_afie_tab")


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
