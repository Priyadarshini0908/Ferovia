import os
import subprocess
import time

import pytest

from pages.screens import BatchesPage, DashboardPage, LoginPage, NavBar
from utils.tc import case

M = "Offline Handling"


def _net(app, on: bool):
    udid = os.getenv("USB_REVERSE_DEVICE")
    if udid:  # real phone using "adb reverse": the backend is reached over the cable, so that is what gets cut
        rule = ["tcp:8000", "tcp:8000"] if on else ["--remove", "tcp:8000"]
        subprocess.run(["adb", "-s", udid, "reverse", *rule], check=True, capture_output=True, timeout=30)
        return
    app.execute_script("mobile: setConnectivity", {"wifi": on, "data": on})


def _offline_state(nav, timeout=40):
    """What the dashboard shows without a network. The app caches the dashboard (Room): with a cached copy it keeps showing it and says
    "Offline - showing saved data" (sync_status_text); with no copy it shows dashboard_error_banner + Retry. Either is correct, and each
    is checked in full; anything else (blank screen, no message) fails."""
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        if nav.is_visible("dashboard_error_banner", 1):
            assert nav.is_visible("dashboard_retry_btn"), "error banner without a Retry button"
            return "banner"
        if "offline" in (nav.text("sync_status_text") if nav.exists("sync_status_text") else "").lower():
            assert nav.is_visible("dashboard_total_card"), "saved data is not shown"
            return "saved"
    raise AssertionError("offline: neither the error banner nor the saved-data indicator appeared")


@pytest.fixture
def offline(admin_app):
    yield admin_app
    try:
        _net(admin_app, True)
    except Exception:
        pass


@pytest.mark.tc(id="TC_OFF_001", module=M, name="Dashboard shows error banner and Retry when offline", priority="P0", critical=True,
                steps="Disable network; reopen dashboard", expected="dashboard_error_banner + retry button")
def test_dashboard_offline(offline):
    _net(offline, False)
    nav = NavBar(offline)
    nav.go("batches")
    nav.go("dashboard")
    _offline_state(nav)    # error banner + Retry when nothing is cached, else the "Offline - showing saved data" indicator


@pytest.mark.tc(id="TC_OFF_002", module=M, name="Retry recovers once the network returns", priority="P0", critical=True,
                steps="Offline error -> enable network -> Retry", expected="KPI cards load")
def test_retry_recovers(offline):
    _net(offline, False)
    nav = NavBar(offline)
    nav.go("batches")
    nav.go("dashboard")
    state = _offline_state(nav)
    _net(offline, True)
    if state == "banner":
        nav.tap("dashboard_retry_btn")
    else:   # saved data was showing: the app syncs by itself and must drop the "Offline" indicator
        nav._wait(60).until(lambda d: "offline" not in (nav.text("sync_status_text") or "").lower(), message="still offline after reconnecting")
    DashboardPage(offline).wait_loaded()


@pytest.mark.tc(id="TC_OFF_003", module=M, name="Batch list shows error + Retry when offline", priority="P0", critical=True,
                expected="batches_error_banner + retry")
def test_batches_offline(offline):
    _net(offline, False)
    nav = NavBar(offline)
    nav.go("batches")
    assert nav.wait_visible("batches_error_banner", 40)
    assert nav.is_visible("batches_retry_btn")


@pytest.mark.tc(id="TC_OFF_004", module=M, name="Batch list Retry recovers after reconnect", priority="P1",
                expected="List loads")
def test_batches_recover(offline):
    _net(offline, False)
    nav = NavBar(offline)
    nav.go("batches")
    nav.wait_visible("batches_error_banner", 40)
    _net(offline, True)
    nav.tap("batches_retry_btn")
    BatchesPage(offline).wait_loaded()
    assert nav.exists("batches_item_0_card")


@pytest.mark.tc(id="TC_OFF_005", module=M, name="Login fails gracefully when offline", priority="P0", critical=True,
                expected="Error banner, stays on login")
def test_login_offline(fresh_app):
    from config import settings
    try:
        _net(fresh_app, False)
        p = LoginPage(fresh_app)
        p.login(*settings.creds("admin"))
        assert p.error_text()
        assert p.is_login_screen()
    finally:
        _net(fresh_app, True)


@pytest.mark.tc(id="TC_OFF_006", module=M, name="Alerts screen reports offline error", priority="P1",
                expected="alerts_error_banner")
def test_alerts_offline(offline):
    _net(offline, False)
    nav = NavBar(offline)
    nav.go("alerts")
    assert nav.wait_visible("alerts_error_banner", 40)
