"""Permission-based UI: every control follows the signed-in user's permission codes (one demo account per designation)."""
import json
import uuid
import pytest
from helpers import *

# control -> demo accounts that must see it (everyone else must not)
LIST_CONTROLS = {"batches_add_btn": {"admin", "engineer"}, "batches_import_csv_btn": {"admin", "engineer"}}
DETAIL_CONTROLS = {"batch_detail_edit_btn": {"admin", "engineer"}, "batch_detail_delete_btn": {"admin"},
                   "batch_detail_complete_btn": {"admin", "engineer"}, "batch_detail_sample_add_btn": {"admin", "qc"},
                   "batch_detail_report_btn": {"admin", "qc", "engineer"},
                   "batch_tab_analysis": {"admin", "engineer"}, "batch_report_section_title_text": {"admin", "qc", "engineer"}, "batch_detail_pause_btn": {"admin", "operator"},
                   "batch_detail_abort_btn": {"admin", "operator"}, "batch_detail_reading_add_btn": {"admin", "operator"}}
# controls that sit in a tab of the batch page rather than on the Overview
DETAIL_TAB = {"batch_detail_sample_add_btn": "process", "batch_detail_reading_add_btn": "process", "batch_detail_report_btn": "downstream",
              "batch_report_section_title_text": "downstream"}
SETTINGS_CONTROLS = {"profile_organisms_btn": {"admin", "engineer"}, "profile_admin_users_card": {"admin"}, "profile_roles_btn": {"admin"}}


def _check(d, role, tid, allowed):
    assert (has(d, tid, 25) if role in allowed else absent(d, tid, 1.5)), f"{tid} wrong for {role}"


@pytest.mark.critical
@pytest.mark.parametrize("role", ROLES)
@pytest.mark.parametrize("tid", LIST_CONTROLS)
def test_batch_list_write_controls(fresh, role, tid):
    go(fresh, "batches", role); assert has(fresh, "batches_title_text", 40)
    _check(fresh, role, tid, LIST_CONTROLS[tid])


@pytest.fixture(scope="module")
def open_batch():
    """Our own open batch. Picking "any active batch" on the live site can pick one that another worker then deletes."""
    code = "SEL-RBAC-" + uuid.uuid4().hex[:8]
    r = api("POST", "api/batches/", "admin", json={"batch_code": code, "name": "Selenium permissions", "organism": "Saccharomyces cerevisiae",
                                                  "volume_liters": 5})
    assert r.status_code == 201, r.text
    start_batch(r.json()["id"])       # planned -> upstream records -> running
    yield r.json()["id"]
    api("DELETE", f"api/batches/{r.json()['id']}/", "admin")


@pytest.mark.critical
@pytest.mark.parametrize("role", ROLES)
@pytest.mark.parametrize("tid", DETAIL_CONTROLS)
def test_batch_detail_controls(fresh, open_batch, role, tid):
    go(fresh, f"batches/{open_batch}", role); assert has(fresh, "batch_detail_code_text", 40)
    if tid in DETAIL_TAB and has(fresh, f"batch_tab_{DETAIL_TAB[tid]}", 5): click(fresh, f"batch_tab_{DETAIL_TAB[tid]}")
    _check(fresh, role, tid, DETAIL_CONTROLS[tid])


@pytest.mark.parametrize("role", ROLES)
@pytest.mark.parametrize("tid", SETTINGS_CONTROLS)
def test_admin_settings_controls(fresh, role, tid):
    go(fresh, "profile", role)   # the Settings tab: My account first, then the sections this role may use
    assert has(fresh, "profile_title_text", 40)
    if role in ("admin", "engineer"): assert has(fresh, "profile_organisms_btn", 40)
    _check(fresh, role, tid, SETTINGS_CONTROLS[tid])


SECTIONS = ["settings_my_account_title_text", "settings_users_title_text", "settings_roles_title_text", "settings_organisms_title_text", "settings_about_title_text"]


def test_admin_settings_reads_my_account_users_roles_presets_about(fresh):
    go(fresh, "profile", "admin")
    assert has(fresh, "profile_admin_users_card", 40) and has(fresh, "settings_about_title_text", 40)
    assert find(fresh, "profile_title_text").text == "Settings"
    ys = [fresh.execute_script("return document.querySelector('[data-testid=\"%s\"]').getBoundingClientRect().top + window.scrollY" % t) for t in SECTIONS]
    assert ys == sorted(ys), ys


def test_old_settings_link_lands_on_the_settings_tab(fresh):
    go(fresh, "settings", "admin"); assert has(fresh, "profile_title_text", 40) and has(fresh, "profile_admin_users_card", 40)
    assert fresh.execute_script("return location.hash") == "#/profile"


@pytest.mark.parametrize("role", ROLES)
def test_designation_shown_on_profile(fresh, role):
    go(fresh, "profile", role); assert has(fresh, "profile_role_text", 40)
    wait(fresh, 40).until(lambda d: TITLE[role] in find(d, "profile_role_text").text.lower())   # text is empty until the page has faded in


@pytest.mark.parametrize("role", ROLES)
def test_signed_in_banner_names_designation(fresh, role):
    go(fresh, "dashboard", role); assert has(fresh, "dashboard_signed_in_text", 40)
    wait(fresh, 40).until(lambda d: TITLE[role] in find(d, "dashboard_role_badge").text.lower())   # the role is said once, in the badge; filled in after the profile loads
    assert "·" not in find(fresh, "dashboard_signed_in_text").text and TITLE[role] not in find(fresh, "dashboard_signed_in_text").text.lower()


def test_view_only_banner_for_an_account_that_can_only_view(fresh):
    """UI-only check without creating a user: the stored session is reduced to batch.view."""
    go(fresh, "dashboard", "qc"); assert has(fresh, "dashboard_title_text", 40)
    fresh.execute_script("const u=JSON.parse(localStorage.getItem('fu'));u.permissions=['batch.view'];localStorage.setItem('fu',JSON.stringify(u));")
    fresh.refresh()
    assert has(fresh, "readonly_banner_text", 40) and absent(fresh, "batches_add_btn", 0.5)


@pytest.mark.parametrize("role", ROLES)
def test_demo_accounts_do_not_see_view_only_banner(fresh, role):
    go(fresh, "dashboard", role); assert has(fresh, "dashboard_title_text", 40) and absent(fresh, "readonly_banner_text", 1.0)


def test_admin_add_employee_form(fresh):
    """Opens and cancels only: creating accounts is not done against the live site."""
    go(fresh, "settings", "admin"); click(fresh, "profile_add_employee_btn", 60)
    for tid in ("employee_name_input", "employee_email_input", "employee_phone_input", "employee_id_input", "employee_designation_dropdown", "employee_create_btn"):
        assert has(fresh, tid), tid
    options = find(fresh, "employee_designation_dropdown").text
    assert all(n in options for n in ("Process Operator", "QC Analyst", "Process Engineer"))
    click(fresh, "employee_cancel_btn")
    assert absent(fresh, "employee_dialog", 0.5)


@pytest.mark.parametrize("role", [r for r in ROLES if r != "admin"])
def test_non_admin_cannot_add_employee(fresh, role):
    go(fresh, "profile", role); assert has(fresh, "profile_title_text", 40)
    if role == "engineer":   # has the Organism presets section, but no user management
        assert has(fresh, "profile_organisms_btn", 40)
    else:
        assert absent(fresh, "profile_organisms_btn", 1.5)
    assert absent(fresh, "settings_gear_btn", 0)
    assert absent(fresh, "profile_add_employee_btn", 0)
