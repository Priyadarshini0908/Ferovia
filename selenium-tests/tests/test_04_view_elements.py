"""Every main view exposes its documented test ids (UI contract)."""
import pytest
from helpers import *

DASH = ["dashboard_title_text", "dashboard_signed_in_text", "dashboard_analytics_title_text", "dashboard_status_title_text",
        "dashboard_temp_title_text", "dashboard_ph_title_text", "dashboard_yield_title_text", "dashboard_glossary_btn"]
BATCHES = ["batches_title_text", "batches_search_input", "batches_filter_toggle_btn", "batches_list", "batches_count_text", "batches_prev_btn",
           "batches_next_btn", "batches_page_text"]
TWIN = ["twin_title_text", "twin_subtitle_text", "twin_preset_dropdown", "twin_model_dropdown", "twin_run_btn", "twin_batch_dropdown",
        "twin_use_batch_btn", "twin_advanced_toggle_btn", "twin_equations_toggle_btn"]
AFIE = ["afie_title_text", "afie_subtitle_text", "afie_organism_input", "afie_evaluate_btn", "afie_ai_btn"]
ALERTS = ["alerts_title_text", "alerts_list"]
PROFILE = ["profile_title_text", "profile_summary_card", "profile_name_text", "profile_email_text", "profile_role_text", "profile_capabilities_title_text",
           "profile_capabilities_list", "profile_fullname_input", "profile_phone_input", "profile_designation_input", "profile_department_input",
           "profile_org_input", "profile_bio_input", "profile_save_btn", "profile_old_password_input", "profile_new_password_input",
           "profile_confirm_password_input", "profile_change_password_btn", "profile_logout_btn"]

CASES = [(r, "dashboard", t) for r in ROLES for t in DASH] + [(r, "batches", t) for r in ROLES for t in BATCHES] + \
        [(r, "twin", t) for r in ("admin", "engineer") for t in TWIN] + [(r, "afie", t) for r in ("admin", "engineer") for t in AFIE] + \
        [(r, "alerts", t) for r in ROLES for t in ALERTS] + [(r, "profile", t) for r in ROLES for t in PROFILE]


@pytest.mark.parametrize("role,route,tid", CASES, ids=[f"{r}-{v}-{t}" for r, v, t in CASES])
def test_view_has_element(fresh, role, route, tid):
    go(fresh, route, role)
    assert has(fresh, tid, 40), f"{tid} missing on {route} for {role}"
