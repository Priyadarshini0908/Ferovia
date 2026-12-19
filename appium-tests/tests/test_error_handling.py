import time

import pytest

from pages.screens import BatchDetailPage, BatchesPage, LoginPage, NavBar
from utils.tc import case

M = "Error Handling"


@pytest.mark.tc(id="TC_ERR_001", module=M, name="Opening a batch deleted elsewhere shows an error state", priority="P0", critical=True,
                steps="List shows batch; delete via API; tap it", expected="Detail error banner + Retry")
def test_deleted_batch_detail(admin_app, api, temp_batch):
    b = temp_batch()
    NavBar(admin_app).go("batches")
    page = BatchesPage(admin_app).wait_loaded()
    page.search(b["batch_code"])
    page.wait_count(1)
    api.delete_batch(b["id"])
    page.open_first()
    assert page.wait_visible("batch_detail_error_banner", 20)
    assert page.is_visible("batch_detail_retry_btn")


@pytest.mark.tc(id="TC_ERR_002", module=M, name="Server validation error on create is shown in the form", priority="P0", critical=True,
                steps="Create batch with duplicate code", expected="batch_form_error_banner")
def test_server_error_in_form(admin_app, temp_batch):
    b = temp_batch()
    NavBar(admin_app).go("batches")
    page = BatchesPage(admin_app).wait_loaded()
    page.tap(page.ADD)
    from pages.screens import BatchFormPage
    f = BatchFormPage(admin_app).wait_loaded()
    f.fill(code=b["batch_code"], name="x", organism="y")
    f.save()
    assert f.error_text()


@pytest.mark.tc(id="TC_ERR_003", module=M, name="Error banner clears after a successful reload", priority="P1",
                steps="Malformed date then clear filters", expected="No batches error banner")
def test_error_clears(admin_app):
    NavBar(admin_app).go("batches")
    page = BatchesPage(admin_app).wait_loaded()
    page.open_filters()
    page.type("batches_date_from_input", "bad-date")
    page.hide_keyboard()
    page.wait_visible("batches_error_banner")
    page.tap(page.CLEAR)
    page.wait_gone("batches_error_banner")


@pytest.mark.tc(id="TC_ERR_004", module=M, name="Login error does not expose server internals", priority="P0", critical=True,
                expected="Error text has no 'Traceback'/'Exception'")
def test_no_internals_leak(fresh_app):
    p = LoginPage(fresh_app)
    p.login("nobody@example.com", "wrong-pass-123")
    txt = p.error_text().lower()
    assert "traceback" not in txt and "exception" not in txt and "sqlite" not in txt


@pytest.mark.tc(id="TC_ERR_005", module=M, name="Twin server-side bound failure shown without crash", priority="P1",
                test_data="duration=240 dt=0.05 (max load)", expected="Result or error banner; app alive")
def test_twin_heavy(admin_app):
    from pages.screens import TwinPage
    NavBar(admin_app).go("twin")
    p = TwinPage(admin_app)
    p.set(duration=240, dt=0.05)
    p.run()
    end = time.monotonic() + 60   # the banner or the result can be above the Run button: look with scrolling, not only on the current screen
    while not (p.is_visible("twin_final_x_card", 2) or p.is_visible(p.ERROR, 2)):
        assert time.monotonic() < end, "neither a result nor an error banner appeared"
    assert NavBar(admin_app).is_visible("nav_dashboard_tab")


@pytest.mark.tc(id="TC_ERR_006", module=M, name="Empty search state has an explanatory message", priority="P1",
                expected="batches_empty_text visible")
def test_empty_state(admin_app):
    NavBar(admin_app).go("batches")
    page = BatchesPage(admin_app).wait_loaded()
    page.search("QQQ-NO-MATCH-QQQ")
    assert page.wait_visible(page.EMPTY).text
