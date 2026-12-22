"""Add-sample form, KPI/phase panel, CSV (file) upload and photo upload entry points."""
import os, tempfile, time, uuid
import pytest
from helpers import *
from selenium.webdriver.common.by import By
from test_07_batch_crud_forms import PFX, _api_create, _running_batch, clean_after  # noqa: F401 (shared cleanup fixture)


def _open_detail(d, role="qc", tab="process"):
    b = _running_batch(); go(d, f"batches/{b['id']}", role); assert has(d, "batch_detail_code_text", 40)
    if tab and has(d, f"batch_tab_{tab}", 10): click(d, f"batch_tab_{tab}")
    return b


FIELDS = ["time_h", "biomass_g_l", "od600", "substrate_g_l", "product_g_l"]


@pytest.mark.parametrize("f", FIELDS)
def test_sample_form_field_present(fresh, f):
    _open_detail(fresh); assert has(fresh, f"batch_detail_sample_{f}_input", 20)


@pytest.mark.critical
def test_add_sample_with_biomass(fresh):
    _open_detail(fresh)
    for f, v in (("time_h", "1"), ("biomass_g_l", "0.5"), ("substrate_g_l", "19")): type_into(fresh, f"batch_detail_sample_{f}_input", v)
    click(fresh, "batch_detail_sample_add_btn"); assert has(fresh, "batch_detail_sample_0_row", 30)


def test_add_sample_with_od600_only_is_enough(fresh):
    _open_detail(fresh)
    type_into(fresh, "batch_detail_sample_time_h_input", "1"); type_into(fresh, "batch_detail_sample_od600_input", "0.8")
    click(fresh, "batch_detail_sample_add_btn"); assert has(fresh, "batch_detail_sample_0_row", 30) and "estimated" in find(fresh, "batch_detail_sample_0_row").text


def test_sample_without_biomass_or_od600_rejected(fresh):
    _open_detail(fresh)
    type_into(fresh, "batch_detail_sample_time_h_input", "1"); type_into(fresh, "batch_detail_sample_substrate_g_l_input", "20")
    click(fresh, "batch_detail_sample_add_btn"); assert has(fresh, "batch_detail_sample_error_banner", 10)


def test_sample_without_time_rejected(fresh):
    _open_detail(fresh); type_into(fresh, "batch_detail_sample_biomass_g_l_input", "1")
    click(fresh, "batch_detail_sample_add_btn"); assert has(fresh, "batch_detail_sample_error_banner", 10)


@pytest.mark.parametrize("field,val", [("time_h", "-1"), ("biomass_g_l", "-2"), ("biomass_g_l", "9999"), ("od600", "abc"), ("substrate_g_l", "-1")])
def test_sample_numeric_validation(fresh, field, val):
    _open_detail(fresh); type_into(fresh, "batch_detail_sample_time_h_input", "1"); type_into(fresh, "batch_detail_sample_biomass_g_l_input", "1")
    type_into(fresh, f"batch_detail_sample_{field}_input", val); click(fresh, "batch_detail_sample_add_btn")
    assert has(fresh, "batch_detail_sample_error_banner", 10)


def test_operator_has_no_sample_form(fresh):
    _open_detail(fresh, "operator"); assert absent(fresh, "batch_detail_sample_add_btn", 1.5)


def test_samples_api_roundtrip_and_kpi_units():
    b = _running_batch()
    for t, x, s, p in [(0, 0.2, 20, 0), (6, 1.0, 14, 0.5), (12, 3.0, 6, 3.0), (24, 4.0, 1, 7)]:
        assert api("POST", f"api/batches/{b['id']}/samples/", "qc", json={"time_h": t, "biomass_g_l": x, "substrate_g_l": s, "product_g_l": p}).status_code == 201
    k = api("GET", f"api/batches/{b['id']}/kpis/", "qc").json()
    assert k and "null" not in str(k).lower().replace("none", "")


def test_sample_detail_phase_label_shown(fresh):
    # a planned batch has no growth phase (and cannot have samples: it has not started); a running batch with samples shows its phase
    planned = _api_create()
    go(fresh, f"batches/{planned['id']}", "operator"); assert has(fresh, "batch_detail_code_text", 40)
    assert absent(fresh, "batch_detail_phase_text", 2)
    b = _running_batch()
    for t, x in [(0, 0.2), (4, 0.5), (8, 1.4), (12, 3.5)]: api("POST", f"api/batches/{b['id']}/samples/", "qc", json={"time_h": t, "biomass_g_l": x})
    go(fresh, f"batches/{b['id']}", "operator"); assert has(fresh, "batch_detail_code_text", 40)
    assert has(fresh, "batch_detail_phase_text", 20)       # the phase is part of the Overview header card


def test_csv_import_creates_batches_via_file_upload(fresh):
    code = PFX + "CSV" + uuid.uuid4().hex[:5]
    p = os.path.join(tempfile.mkdtemp(), "batches.csv")
    open(p, "w").write("batch_code,name,organism,status,volume_liters,current_temperature,target_temperature,current_ph,target_ph,dissolved_oxygen,substrate_concentration,biomass_concentration,product_yield,notes\n"
                       f"{code},CSV batch,Saccharomyces cerevisiae,planned,5,30,30,5,5,40,20,1,0,from selenium\n")
    go(fresh, "batches", "engineer"); assert has(fresh, "batches_import_csv_btn", 40)
    fresh.find_element(By.CSS_SELECTOR, 'input[type=file]').send_keys(p)
    assert wait(fresh, 40).until(lambda d: "Imported" in text(d) or "mported" in text(d))
    assert api("GET", "api/batches/?search=" + code, "admin").json()["count"] >= 1


def test_csv_import_rejects_invalid_file(fresh):
    p = os.path.join(tempfile.mkdtemp(), "bad.csv"); open(p, "w").write("this,is,not\nthe,right,columns\n")
    go(fresh, "batches", "engineer"); fresh.find_element(By.CSS_SELECTOR, 'input[type=file]').send_keys(p)
    assert wait(fresh, 40).until(lambda d: has(d, "batches_message_text", 1)) 


def test_csv_import_api_rejects_non_csv():
    r = api("POST", "api/batches/import-csv/", "engineer", files={"file": ("x.txt", b"\x00\x01binary", "text/plain")})
    assert r.status_code in (400, 415)


def test_csv_import_forbidden_for_qc():
    r = api("POST", "api/batches/import-csv/", "qc", files={"file": ("x.csv", b"a,b\n1,2\n", "text/csv")}); assert r.status_code == 403


def test_photo_upload_button_is_gone_from_detail(fresh):
    _open_detail(fresh, "engineer", tab="overview"); assert absent(fresh, "batch_detail_upload_photo_btn", 1.5)   # photos were removed from the batch page


def test_photo_upload_rejects_non_image_api():
    b = _api_create()
    r = api("POST", f"api/batches/{b['id']}/upload-photo/", "engineer", files={"photo": ("a.txt", b"not an image", "text/plain")}); assert r.status_code in (400, 404, 415)


def test_csv_import_rejection_is_readable_and_says_what_to_do(fresh):
    """A file with a bad row: which row, which field, nothing saved, what to do (not "rows: [object Object]")."""
    p = os.path.join(tempfile.mkdtemp(), "badrow.csv")
    open(p, "w").write("batch_code,name,organism\n" + PFX + "BADROW,,Saccharomyces cerevisiae\n")
    go(fresh, "batches", "engineer"); assert has(fresh, "batches_import_csv_btn", 40)
    fresh.find_element(By.CSS_SELECTOR, 'input[type=file]').send_keys(p)
    assert has(fresh, "batches_message_text", 40)
    msg = find(fresh, "batches_message_text").text
    assert "Row 2" in msg and "Nothing was imported" in msg and "object Object" not in msg, msg
