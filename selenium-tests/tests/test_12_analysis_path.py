"""The Kinetic Simulator, AFIE, AI advice and ML prediction now live in the Analysis tab of a batch.
Path: Home > Batches > open a batch > Analysis. These tests walk that path and RUN each tool (they replace the old nav-tab tests)."""
import pytest
from helpers import *
from selenium.webdriver.common.by import By
from test_07_batch_crud_forms import PFX, _api_create, _running_batch, clean_after  # noqa: F401 (shared cleanup fixture)

CAN_ANALYSE = ["admin", "engineer"]
SAMPLES = [(0, 0.2, 20, 0), (6, 1.0, 14, 0.5), (12, 3.0, 6, 3.0), (24, 4.0, 1, 7)]


def _batch_with_samples():
    b = _running_batch()
    for t, x, s, p in SAMPLES:
        assert api("POST", f"api/batches/{b['id']}/samples/", "qc", json={"time_h": t, "biomass_g_l": x, "substrate_g_l": s, "product_g_l": p}).status_code == 201
    return b


def _walk_to_analysis(d, role, batch_id):
    """Home > Batches > the batch > Analysis, the way a person gets there."""
    go(d, "dashboard", role); click(d, "nav_batches_tab"); assert has(d, "batches_title_text", 30)
    d.execute_script("location.hash = arguments[0]", f"#/batches/{batch_id}")
    assert has(d, "batch_detail_code_text", 40)
    click(d, "batch_tab_analysis"); assert has(d, "batch_tab_analysis_panel", 30)


@pytest.mark.parametrize("role", CAN_ANALYSE)
def test_path_home_batches_batch_analysis_shows_every_tool(fresh, role):
    b = _api_create()
    _walk_to_analysis(fresh, role, b["id"])
    for tid in ["analysis_ml_btn", "afie_evaluate_btn", "afie_ai_btn", "twin_run_btn", "twin_preset_dropdown", "twin_batch_dropdown"]:
        assert has(fresh, tid, 20), tid
    assert absent(fresh, "nav_digital_twin_tab", 1.0) and absent(fresh, "nav_afie_tab", 1.0)    # no separate tabs any more


@pytest.mark.parametrize("role", CAN_ANALYSE)
def test_afie_runs_from_the_analysis_tab_with_the_batch_values(fresh, role):
    b = _api_create(current_temperature=31.5, target_temperature=31.5, current_ph=5.2, target_ph=5.2, dissolved_oxygen=48)
    _walk_to_analysis(fresh, role, b["id"])
    assert wait(fresh, 20).until(lambda d: find(d, "afie_current_temp_input").get_attribute("value") == "31.5")
    click(fresh, "afie_evaluate_btn")
    assert has(fresh, "afie_overall_text", 40) and "Overall:" in find(fresh, "afie_overall_text").text
    assert "NaN" not in text(fresh)


@pytest.mark.parametrize("role", CAN_ANALYSE)
def test_ai_recommendation_runs_from_the_analysis_tab(fresh, role):
    b = _api_create()
    _walk_to_analysis(fresh, role, b["id"])
    click(fresh, "afie_ai_btn")
    assert has(fresh, "afie_ai_source_text", 60) and find(fresh, "afie_ai_source_text").text.startswith("Source:")
    assert has(fresh, "afie_ai_summary_text", 10)


@pytest.mark.parametrize("role", CAN_ANALYSE)
def test_simulator_runs_from_the_analysis_tab_for_this_batch(fresh, role):
    b = _batch_with_samples()
    _walk_to_analysis(fresh, role, b["id"])
    assert wait(fresh, 30).until(lambda d: d.execute_script("return arguments[0].value", find(d, "twin_batch_dropdown")) == str(b["id"]))
    click(fresh, "twin_run_btn")
    assert wait(fresh, 60).until(lambda d: d.find_elements(*by_tid("twin_chart_title_text")))
    assert has(fresh, "twin_final_x_card", 10) and "NaN" not in text(fresh)
    # the batch's own samples are drawn over the curves
    assert fresh.execute_script("return document.querySelectorAll('[data-testid=\"twin_chart\"] circle.measured, svg circle.measured').length") > 0


@pytest.mark.parametrize("role", CAN_ANALYSE)
def test_ml_prediction_runs_from_the_analysis_tab(fresh, role):
    b = _batch_with_samples()
    _walk_to_analysis(fresh, role, b["id"])
    click(fresh, "analysis_ml_btn")
    assert has(fresh, "analysis_ml_titre_text", 60) and "g/L" in find(fresh, "analysis_ml_titre_text").text
    assert has(fresh, "analysis_ml_yps_text", 5)


@pytest.mark.parametrize("role", ["operator", "qc"])
def test_roles_without_simulator_or_ai_permission_do_not_get_the_analysis_tab(fresh, role):
    b = _api_create()
    go(fresh, f"batches/{b['id']}", role); assert has(fresh, "batch_detail_code_text", 40)
    assert absent(fresh, "batch_tab_analysis", 1.5)


def test_the_simulator_still_works_by_direct_link_too(fresh):
    go(fresh, "twin", "engineer"); click(fresh, "twin_run_btn")
    assert wait(fresh, 60).until(lambda d: d.find_elements(*by_tid("twin_chart_title_text")) or d.find_elements(*by_tid("twin_fit_text")))
