import pytest

from pages.screens import BatchDetailPage, BatchFormPage, BatchesPage, NavBar
from utils.tc import case, unique

M = "CRUD"


def _open_batches(app):
    NavBar(app).go("batches")
    return BatchesPage(app).wait_loaded()


@pytest.mark.tc(id="TC_CRUD_001", module=M, name="Batch list count equals backend count", priority="P0", critical=True,
                expected="UI count == API count")
def test_list_count(admin_app, api):
    page = _open_batches(admin_app)
    assert page.count() == api.list_batches()["count"]


@pytest.mark.tc(id="TC_CRUD_002", module=M, name="First row shows the newest batch", priority="P1",
                preconditions="New batch created through API", expected="First card code == created code")
def test_newest_first(admin_app, temp_batch):
    b = temp_batch()
    page = _open_batches(admin_app)
    assert page.item_codes()[0] == b["batch_code"]


@pytest.mark.tc(id="TC_CRUD_003", module=M, name="Process Engineer creates a batch through the UI", priority="P0", critical=True,
                steps="Add -> fill -> Save", test_data="unique code", expected="Batch exists in backend")
def test_create_ui(engineer_app, api):
    page = _open_batches(engineer_app)
    page.tap(page.ADD)
    form = BatchFormPage(engineer_app).wait_loaded()
    code = unique("UI")
    form.fill(code=code, name="UI Created", organism="Escherichia coli")
    form.save()
    page.wait_visible("batches_title_text")
    found = api.list_batches(search=code)
    assert found["count"] == 1 and found["results"][0]["name"] == "UI Created"
    api.delete_batch(found["results"][0]["id"])


@pytest.mark.tc(id="TC_CRUD_004", module=M, name="Admin creates a batch through the UI", priority="P0", critical=True,
                expected="Batch persisted")
def test_create_ui_admin(admin_app, api):
    page = _open_batches(admin_app)
    page.tap(page.ADD)
    form = BatchFormPage(admin_app).wait_loaded()
    code = unique("AD")
    form.fill(code=code, name="Admin Created", organism="Bacillus subtilis", volume=750)
    form.save()
    page.wait_visible("batches_title_text")
    res = api.list_batches(search=code)
    assert res["count"] == 1 and res["results"][0]["volume_liters"] == 750
    api.delete_batch(res["results"][0]["id"])


@pytest.mark.parametrize("status", [
    case(f"TC_CRUD_{n:03d}", M, f"Create batch with status '{s}' persists that status", s, priority="P1",
         test_data=f"status={s}", expected=f"API status == {s}")
    for n, s in ((5, "planned"), (8, "completed"), (9, "aborted"))
])
def test_create_with_status(admin_app, api, status):
    page = _open_batches(admin_app)
    page.tap(page.ADD)
    form = BatchFormPage(admin_app).wait_loaded()
    code = unique("ST")
    form.fill(code=code, name=f"Status {status}", organism="Yeast")
    form.set_status(status)
    form.save()
    page.wait_visible("batches_title_text")
    res = api.list_batches(search=code)
    assert res["count"] == 1 and res["results"][0]["status"] == status
    api.delete_batch(res["results"][0]["id"])


@pytest.mark.parametrize("status", [
    case(f"TC_CRUD_{n:03d}", M, f"Creating a batch as '{s}' is refused: it must be started through the lifecycle", s, priority="P1",
         test_data=f"status={s}", expected="no batch is created; the server explains the upstream checklist")
    for n, s in ((6, "active"), (7, "paused"))
])
def test_create_running_is_refused_by_the_lifecycle(admin_app, api, status):
    """New rule (batch lifecycle): a batch cannot be created already Running or Paused; the upstream checklist must be recorded first."""
    page = _open_batches(admin_app)
    page.tap(page.ADD)
    form = BatchFormPage(admin_app).wait_loaded()
    code = unique("ST")
    form.fill(code=code, name=f"Status {status}", organism="Yeast")
    form.set_status(status)
    form.save()
    assert api.list_batches(search=code)["count"] == 0, "the server must not create a batch that is Running without upstream records"


@pytest.mark.parametrize("field,tag,value,api_key", [
    case("TC_CRUD_010", M, "Detail shows batch code", "code", "batch_detail_code_text", None, "batch_code"),
    case("TC_CRUD_011", M, "Detail shows batch name", "name", "batch_detail_name_text", None, "name"),
    case("TC_CRUD_012", M, "Detail shows organism", "organism", "batch_detail_organism_text", None, "organism"),
    case("TC_CRUD_013", M, "Detail shows status", "status", "batch_detail_status_text", None, "status"),
])
def test_detail_fields(admin_app, temp_batch, field, tag, value, api_key):
    b = temp_batch()
    page = _open_batches(admin_app)
    page.search(b["batch_code"])
    page.wait_count(1)
    page.open_first()
    d = BatchDetailPage(admin_app).wait_loaded()
    assert str(b[api_key]).lower() in d.text(tag).lower()


@pytest.mark.tc(id="TC_CRUD_014", module=M, name="Detail shows numeric telemetry from backend", priority="P1",
                test_data="temp 31.5, pH 6.1", expected="Values rendered")
def test_detail_numbers(admin_app, temp_batch):
    b = temp_batch(current_temperature=31.5, current_ph=6.1, dissolved_oxygen=41.0)
    page = _open_batches(admin_app)
    page.search(b["batch_code"])
    page.wait_count(1)
    page.open_first()
    d = BatchDetailPage(admin_app).wait_loaded()
    assert "31.5" in d.text("batch_detail_temp_text")
    assert "6.1" in d.text("batch_detail_ph_text")
    assert "41.0" in d.text("batch_detail_do_text")


@pytest.mark.tc(id="TC_CRUD_015", module=M, name="Operator edits a batch name", priority="P0", critical=True,
                steps="Open batch -> Edit -> change name -> Save", expected="API name updated")
def test_edit_name(engineer_app, api, temp_batch):
    b = temp_batch()
    page = _open_batches(engineer_app)
    page.search(b["batch_code"])
    page.wait_count(1)
    page.open_first()
    d = BatchDetailPage(engineer_app).wait_loaded()
    d.tap(d.EDIT)
    form = BatchFormPage(engineer_app).wait_loaded()
    form.fill(name="Renamed By UI")
    form.save()
    d.wait_loaded()   # back on the batch detail
    assert api.get_batch(b["id"]).json()["name"] == "Renamed By UI"


@pytest.mark.tc(id="TC_CRUD_016", module=M, name="Edit form is pre-populated with existing values", priority="P1",
                expected="Code input shows batch code")
def test_edit_prepopulated(admin_app, temp_batch):
    b = temp_batch()
    page = _open_batches(admin_app)
    page.search(b["batch_code"])
    page.wait_count(1)
    page.open_first()
    d = BatchDetailPage(admin_app).wait_loaded()
    d.tap(d.EDIT)
    form = BatchFormPage(admin_app).wait_loaded()
    form._wait(10).until(lambda _: b["batch_code"] in form.attr(form.FIELDS["code"], "text"))


@pytest.mark.tc(id="TC_CRUD_017", module=M, name="Edit status via dropdown persists", priority="P1",
                steps="Edit -> status paused -> Save", expected="API status paused")
def test_edit_status(admin_app, api, temp_batch):
    b = temp_batch(status="active")
    page = _open_batches(admin_app)
    page.search(b["batch_code"])
    page.wait_count(1)
    page.open_first()
    d = BatchDetailPage(admin_app).wait_loaded()
    d.tap(d.EDIT)
    form = BatchFormPage(admin_app).wait_loaded()
    form.set_status("paused")
    form.save()
    d.wait_loaded()   # back on the batch detail
    assert api.get_batch(b["id"]).json()["status"] == "paused"


@pytest.mark.tc(id="TC_CRUD_018", module=M, name="Delete confirmation dialog appears", priority="P0", critical=True,
                expected="Dialog visible with confirm/cancel")
def test_delete_dialog(admin_app, temp_batch):
    b = temp_batch()
    page = _open_batches(admin_app)
    page.search(b["batch_code"])
    page.wait_count(1)
    page.open_first()
    d = BatchDetailPage(admin_app).wait_loaded()
    d.tap(d.DELETE)
    assert d.is_visible("batch_detail_delete_dialog")
    assert d.is_visible("batch_detail_delete_confirm_btn") and d.is_visible("batch_detail_delete_cancel_btn")


@pytest.mark.tc(id="TC_CRUD_019", module=M, name="Cancelling delete keeps the batch", priority="P0", critical=True,
                expected="Batch still exists in API")
def test_delete_cancel(admin_app, api, temp_batch):
    b = temp_batch()
    page = _open_batches(admin_app)
    page.search(b["batch_code"])
    page.wait_count(1)
    page.open_first()
    d = BatchDetailPage(admin_app).wait_loaded()
    d.tap(d.DELETE)
    d.tap("batch_detail_delete_cancel_btn")
    assert api.get_batch(b["id"]).status_code == 200


@pytest.mark.tc(id="TC_CRUD_020", module=M, name="Confirming delete removes the batch", priority="P0", critical=True,
                expected="API returns 404 and list no longer shows it")
def test_delete_confirm(admin_app, api, temp_batch):
    b = temp_batch()
    page = _open_batches(admin_app)
    page.search(b["batch_code"])
    page.wait_count(1)
    page.open_first()
    BatchDetailPage(admin_app).wait_loaded().delete_confirm()
    page.wait_visible("batches_title_text")
    assert api.get_batch(b["id"]).status_code == 404


@pytest.mark.tc(id="TC_CRUD_021", module=M, name="Duplicate batch code is rejected with an error", priority="P0", critical=True,
                preconditions="Batch with code X exists", expected="Error banner, no second record")
def test_duplicate_code(admin_app, api, temp_batch):
    b = temp_batch()
    page = _open_batches(admin_app)
    page.tap(page.ADD)
    form = BatchFormPage(admin_app).wait_loaded()
    form.fill(code=b["batch_code"], name="Dup", organism="Yeast")
    form.save()
    assert form.error_text()
    assert api.list_batches(search=b["batch_code"])["count"] == 1


@pytest.mark.tc(id="TC_CRUD_022", module=M, name="Pagination: next page shows page 2", priority="P1",
                preconditions=">20 batches exist (created via API)", expected="Page 2 indicator")
def test_pagination(admin_app, api, temp_batch):
    while api.list_batches()["count"] <= 20:
        temp_batch()
    page = _open_batches(admin_app)
    assert page.page_number() == 1
    page.tap(page.NEXT)
    page._wait(10).until(lambda _: page.page_number() == 2)
    page.tap(page.PREV)
    page._wait(10).until(lambda _: page.page_number() == 1)


@pytest.mark.tc(id="TC_CRUD_023", module=M, name="Prev disabled on first page", priority="P2", expected="Prev not enabled")
def test_prev_disabled(admin_app):
    page = _open_batches(admin_app)
    assert page.attr(page.PREV, "enabled") == "false"


@pytest.mark.tc(id="TC_CRUD_024", module=M, name="Cancel in form does not create a batch", priority="P1",
                steps="Fill fields, Cancel", expected="Count unchanged")
def test_cancel_no_create(admin_app, api):
    before = api.list_batches()["count"]
    page = _open_batches(admin_app)
    page.tap(page.ADD)
    form = BatchFormPage(admin_app).wait_loaded()
    form.fill(code=unique("NO"), name="Never saved", organism="Yeast")
    form.tap(form.CANCEL)
    page.wait_visible("batches_title_text")
    assert api.list_batches()["count"] == before


@pytest.mark.tc(id="TC_CRUD_025", module=M, name="Batch created in the backend appears after list refresh", priority="P1",
                expected="Search finds it")
def test_backend_created_visible(admin_app, temp_batch):
    b = temp_batch()
    page = _open_batches(admin_app)
    page.search(b["batch_code"])
    page.wait_count(1)
    assert page.item_codes() == [b["batch_code"]]
