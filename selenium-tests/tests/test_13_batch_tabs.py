"""The batch page has four tabs in the order the batch record is made: Overview, Process, Analysis, Downstream.
Process holds upstream preparation, readings and samples as sections of one page; the report and traceability are a section of Downstream.
Nothing was removed and the permission gates did not change."""
import pytest
from helpers import *
from selenium.webdriver.common.by import By
from test_07_batch_crud_forms import PFX, _api_create, clean_after  # noqa: F401 (shared cleanup fixture)

SIZES = [("320x568", 320, 568), ("360x740", 360, 740), ("landscape 740x360", 740, 360), ("305x568, a 320 screen with a classic scrollbar", 305, 568)]
OLD_TABS = ["batch_tab_upstream", "batch_tab_readings", "batch_tab_samples", "batch_tab_report"]


def _open(d, role, tab=None):
    b = _api_create()
    go(d, f"batches/{b['id']}", role); assert has(d, "batch_detail_code_text", 40)
    if tab:
        click(d, f"batch_tab_{tab}"); assert has(d, f"batch_tab_{tab}_panel", 30)
    return b


def _tab_labels(d):
    return [e.text.strip() for e in find(d, "batch_detail_tabs").find_elements(By.CSS_SELECTOR, "[role=tab]")]


def test_admin_sees_exactly_four_tabs_in_time_order(fresh):
    _open(fresh, "admin")
    assert _tab_labels(fresh) == ["Overview", "Process", "Analysis", "Downstream"]
    for tid in OLD_TABS:
        assert absent(fresh, tid, 0.5), tid


@pytest.mark.parametrize("role,labels", [("operator", ["Overview", "Process", "Downstream"]), ("qc", ["Overview", "Process", "Downstream"]),
                                         ("engineer", ["Overview", "Process", "Analysis", "Downstream"])])
def test_the_analysis_tab_keeps_its_permission(fresh, role, labels):
    _open(fresh, role)
    assert _tab_labels(fresh) == labels


@pytest.mark.parametrize("name,w,h", SIZES)
def test_the_four_tabs_and_the_process_page_do_not_overflow(fresh, name, w, h):
    _open(fresh, "admin", "process")
    fresh.set_window_size(w, h + 120); time.sleep(0.8)   # the window frame takes some of the height
    emulated = w < 500
    try:
        if emulated:   # a desktop Chrome window will not go this narrow: emulate the viewport, as a phone is (also with a classic 15 px scrollbar)
            fresh.execute_cdp_cmd("Emulation.setDeviceMetricsOverride", {"width": w, "height": h, "deviceScaleFactor": 1, "mobile": False}); time.sleep(0.8)
        over = fresh.execute_script("const tabs=document.querySelector('[data-testid=batch_detail_tabs]');"
                                    "return {page: document.documentElement.scrollWidth - window.innerWidth, tabs: tabs ? tabs.scrollWidth - tabs.clientWidth : 0}")
        assert over["page"] <= 1, f"the page scrolls sideways at {name}: {over}"
        assert over["tabs"] <= 1, f"the tab row scrolls sideways at {name}: {over}"
        for tid in ("process_jump_upstream", "process_jump_readings", "process_jump_samples"):
            assert has(fresh, tid, 10), tid
    finally:
        if emulated:   # the browser session is shared: leave no emulated viewport behind for the next test
            fresh.execute_cdp_cmd("Emulation.clearDeviceMetricsOverride", {})


def test_process_shows_upstream_then_readings_then_samples_each_with_a_header_and_state(fresh):
    _open(fresh, "admin", "process")
    tops = []
    for key in ("upstream", "readings", "samples"):
        assert has(fresh, f"process_{key}_header", 20) and has(fresh, f"process_{key}_state_text", 5), key
        tops.append(fresh.execute_script("return arguments[0].getBoundingClientRect().top + window.scrollY", find(fresh, f"process_{key}_header")))
    assert tops[0] < tops[1] < tops[2], f"sections out of time order: {tops}"


def test_every_process_section_has_its_own_empty_state_on_a_new_batch(fresh):
    _open(fresh, "admin", "process")
    assert has(fresh, "process_readings_empty_text", 20)
    assert has(fresh, "batch_detail_samples_empty_text", 20)
    assert "No readings yet" in find(fresh, "process_readings_state_text").text
    assert "No samples yet" in find(fresh, "process_samples_state_text").text
    assert "Checklist incomplete" in find(fresh, "process_upstream_state_text").text


def test_a_jump_button_brings_its_section_into_view(fresh):
    _open(fresh, "admin", "process")
    click(fresh, "process_jump_samples"); time.sleep(1.2)
    top = fresh.execute_script("return arguments[0].getBoundingClientRect().top", find(fresh, "process_samples_header"))
    assert 0 <= top < 400, f"the Samples header is at y={top} after the jump"
    click(fresh, "process_jump_upstream"); time.sleep(1.2)
    top = fresh.execute_script("return arguments[0].getBoundingClientRect().top", find(fresh, "process_upstream_header"))
    assert 0 <= top < 400, f"the Upstream header is at y={top} after jumping back"


@pytest.mark.parametrize("role,may", [("admin", True), ("engineer", True), ("qc", True), ("operator", False)])
def test_report_and_traceability_are_a_downstream_section_for_the_same_roles_as_before(fresh, role, may):
    _open(fresh, role, "downstream")
    assert has(fresh, "batch_report_section_title_text", 15) == may
    assert has(fresh, "batch_trace_title_text", 5) == may
    assert has(fresh, "batch_detail_report_btn", 5) == may


def test_the_old_tab_ids_do_not_exist_but_every_feature_is_still_reachable(fresh):
    """Upstream form, reading form, sample form, simulator, downstream steps, report: all found through the four tabs."""
    _open(fresh, "admin", "process")
    for tid in ("batch_upstream_checklist", "batch_detail_reading_form", "batch_detail_sample_form"):
        assert has(fresh, tid, 20), tid
    click(fresh, "batch_tab_analysis"); assert has(fresh, "twin_run_btn", 30) and has(fresh, "afie_evaluate_btn", 10)
    click(fresh, "batch_tab_downstream"); assert has(fresh, "batch_report_section_title_text", 20)
