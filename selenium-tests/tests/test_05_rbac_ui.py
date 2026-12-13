"""Permission-based UI: every control follows the signed-in user's permission codes (one demo account per designation)."""
import json
import pytest
from helpers import *

# control -> demo accounts that must see it (everyone else must not)
LIST_CONTROLS = {"batches_add_btn": {"admin", "operator", "engineer"}, "batches_import_csv_btn": {"admin", "operator", "engineer"}}
DETAIL_CONTROLS = {"batch_detail_edit_btn": {"admin", "engineer"}, "batch_detail_delete_btn": {"admin"},
                   "batch_detail_complete_btn": {"admin", "qc", "engineer"}, "batch_detail_sample_add_btn": {"admin", "qc", "engineer"},
                   "batch_detail_upload_photo_btn": {"admin", "operator", "engineer"}, "batch_detail_report_btn": set(ROLES)}
PROFILE_CONTROLS = {"profile_organisms_btn": {"admin"}, "profile_admin_users_card": {"admin"}, "profile_roles_btn": {"admin"}}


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
    """A batch that is not completed, so completing and sample entry are possible."""
    b = api("GET", "api/batches/?status=active&page_size=1", "admin")
    if b.status_code != 200 or not b.json().get("results"): pytest.skip("no active batch to open")
    return b.json()["results"][0]["id"]


@pytest.mark.critical
@pytest.mark.parametrize("role", ROLES)
@pytest.mark.parametrize("tid", DETAIL_CONTROLS)
def test_batch_detail_controls(fresh, open_batch, role, tid):
    go(fresh, f"batches/{open_batch}", role); assert has(fresh, "batch_detail_code_text", 40)
    _check(fresh, role, tid, DETAIL_CONTROLS[tid])


@pytest.mark.parametrize("role", ROLES)
@pytest.mark.parametrize("tid", PROFILE_CONTROLS)
def test_admin_settings_controls(fresh, role, tid):
    go(fresh, "profile", role); assert has(fresh, "profile_title_text", 40)
    _check(fresh, role, tid, PROFILE_CONTROLS[tid])


@pytest.mark.parametrize("role", ROLES)
def test_designation_shown_on_profile(fresh, role):
    go(fresh, "profile", role); assert has(fresh, "profile_role_text", 40)
    wait(fresh, 40).until(lambda d: TITLE[role] in find(d, "profile_role_text").text.lower())   # text is empty until the page has faded in


@pytest.mark.parametrize("role", ROLES)
def test_signed_in_banner_names_designation(fresh, role):
    go(fresh, "dashboard", role); assert has(fresh, "dashboard_signed_in_text", 40)
    wait(fresh, 40).until(lambda d: TITLE[role] in find(d, "dashboard_signed_in_text").text.lower())   # filled in after the profile loads


def test_view_only_banner_for_an_account_that_can_only_view(fresh):
    """UI-only check without creating a user: the stored session is reduced to batch.view."""
    go(fresh, "dashboard", "qc"); assert has(fresh, "dashboard_title_text", 40)
    fresh.execute_script("const u=JSON.parse(localStorage.getItem('fu'));u.permissions=['batch.view'];localStorage.setItem('fu',JSON.stringify(u));")
    fresh.refresh()
    assert has(fresh, "readonly_banner_text", 40) and absent(fresh, "batches_add_btn", 0.5)


@pytest.mark.parametrize("role", ROLES)
def test_demo_accounts_do_not_see_view_only_banner(fresh, role):
    go(fresh, "dashboard", role); assert has(fresh, "dashboard_title_text", 40) and absent(fresh, "readonly_banner_text", 1.0)
