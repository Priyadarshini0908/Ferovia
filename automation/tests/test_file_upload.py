import pytest

from automation.pages.screens import BatchDetailPage, BatchesPage, NavBar
from automation.utils.tc import case

M = "File Upload"


@pytest.mark.parametrize("role,visible", [
    case("TC_UPLD_001", M, "Admin sees Upload photo on detail", "admin", True, priority="P1"),
    case("TC_UPLD_002", M, "Operator sees Upload photo on detail", "operator", True, priority="P1"),
    case("TC_UPLD_003", M, "Viewer cannot see Upload photo", "viewer", False, priority="P0", critical=True),
])
def test_upload_button_by_role(login_as, role, visible):
    app = login_as(role)
    NavBar(app).go("batches")
    BatchesPage(app).wait_loaded().open_first()
    d = BatchDetailPage(app).wait_loaded()
    assert d.is_visible(d.UPLOAD, 3) is visible


@pytest.mark.tc(id="TC_UPLD_004", module=M, name="Upload photo button launches the system picker", priority="P1",
                expected="Picker activity in foreground (app no longer focused)")
def test_picker_opens(admin_app):
    NavBar(admin_app).go("batches")
    BatchesPage(admin_app).wait_loaded().open_first()
    d = BatchDetailPage(admin_app).wait_loaded()
    d.tap(d.UPLOAD)
    d._wait(10).until(lambda drv: drv.current_package != "com.ferovia.app")
    admin_app.back()


@pytest.mark.tc(id="TC_UPLD_005", module=M, name="CSV import button launches the system picker", priority="P1",
                expected="Picker activity in foreground")
def test_csv_picker_opens(admin_app):
    NavBar(admin_app).go("batches")
    page = BatchesPage(admin_app).wait_loaded()
    page.tap(page.IMPORT_CSV)
    page._wait(10).until(lambda drv: drv.current_package != "com.ferovia.app")
    admin_app.back()


@pytest.mark.tc(id="TC_UPLD_006", module=M, name="Photo upload end-to-end through the system file picker", priority="P1")
def test_photo_upload_e2e():
    pytest.skip("Blocked: selecting a file inside the OEM/AOSP DocumentsUI picker is not stable across emulator images; "
                "upload validation (type/size/magic bytes) is covered by backend tests (backend/batches/tests.py) "
                "and the security suite.")


@pytest.mark.tc(id="TC_UPLD_007", module=M, name="CSV import end-to-end through the system file picker", priority="P1")
def test_csv_import_e2e():
    pytest.skip("Blocked: same DocumentsUI limitation as TC_UPLD_006; CSV parsing/validation is covered by backend tests.")
