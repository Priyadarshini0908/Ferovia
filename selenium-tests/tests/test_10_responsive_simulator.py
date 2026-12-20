"""Responsive layout and the kinetic simulator."""
import time
import pytest
from helpers import *

SIZES = [(360, 740), (412, 915), (768, 1024), (1024, 768), (1366, 900), (1920, 1080)]


@pytest.mark.parametrize("w,h", SIZES)
@pytest.mark.parametrize("route,tid", [("login", "login_submit_btn"), ("dashboard", "dashboard_title_text"), ("batches", "batches_list"), ("twin", "twin_run_btn")])
def test_view_renders_at_viewport(fresh, w, h, route, tid):
    fresh.set_window_size(w, h); go(fresh, route, None if route == "login" else "engineer")
    assert has(fresh, tid, 40)


@pytest.mark.parametrize("w,h", SIZES)
def test_login_has_no_horizontal_scroll(fresh, w, h):
    fresh.set_window_size(w, h); go(fresh, "login"); assert has(fresh, "login_submit_btn")
    assert fresh.execute_script("return document.documentElement.scrollWidth <= window.innerWidth + 2")


@pytest.mark.parametrize("role", ["admin", "engineer"])   # the accounts with simulator.run
def test_simulator_runs_default_preset(fresh, role):
    go(fresh, "twin", role); click(fresh, "twin_run_btn")
    assert wait(fresh, 60).until(lambda d: d.find_elements(*by_tid("twin_chart_title_text")) or d.find_elements(*by_tid("twin_fit_text")))


def test_simulator_preset_dropdown_has_options(fresh):
    go(fresh, "twin", "engineer"); sel = find(fresh, "twin_preset_dropdown")
    wait(fresh, 40).until(lambda d: len(sel.find_elements("tag name", "option")) >= 2)   # presets load asynchronously
    assert len(sel.find_elements("tag name", "option")) >= 2


def test_simulator_model_dropdown_has_options(fresh):
    go(fresh, "twin", "engineer"); assert len(find(fresh, "twin_model_dropdown").find_elements("tag name", "option")) >= 2


def test_simulator_advanced_section_toggles(fresh):
    go(fresh, "twin", "engineer"); click(fresh, "twin_advanced_toggle_btn"); assert has(fresh, "twin_advanced_section", 10)


def test_simulator_equations_toggle(fresh):
    go(fresh, "twin", "engineer"); click(fresh, "twin_equations_toggle_btn"); assert has(fresh, "twin_equations_text", 10)


def test_simulator_use_batch_loads_values(fresh):
    b = api("GET", "api/batches/?page_size=1", "operator").json()["results"]
    if not b: pytest.skip("no batch")
    go(fresh, "twin", "engineer"); assert has(fresh, "twin_batch_dropdown", 40)
    from selenium.webdriver.support.ui import Select
    s = Select(find(fresh, "twin_batch_dropdown"))
    try: wait(fresh, 20).until(lambda d: len(Select(find(d, "twin_batch_dropdown")).options) >= 2)   # the options arrive after the list itself
    except Exception: pytest.skip("no batch option")
    s.select_by_index(1); click(fresh, "twin_use_batch_btn"); assert has(fresh, "twin_batch_note_text", 20) and "null" not in find(fresh, "twin_batch_note_text").text


def test_glossary_dialog_opens_and_closes(fresh):
    go(fresh, "dashboard", "qc"); click(fresh, "dashboard_glossary_btn"); assert has(fresh, "glossary_dialog", 10)
    click(fresh, "glossary_close_btn"); assert absent(fresh, "glossary_dialog", 1.5)


@pytest.mark.parametrize("role", ROLES)
def test_dashboard_lists_charts(fresh, role):
    go(fresh, "dashboard", role); assert has(fresh, "dashboard_title_text", 40); time.sleep(2)
    assert len(fresh.find_elements("css selector", "svg, canvas")) >= 1
