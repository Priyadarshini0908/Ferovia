"""Create / edit / search / delete batches and form validation through the real UI (test data prefix SELTEST-, removed afterwards)."""
import os, time, uuid
import pytest
from helpers import *
from selenium.webdriver.common.by import By
from selenium.webdriver.common.keys import Keys

# one prefix per parallel worker: a worker's cleanup must never delete batches another worker is using
PFX = f"SELTEST-{os.environ.get('PYTEST_XDIST_WORKER', 'gw0')}-"


def _cleanup():
    r = api("GET", "api/batches/?search=" + PFX + "&page_size=100", "admin")
    if r.status_code == 200:
        for b in r.json().get("results", []):
            if b["batch_code"].startswith(PFX): api("DELETE", f"api/batches/{b['id']}/", "admin")


@pytest.fixture(scope="module", autouse=True)
def clean_after():
    yield
    try: _cleanup()
    except Exception: pass


def _fill_required(d, code, name="Selenium batch", organism="Saccharomyces cerevisiae"):
    type_into(d, "batch_form_code_input", code); type_into(d, "batch_form_name_input", name); type_into(d, "batch_form_organism_input", organism); type_into(d, "batch_form_substrate_name_input", "glucose")


def _api_create(role="engineer", **kw):
    body = {"batch_code": PFX + uuid.uuid4().hex[:8], "name": "Selenium API batch", "organism": "Saccharomyces cerevisiae", "status": "planned",
            "volume_liters": 5, "current_temperature": 30, "target_temperature": 30, "current_ph": 5, "target_ph": 5, "dissolved_oxygen": 40,
            "substrate_concentration": 20, "biomass_concentration": 1, "product_yield": 0, "s0_g_l": 20, "x0_g_l": 0.2}; body.update(kw)
    r = api("POST", "api/batches/", role, json=body)
    assert r.status_code == 201, r.text
    return r.json()


def _running_batch(role="engineer", **kw):
    """A batch that has been started the proper way (upstream checklist, then Running): readings and lab samples can only be added to a running batch."""
    b = _api_create(role, **kw)
    start_batch(b["id"])
    return b


@pytest.mark.critical
@pytest.mark.parametrize("role", ["admin", "engineer"])
def test_create_batch_via_ui(fresh, role):
    go(fresh, "batches/new", role); assert has(fresh, "batch_form_title_text", 40)
    code = PFX + uuid.uuid4().hex[:8]; _fill_required(fresh, code); click(fresh, "batch_form_save_btn")
    ok = has(fresh, "batch_detail_code_text", 60)
    err = fresh.find_elements(*by_tid("batch_form_error_banner"))
    assert ok and code in find(fresh, "batch_detail_code_text").text, (err[0].text if err else "no banner")


@pytest.mark.parametrize("missing", ["code", "name", "organism"])
def test_form_requires_core_fields(fresh, missing):
    go(fresh, "batches/new", "engineer"); assert has(fresh, "batch_form_title_text", 40)
    vals = {"code": PFX + "X", "name": "n", "organism": "o"}; vals[missing] = ""
    for k, tid in (("code", "batch_form_code_input"), ("name", "batch_form_name_input"), ("organism", "batch_form_organism_input")): type_into(fresh, tid, vals[k])
    click(fresh, "batch_form_save_btn"); assert has(fresh, "batch_form_error_banner", 10)


NUM_IDS = ["batch_form_volume_input", "batch_form_temp_input", "batch_form_ph_input", "batch_form_do_input"]


@pytest.mark.parametrize("bad", ["abc", "-5", "999999", ""])
@pytest.mark.parametrize("field", ["s0", "x0"])
def test_science_fields_reject_bad_numbers(fresh, field, bad):
    go(fresh, "batches/new", "engineer"); assert has(fresh, "batch_form_title_text", 40)
    _fill_required(fresh, PFX + "BAD")
    ids = [e.get_attribute("data-testid") for e in fresh.find_elements(By.CSS_SELECTOR, "input[data-testid]")]
    tid = next((i for i in ids if field in i.lower() and "input" in i), None)
    assert tid, f"no input for {field}"
    type_into(fresh, tid, bad); click(fresh, "batch_form_save_btn"); assert has(fresh, "batch_form_error_banner", 10)


def test_blank_substrate_name_saves_with_the_default(fresh):
    """The substrate name is optional: left blank, the batch is saved and the server records its default, Glucose."""
    go(fresh, "batches/new", "engineer"); assert has(fresh, "batch_form_title_text", 40)
    code = PFX + uuid.uuid4().hex[:8]
    type_into(fresh, "batch_form_code_input", code); type_into(fresh, "batch_form_name_input", "n"); type_into(fresh, "batch_form_organism_input", "o")
    click(fresh, "batch_form_save_btn"); assert has(fresh, "batch_detail_code_text", 60)
    found = api("GET", "api/batches/?search=" + code, "engineer").json()["results"]
    assert [b["substrate_name"] for b in found] == ["Glucose"]


def test_organism_preset_fills_setpoints(fresh):
    go(fresh, "batches/new", "engineer"); assert has(fresh, "batch_form_organism_dropdown", 40)
    from selenium.webdriver.support.ui import Select
    sel = Select(find(fresh, "batch_form_organism_dropdown"))
    if len(sel.options) < 2: pytest.skip("no organism presets")
    sel.select_by_index(1); time.sleep(0.5)
    assert find(fresh, "batch_form_organism_input").get_attribute("value") and find(fresh, "batch_form_ranges_text").text


def test_preset_dropdown_lists_multiple_organisms(fresh):
    go(fresh, "batches/new", "engineer"); assert has(fresh, "batch_form_organism_dropdown", 40)
    assert len(find(fresh, "batch_form_organism_dropdown").find_elements(By.TAG_NAME, "option")) >= 3


def test_cancel_returns_to_list(fresh):
    go(fresh, "batches", "engineer"); click(fresh, "batches_add_btn"); assert has(fresh, "batch_form_cancel_btn", 30)
    click(fresh, "batch_form_cancel_btn"); assert has(fresh, "batches_title_text", 30)


@pytest.mark.critical
def test_edit_batch_via_ui(fresh):
    b = _api_create()
    go(fresh, f"batches/{b['id']}/edit", "engineer"); assert has(fresh, "batch_form_name_input", 40)
    type_into(fresh, "batch_form_name_input", "Edited by selenium"); click(fresh, "batch_form_save_btn")
    assert has(fresh, "batch_detail_name_text", 40) and "Edited by selenium" in find(fresh, "batch_detail_name_text").text
    assert api("GET", f"api/batches/{b['id']}/", "qc").json()["name"] == "Edited by selenium"


def test_search_finds_created_batch(fresh):
    b = _api_create()
    go(fresh, "batches", "operator"); type_into(fresh, "batches_search_input", b["batch_code"])
    assert wait(fresh, 40).until(lambda d: b["batch_code"] in text(d))


def test_search_no_match_shows_empty_list(fresh):
    go(fresh, "batches", "operator"); assert has(fresh, "batches_list", 40)
    type_into(fresh, "batches_search_input", "ZZZ-no-such-batch-" + uuid.uuid4().hex + Keys.ENTER)   # the web list searches on Enter
    assert has(fresh, "batches_empty_text", 30)


@pytest.mark.parametrize("q", ["'; DROP TABLE batches;--", "<script>alert(1)</script>", "%", "😀"])
def test_search_special_input_does_not_break_page(fresh, q):
    go(fresh, "batches", "operator"); type_into(fresh, "batches_search_input", q); time.sleep(1.5)
    assert has(fresh, "batches_title_text", 5) and "<script>" not in fresh.page_source.replace("&lt;script&gt;", "")


def test_filter_panel_toggles(fresh):
    go(fresh, "batches", "operator"); click(fresh, "batches_filter_toggle_btn"); assert has(fresh, "batches_date_from_input", 10)


def test_clear_filters_button(fresh):
    go(fresh, "batches", "operator"); click(fresh, "batches_filter_toggle_btn"); assert has(fresh, "batches_clear_filters_btn", 10)


def test_pagination_controls_enabled_state(fresh):
    go(fresh, "batches", "qc"); assert has(fresh, "batches_prev_btn", 40) and not find(fresh, "batches_prev_btn").is_enabled()


@pytest.mark.critical
def test_delete_batch_via_ui(fresh):
    b = _api_create("admin")
    go(fresh, f"batches/{b['id']}", "admin"); click(fresh, "batch_detail_delete_btn"); assert has(fresh, "batch_detail_delete_dialog", 10)
    click(fresh, "batch_detail_delete_confirm_btn"); assert has(fresh, "batches_title_text", 40)
    assert api("GET", f"api/batches/{b['id']}/", "admin").status_code == 404


def test_delete_cancel_keeps_batch(fresh):
    b = _api_create("admin")
    go(fresh, f"batches/{b['id']}", "admin"); click(fresh, "batch_detail_delete_btn"); click(fresh, "batch_detail_delete_cancel_btn")
    assert api("GET", f"api/batches/{b['id']}/", "admin").status_code == 200


def test_detail_shows_created_data_with_units(fresh):
    b = _api_create()
    go(fresh, f"batches/{b['id']}", "operator"); assert has(fresh, "batch_detail_science_text", 40)
    t = find(fresh, "batch_detail_science_text").text; assert "S0" in t and "g/L" in t and "null" not in t


def test_detail_unknown_batch_shows_error_not_blank(fresh):
    go(fresh, "batches/99999999", "operator"); time.sleep(3); assert text(fresh).strip() and "undefined" not in text(fresh)


def test_duplicate_batch_code_rejected_by_api():
    b = _api_create()
    r = api("POST", "api/batches/", "engineer", json={"batch_code": b["batch_code"], "name": "dup", "organism": "x", "volume_liters": 1})
    assert r.status_code == 400


@pytest.mark.parametrize("field,value", [("volume_liters", -1), ("current_ph", 99), ("target_temperature", 500), ("dissolved_oxygen", 500)])
def test_api_rejects_out_of_range_values(field, value):
    body = {"batch_code": PFX + uuid.uuid4().hex[:8], "name": "bad", "organism": "x", "volume_liters": 5, "current_temperature": 30, "target_temperature": 30,
            "current_ph": 5, "target_ph": 5, "dissolved_oxygen": 40, "substrate_concentration": 1, "biomass_concentration": 1, "product_yield": 0}
    body[field] = value
    assert api("POST", "api/batches/", "engineer", json=body).status_code == 400


# ---- the organism filter is a dropdown of the organisms that exist; an empty result names the filters and offers a way out ----
@pytest.mark.parametrize("role", ["engineer", "operator", "qc", "admin"])
def test_organism_filter_is_a_dropdown_and_an_empty_result_names_the_filters(fresh, role):
    from selenium.webdriver.support.ui import Select
    go(fresh, "batches", role); click(fresh, "batches_filter_toggle_btn"); assert has(fresh, "batches_organism_dropdown", 10)
    def options(d):
        return [o.text for o in Select(find(d, "batches_organism_dropdown")).options]
    assert wait(fresh, 20).until(lambda d: len(options(d)) > 1)           # filled from the organisms that exist
    opts = options(fresh); assert opts[0] == "All organisms" and "Saccharomyces cerevisiae" in opts
    Select(find(fresh, "batches_organism_dropdown")).select_by_visible_text("Saccharomyces cerevisiae")
    fresh.execute_script("[...document.querySelectorAll('button')].find(b => b.textContent.trim() === 'Apply').click()")
    assert has(fresh, "batches_count_text", 20)
    # a status that no such batch has: the message says which filters are on
    type_into(fresh, "batches_search_input", "zzzz-no-such-batch"); fresh.find_element(*by_tid("batches_search_input")).send_keys("\n")
    assert has(fresh, "batches_empty_text", 20)
    text = find(fresh, "batches_empty_text").text
    assert "zzzz-no-such-batch" in text and "organism Saccharomyces cerevisiae" in text, text
    click(fresh, "batches_empty_clear_btn")
    assert has(fresh, "batches_count_text", 20) and absent(fresh, "batches_empty_text", 3)


def test_preset_list_failure_is_said_not_hidden(fresh):
    """If the organism presets cannot be loaded the form must say so (it still works with a typed organism), not show a silent 'Custom' only."""
    fresh.execute_cdp_cmd("Network.enable", {})
    fresh.execute_cdp_cmd("Network.setBlockedURLs", {"urls": ["*api/organisms*"]})
    try:
        go(fresh, "batches/new", "engineer")
        assert has(fresh, "batch_form_presets_error_text", 40)
        assert "typed organism" in find(fresh, "batch_form_presets_error_text").text.lower() or "type the organism" in find(fresh, "batch_form_presets_error_text").text.lower()
        assert has(fresh, "batch_form_organism_input", 10)   # the typed field is still there
    finally:
        fresh.execute_cdp_cmd("Network.setBlockedURLs", {"urls": []})
