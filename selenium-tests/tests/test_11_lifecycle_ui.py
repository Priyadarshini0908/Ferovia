"""Batch lifecycle in the web app: stepper, gated Start, upstream records, downstream cascade, product QC, sample rejection, traceability,
the Analysis tab and the role task list on Home. Every batch is created through the API with the SELTEST- prefix and removed afterwards."""
import pytest
from helpers import *
from selenium.webdriver.common.by import By
from test_07_batch_crud_forms import PFX, _api_create, clean_after  # noqa: F401 (shared cleanup fixture)


def _open(d, batch_id, role, tab=None):
    go(d, f"batches/{batch_id}", role); assert has(d, "batch_detail_code_text", 40)
    if tab:
        click(d, f"batch_tab_{tab}"); assert has(d, f"batch_tab_{tab}_panel", 30)


def _saved(d, tid, needle, err_tid, timeout=30):
    """Wait for the saved value to show; if it never does, fail with what the dialog said instead of a bare timeout."""
    def seen(x):
        e = x.find_elements(*by_tid(tid))
        return bool(e) and needle in e[0].text
    try:
        wait(d, timeout).until(seen)
    except Exception:
        dlg = d.find_elements(*by_tid(err_tid))
        raise AssertionError(f"{tid} never showed {needle!r}; dialog said: {dlg[0].text if dlg else '(no error shown, no dialog)'}; page: {text(d)[-400:]}")


def _patch(batch_id, role, status):
    r = api("PATCH", f"api/batches/{batch_id}/", role, json={"status": status}); assert r.status_code == 200, r.text


def _downstream_batch():
    """A batch that ran, has one sample with a product titre, and is now in Downstream."""
    b = _api_create(); start_batch(b["id"])
    for body in ({"time_h": 0, "biomass_g_l": 1, "substrate_g_l": 20, "product_g_l": 0}, {"time_h": 5, "biomass_g_l": 2, "substrate_g_l": 10, "product_g_l": 10}):
        r = api("POST", f"api/batches/{b['id']}/samples/", "qc", json=body); assert r.status_code == 201, r.text
    _patch(b["id"], "engineer", "completed"); _patch(b["id"], "operator", "downstream")
    return b


def test_a_planned_batch_shows_setpoints_not_current_values(fresh):
    b = _api_create()                                    # created Planned
    _open(fresh, b["id"], "operator")
    for tid in ("batch_detail_temp_text", "batch_detail_ph_text", "batch_detail_do_text", "batch_detail_metrics_text", "batch_detail_product_text"):
        assert "Not started" in find(fresh, tid).text, (tid, find(fresh, tid).text)
    assert "target" in find(fresh, "batch_detail_temp_text").text and "target" in find(fresh, "batch_detail_ph_text").text
    start_batch(b["id"])                                 # once it runs, the current values are back
    _open(fresh, b["id"], "operator")
    assert "Not started" not in find(fresh, "batch_detail_temp_text").text and "°C" in find(fresh, "batch_detail_temp_text").text


def _enabled(d, tid, timeout=15):
    """Is the control enabled? Re-reads it while the page is still redrawing (a stale node is not an answer)."""
    import time as _t
    from selenium.common.exceptions import StaleElementReferenceException
    end = _t.time() + timeout
    while True:
        try:
            return d.find_element(*by_tid(tid)).is_enabled()
        except StaleElementReferenceException:
            if _t.time() > end:
                raise
            _t.sleep(0.3)


def test_readings_and_samples_forms_are_disabled_before_the_start_with_the_reason(fresh):
    b = _api_create()                                    # Planned
    _open(fresh, b["id"], "operator", "process")
    note = find(fresh, "batch_detail_reading_not_started_text").text
    assert "has not started yet" in note and "readings" in note and "Running" in note
    for tid in ("batch_detail_reading_time_h_input", "batch_detail_reading_temperature_c_input", "batch_detail_reading_ph_input", "batch_detail_reading_do_pct_input",
                "batch_detail_reading_add_btn", "batch_detail_reading_import_btn"):
        find(fresh, tid); assert not _enabled(fresh, tid), tid
    # the server refuses the same thing, whatever the page shows
    r = api("POST", f"api/batches/{b['id']}/readings/", "operator", json={"time_h": 1, "temperature_c": 30, "ph": 5, "do_pct": 40})
    assert r.status_code == 400 and "has not started yet" in r.text
    _open(fresh, b["id"], "qc", "process")
    assert "lab samples" in find(fresh, "batch_detail_sample_not_started_text").text
    find(fresh, "batch_detail_sample_add_btn"); assert not _enabled(fresh, "batch_detail_sample_add_btn") and not _enabled(fresh, "batch_detail_sample_time_h_input")
    assert api("POST", f"api/batches/{b['id']}/samples/", "qc", json={"time_h": 1, "biomass_g_l": 1}).status_code == 400
    start_batch(b["id"])                                 # running: usable, and no "not started" line
    _open(fresh, b["id"], "operator", "process")
    find(fresh, "batch_detail_reading_add_btn"); assert _enabled(fresh, "batch_detail_reading_add_btn") and absent(fresh, "batch_detail_reading_not_started_text", 0.5)


def test_an_aborted_batch_has_no_reading_form(fresh):
    b = _api_create()
    _patch(b["id"], "operator", "aborted")
    _open(fresh, b["id"], "operator", "process")
    assert "aborted" in find(fresh, "batch_detail_reading_not_started_text").text and absent(fresh, "batch_detail_reading_form", 0.5)


def test_overview_shows_the_stepper_at_the_current_step(fresh):
    b = _api_create()
    _open(fresh, b["id"], "operator")
    assert has(fresh, "batch_detail_stepper", 20)
    for s in ["planned", "prepared", "active", "completed", "downstream", "released"]:
        assert has(fresh, f"batch_stepper_{s}", 5), s
    assert "current step" in find(fresh, "batch_stepper_planned").get_attribute("aria-label")


def test_start_is_blocked_with_reasons_until_the_upstream_records_exist(fresh):
    b = _api_create()
    _open(fresh, b["id"], "operator")
    assert has(fresh, "batch_detail_start_blocked_card", 20)
    assert "sterilisation" in find(fresh, "batch_detail_start_blocked_card").text.lower()
    assert not find(fresh, "batch_detail_start_btn").is_enabled()
    record_upstream(b["id"], "operator")
    _open(fresh, b["id"], "operator")
    assert absent(fresh, "batch_detail_start_blocked_card", 1.5) and find(fresh, "batch_detail_start_btn").is_enabled()
    click(fresh, "batch_detail_start_btn")
    assert wait(fresh, 30).until(lambda d: "running" in find(d, "batch_detail_status_text").text.lower())


def test_operator_records_sterilisation_from_the_upstream_tab(fresh):
    b = _api_create()
    _open(fresh, b["id"], "operator", "process")
    assert has(fresh, "batch_upstream_checklist", 20) and "cannot be started yet" in find(fresh, "batch_upstream_status_text").text
    click(fresh, "batch_upstream_sterilisation_edit_btn")
    type_into(fresh, "upstream_sterilisation_temperature_c_input", "abc"); type_into(fresh, "upstream_sterilisation_hold_minutes_input", "25")
    click(fresh, "upstream_sterilisation_save_btn")
    assert has(fresh, "upstream_sterilisation_error_banner", 10)                       # refused before anything is sent
    type_into(fresh, "upstream_sterilisation_temperature_c_input", "121"); click(fresh, "upstream_sterilisation_save_btn")
    assert wait(fresh, 30).until(lambda d: "F0" in find(d, "batch_upstream_sterilisation_card").text)
    r = api("GET", f"api/batches/{b['id']}/upstream/", "operator"); assert r.json()["sterilisation"]["temperature_c"] == 121


def test_media_needs_a_lot_number_for_every_component(fresh):
    b = _api_create()
    _open(fresh, b["id"], "operator", "process")
    click(fresh, "batch_upstream_media_edit_btn")
    type_into(fresh, "upstream_media_name_input", "YPD"); type_into(fresh, "upstream_media_c0_name_input", "Glucose"); type_into(fresh, "upstream_media_c0_quantity_input", "20")
    click(fresh, "upstream_media_save_btn")
    assert has(fresh, "upstream_media_error_banner", 10) and "lot number" in find(fresh, "upstream_media_error_banner").text.lower()
    type_into(fresh, "upstream_media_c0_lot_input", "LOT-UI-1"); click(fresh, "upstream_media_save_btn")
    assert wait(fresh, 30).until(lambda d: "LOT-UI-1" in find(d, "batch_upstream_media_card").text)


@pytest.mark.parametrize("role", ["qc", "engineer"])
def test_only_the_operator_records_upstream_data(fresh, role):
    b = _api_create()
    _open(fresh, b["id"], role, "process")
    assert has(fresh, "batch_upstream_checklist", 20) and absent(fresh, "batch_upstream_sterilisation_edit_btn", 1.5)


def test_upstream_records_are_locked_once_the_batch_runs(fresh):
    b = _api_create(); start_batch(b["id"])
    _open(fresh, b["id"], "operator", "process")
    assert has(fresh, "batch_upstream_locked_text", 20) and absent(fresh, "batch_upstream_media_edit_btn", 1.5)


def test_downstream_cascade_and_step_recording(fresh):
    b = _downstream_batch()
    _open(fresh, b["id"], "operator", "downstream")
    assert has(fresh, "batch_downstream_cascade_card", 30) and "not available yet" in find(fresh, "batch_downstream_overall_text").text
    click(fresh, "batch_downstream_harvest_record_btn")
    assert float(find(fresh, "downstream_harvest_input_g_input").get_attribute("value")) == 50.0       # 10 g/L x 5 L, taken from the samples
    type_into(fresh, "downstream_harvest_output_g_input", "60"); click(fresh, "downstream_harvest_save_btn")
    assert has(fresh, "downstream_harvest_error_banner", 10) and "larger than the input" in find(fresh, "downstream_harvest_error_banner").text
    type_into(fresh, "downstream_harvest_output_g_input", "45"); click(fresh, "downstream_harvest_save_btn")
    assert wait(fresh, 30).until(lambda d: "90 % yield" in find(d, "batch_downstream_harvest_chip").text)
    assert "not available yet" in find(fresh, "batch_downstream_overall_text").text            # only one of four steps


def test_viewer_roles_cannot_record_downstream_steps(fresh):
    b = _downstream_batch()
    _open(fresh, b["id"], "qc", "downstream")
    assert has(fresh, "batch_downstream_cascade_card", 30) and absent(fresh, "batch_downstream_harvest_record_btn", 1.5)


def test_qc_enters_product_qc_and_release_stays_blocked(fresh):
    b = _downstream_batch()
    _open(fresh, b["id"], "qc", "downstream")
    assert has(fresh, "batch_downstream_blocker_0_text", 30)
    assert not find(fresh, "batch_detail_release_btn").is_enabled()
    click(fresh, "batch_downstream_product_qc_btn")
    type_into(fresh, "downstream_product_qc_purity_pct_input", "101"); type_into(fresh, "downstream_product_qc_potency_value_input", "1200")
    click(fresh, "downstream_product_qc_save_btn")
    assert has(fresh, "downstream_product_qc_error_banner", 10) and "between 0 and 100" in find(fresh, "downstream_product_qc_error_banner").text
    type_into(fresh, "downstream_product_qc_purity_pct_input", "98.5"); click(fresh, "downstream_product_qc_save_btn")
    _saved(fresh, "batch_downstream_purity_text", "98.5", "downstream_product_qc_error_banner")
    assert not find(fresh, "batch_detail_release_btn").is_enabled()                           # steps and samples are still open


def test_operator_cannot_release(fresh):
    b = _downstream_batch()
    _open(fresh, b["id"], "operator", "downstream")
    assert has(fresh, "batch_downstream_release_card", 30) and absent(fresh, "batch_detail_release_btn", 1.5)


def test_qc_rejects_a_sample_with_a_reason(fresh):
    b = _api_create(); start_batch(b["id"])
    assert api("POST", f"api/batches/{b['id']}/samples/", "qc", json={"time_h": 2, "biomass_g_l": 3}).status_code == 201
    _open(fresh, b["id"], "qc", "process")
    click(fresh, "batch_detail_sample_0_reject_btn")
    click(fresh, "batch_detail_reject_save_btn")
    assert has(fresh, "batch_detail_reject_error_banner", 10)                                  # a reason is required
    type_into(fresh, "batch_detail_reject_reason_input", "Contaminated plate"); click(fresh, "batch_detail_reject_save_btn")
    _saved(fresh, "batch_detail_sample_0_rejected_badge", "Contaminated plate", "batch_detail_reject_error_banner")
    assert absent(fresh, "batch_detail_sample_0_verify_btn", 1.5)


def test_operator_has_no_reject_button(fresh):
    b = _api_create(); start_batch(b["id"])
    assert api("POST", f"api/batches/{b['id']}/samples/", "qc", json={"time_h": 2, "biomass_g_l": 3}).status_code == 201
    _open(fresh, b["id"], "operator", "process")
    assert has(fresh, "batch_detail_samples_table", 20) and absent(fresh, "batch_detail_sample_0_reject_btn", 1.5)


def test_traceability_chain_and_cell_bank_dialog(fresh):
    b = _api_create(); start_batch(b["id"])
    _open(fresh, b["id"], "qc", "downstream")
    for n in ["product", "downstream", "batch", "seed", "media", "strain"]:
        assert has(fresh, f"batch_trace_{n}_node", 20), n
    assert "draft" in find(fresh, "batch_report_state_text").text
    click(fresh, "batch_trace_strain_node"); assert has(fresh, "batch_trace_bank_dialog", 10)
    assert "MCB-AUTO-01" in find(fresh, "batch_trace_bank_dialog").text


def test_report_section_is_hidden_without_report_permission(fresh):
    """The old Report tab is gone: its content is a section of Downstream, shown only to roles that may generate reports."""
    b = _api_create()
    _open(fresh, b["id"], "operator", "downstream")
    assert absent(fresh, "batch_tab_report", 1.5)
    assert has(fresh, "batch_downstream_cascade_card", 30)
    assert absent(fresh, "batch_report_section_title_text", 1.5) and absent(fresh, "batch_trace_title_text", 1.5)


def test_analysis_tab_is_filled_from_the_batch(fresh):
    b = _api_create(current_temperature=31.5, target_temperature=31.5, current_ph=5.2, target_ph=5.2, dissolved_oxygen=48)
    _open(fresh, b["id"], "engineer", "analysis")
    assert has(fresh, "analysis_ml_btn", 20) and has(fresh, "afie_evaluate_btn", 20) and has(fresh, "twin_run_btn", 20)
    assert wait(fresh, 20).until(lambda d: find(d, "afie_current_temp_input").get_attribute("value") == "31.5")
    assert find(fresh, "afie_organism_input").get_attribute("value") == "Saccharomyces cerevisiae"
    assert wait(fresh, 30).until(lambda d: Select_value(d, "twin_batch_dropdown") == str(b["id"]))     # the simulator is pointed at this batch


def Select_value(d, tid):
    return d.execute_script("return arguments[0].value", find(d, tid))


@pytest.mark.parametrize("role", ["operator", "qc"])
def test_roles_without_simulator_or_ai_have_no_analysis_tab(fresh, role):
    b = _api_create()
    go(fresh, f"batches/{b['id']}", role); assert has(fresh, "batch_detail_code_text", 40)
    assert absent(fresh, "batch_tab_analysis", 1.5)


def test_home_lists_the_operators_tasks(fresh):
    b = _api_create()
    go(fresh, "dashboard", "operator"); assert has(fresh, "home_tasks_title_text", 40)
    # Home shows only the five most urgent tasks; a freshly planned batch is the least urgent kind, so look for it in the full list
    go(fresh, "tasks", "operator"); assert has(fresh, "tasks_title_text", 40)
    assert wait(fresh, 30).until(lambda d: any(b["batch_code"] in e.text for e in d.find_elements(By.CSS_SELECTOR, '[data-testid^="tasks_item_"]')))



# ---- a finished batch is a frozen record; reopening asks for a reason and is recorded ----------------------------
def _completed_batch():
    b = _api_create(); start_batch(b["id"])
    _patch(b["id"], "engineer", "completed")
    return b


@pytest.mark.parametrize("role", ["engineer", "operator", "qc", "admin"])
def test_a_completed_batch_is_shown_as_a_frozen_record_for_every_role(fresh, role):
    b = _completed_batch()
    go(fresh, f"batches/{b['id']}", role); assert has(fresh, "batch_detail_code_text", 40)
    assert has(fresh, "overview_frozen_record_text", 30) and "read-only" in find(fresh, "overview_frozen_record_text").text
    assert "Process record" in find(fresh, "batch_tab_process").text
    click(fresh, "batch_tab_process"); assert has(fresh, "process_frozen_record_text", 30)
    click(fresh, "batch_tab_overview"); assert has(fresh, "overview_frozen_record_text", 30)
    # only the role with the reopen permission is offered the button (the server enforces it as well)
    assert (has(fresh, "batch_detail_reopen_btn", 10) if role == "admin" else absent(fresh, "batch_detail_reopen_btn", 1.5)), role


def test_reopening_asks_what_will_happen_and_for_a_reason_then_shows_who_when_and_why(fresh):
    b = _completed_batch()
    go(fresh, f"batches/{b['id']}", "admin"); assert has(fresh, "batch_detail_reopen_btn", 40)
    click(fresh, "batch_detail_reopen_btn"); assert has(fresh, "batch_detail_reopen_dialog", 10)
    text = find(fresh, "batch_detail_reopen_text").text
    assert "Running" in text and "unfreeze" in text and "recorded" in text
    click(fresh, "batch_detail_reopen_confirm_btn")                       # no reason: refused, still Completed
    assert has(fresh, "batch_detail_reopen_error_text", 5) and find(fresh, "batch_detail_reopen_error_text").text
    assert api("GET", f"api/batches/{b['id']}/", "admin").json()["status"] == "completed"
    find(fresh, "batch_detail_reopen_reason_input").send_keys("Wrong end time was entered")
    click(fresh, "batch_detail_reopen_confirm_btn")
    assert wait(fresh, 30).until(lambda d: "running" in find(d, "batch_detail_status_text").text.lower())
    assert has(fresh, "batch_reopened_text", 20)
    line = find(fresh, "batch_reopened_text").text
    assert "Wrong end time was entered" in line and "Reopened by" in line


@pytest.mark.parametrize("role", ["engineer", "operator", "qc", "admin"])
def test_the_check_data_warning_names_the_samples_and_links_to_them(fresh, role):
    r = api("GET", "api/batches/?search=FERM-2026-003", "admin").json()["results"]
    flagged = next(b for b in r if b["batch_code"] == "FERM-2026-003")
    go(fresh, f"batches/{flagged['id']}", role); assert has(fresh, "batch_detail_check_data_text", 40)
    text = find(fresh, "batch_detail_check_data_text").text
    assert "t = " in text and "product" in text and "substrate" in text and "check the data in those two samples" in text, text
    click(fresh, "batch_detail_check_data_link_btn")                       # straight to the samples it names, in Process
    assert has(fresh, "batch_tab_process_panel", 30)
    assert wait(fresh, 20).until(lambda d: len(d.find_elements(By.CSS_SELECTOR, "tr[data-focus]")) >= 1)
