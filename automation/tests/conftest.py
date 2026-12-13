import os
import subprocess
import uuid

import pytest

from automation.config import settings
from automation.drivers.driver_factory import create_driver
from automation.pages.screens import (AfiePage, AlertsPage, BatchDetailPage, BatchFormPage, BatchesPage, DashboardPage,
                                      LoginPage, NavBar, ProfilePage, SetPasswordPage, TwinPage)
from automation.utils.api_client import ApiClient
from automation.utils.tc import case, tc, unique  # noqa: F401


@pytest.fixture(scope="session")
def driver():
    drv = create_driver()
    yield drv
    try:
        drv.quit()
    except Exception:
        pass


@pytest.fixture(scope="session")
def logs_dir():
    p = settings.RESULTS_DIR / "Logs"
    p.mkdir(parents=True, exist_ok=True)
    return p


@pytest.fixture(scope="session", autouse=True)
def _session_logs(request, logs_dir):
    yield
    # logcat dump at the end of the session (Appium server log is captured by the CI step)
    try:
        out = subprocess.run(["adb", "-s", settings.DEVICE_NAMES[0], "logcat", "-d", "-t", "5000"],
                             capture_output=True, text=True, timeout=60).stdout
        (logs_dir / f"logcat_{settings.SHARD_NAME}.txt").write_text(out, encoding="utf-8", errors="replace")
    except Exception:
        pass


def _reset_app(drv):
    drv.terminate_app(settings.APP_PACKAGE)
    drv.execute_script("mobile: clearApp", {"appId": settings.APP_PACKAGE})
    drv.activate_app(settings.APP_PACKAGE)


# If the app cannot even be brought to its login screen several times in a row, every later test would fail the same way
# after a long wait. Stop the shard instead: the tests not run are reported as not executed, never as passed.
MAX_STARTUP_FAILURES = 4
_startup_failures = 0


@pytest.fixture
def fresh_app(driver, logs_dir):
    """App with cleared storage, on the login screen."""
    try:
        driver.orientation = "PORTRAIT"
    except Exception:
        pass
    global _startup_failures
    try:
        _reset_app(driver)
        LoginPage(driver).wait_loaded()
    except Exception:
        _startup_failures += 1
        if _startup_failures >= MAX_STARTUP_FAILURES:
            try:
                (logs_dir / f"page_source_{settings.SHARD_NAME}.xml").write_text(driver.page_source, encoding="utf-8")
            except Exception:
                pass
            pytest.exit(f"The login screen did not appear {_startup_failures} times in a row; stopping this shard.", returncode=3)
        raise
    _startup_failures = 0
    return driver


@pytest.fixture
def login_as(fresh_app):
    def _login(role="admin"):
        email, pw = settings.creds(role)
        LoginPage(fresh_app).login(email, pw)
        DashboardPage(fresh_app).wait_loaded()
        return fresh_app
    return _login


@pytest.fixture
def admin_app(login_as):
    return login_as("admin")


@pytest.fixture
def operator_app(login_as):
    return login_as("operator")


@pytest.fixture
def qc_app(login_as):
    return login_as("qc")


@pytest.fixture
def engineer_app(login_as):
    return login_as("engineer")


@pytest.fixture(scope="session")
def api():
    return ApiClient("admin")


@pytest.fixture
def temp_batch(api):
    """A throwaway batch created through the API and removed afterwards."""
    created = []

    def _make(**kw):
        b = api.create_batch(**kw)
        created.append(b["id"])
        return b
    yield _make
    for bid in created:
        api.delete_batch(bid)


@pytest.fixture
def pages(request):
    drv = request.getfixturevalue("driver")

    class P:
        login = LoginPage(drv); set_password = SetPasswordPage(drv); nav = NavBar(drv); dash = DashboardPage(drv)
        batches = BatchesPage(drv); form = BatchFormPage(drv); detail = BatchDetailPage(drv)
        twin = TwinPage(drv); afie = AfiePage(drv); alerts = AlertsPage(drv); profile = ProfilePage(drv)
    return P
