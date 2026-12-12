"""Role-based UI: who may see create/edit/delete/admin controls."""
import pytest
from helpers import *

WRITE_BTNS = [("batches", "batches_add_btn"), ("batches", "batches_import_csv_btn")]


@pytest.mark.critical
@pytest.mark.parametrize("role,expected", [("admin", True), ("operator", True), ("viewer", False)])
@pytest.mark.parametrize("route,tid", WRITE_BTNS)
def test_batch_list_write_controls(fresh, role, expected, route, tid):
    go(fresh, route, role); assert has(fresh, "batches_title_text", 40)
    assert (has(fresh, tid, 5) if expected else absent(fresh, tid, 1.5))


@pytest.mark.parametrize("role,expected", [("admin", True), ("operator", False), ("viewer", False)])
def test_organism_editor_button_admin_only(fresh, role, expected):
    go(fresh, "profile", role); assert has(fresh, "profile_title_text", 40)
    assert (has(fresh, "profile_organisms_btn", 5) if expected else absent(fresh, "profile_organisms_btn", 1.5))


@pytest.mark.parametrize("role,expected", [("admin", True), ("operator", False), ("viewer", False)])
def test_user_management_card_admin_only(fresh, role, expected):
    go(fresh, "profile", role); assert has(fresh, "profile_title_text", 40)
    assert (has(fresh, "profile_admin_users_card", 25) if expected else absent(fresh, "profile_admin_users_card", 1.5))


@pytest.mark.parametrize("role", ROLES)
def test_role_shown_on_profile(fresh, role):
    go(fresh, "profile", role); assert has(fresh, "profile_role_text", 40) and role in find(fresh, "profile_role_text").text.lower()


@pytest.mark.parametrize("role", ROLES)
def test_signed_in_banner_names_role(fresh, role):
    go(fresh, "dashboard", role); assert has(fresh, "dashboard_signed_in_text", 40)
    wait(fresh, 40).until(lambda d: role in find(d, "dashboard_signed_in_text").text.lower())   # text is filled in after the profile loads


def test_viewer_sees_read_only_banner(fresh):
    go(fresh, "dashboard", "viewer"); assert has(fresh, "dashboard_title_text", 40)
    wait(fresh, 40).until(lambda d: "read-only" in text(d).lower() or "read only" in text(d).lower())


@pytest.mark.parametrize("role", ["admin", "operator"])
def test_writers_do_not_see_read_only_banner(fresh, role):
    go(fresh, "dashboard", role); assert has(fresh, "dashboard_title_text", 40) and "read-only access" not in text(fresh).lower()


@pytest.mark.parametrize("role", ROLES)
def test_report_button_visible_to_all_roles_on_detail(fresh, role):
    b = api("GET", "api/batches/?page_size=1", role)
    if b.status_code != 200 or not b.json().get("results"): pytest.skip("no batch to open")
    go(fresh, f"batches/{b.json()['results'][0]['id']}", role); assert has(fresh, "batch_detail_report_btn", 40)


@pytest.mark.parametrize("role,expected", [("admin", True), ("operator", True), ("viewer", False)])
def test_edit_delete_buttons_on_detail(fresh, role, expected):
    b = api("GET", "api/batches/?page_size=1", role)
    if b.status_code != 200 or not b.json().get("results"): pytest.skip("no batch to open")
    go(fresh, f"batches/{b.json()['results'][0]['id']}", role); assert has(fresh, "batch_detail_code_text", 40)
    for tid in ("batch_detail_edit_btn", "batch_detail_delete_btn"):
        assert (has(fresh, tid, 5) if expected else absent(fresh, tid, 1.0))
