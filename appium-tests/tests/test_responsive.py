import re
import subprocess

import pytest

from config import settings
from pages.screens import DashboardPage, LoginPage, NavBar
from utils.tc import case

M = "Responsive UI"


def _adb(*args):
    return subprocess.run(["adb", "-s", settings.DEVICE_NAMES[0], *args], capture_output=True, text=True, timeout=30)


@pytest.fixture
def restore_display():
    yield
    _adb("shell", "wm", "size", "reset")
    _adb("shell", "wm", "density", "reset")


@pytest.mark.parametrize("screen", [
    case(f"TC_RESP_{i + 1:03d}", M, f"{s.title()} remains usable in landscape", s, priority="P1",
         steps="Rotate to landscape", expected="Screen title still visible")
    for i, s in enumerate(["dashboard", "batches", "twin", "afie", "alerts", "profile"])
])
def test_landscape(admin_app, screen):
    nav = NavBar(admin_app)
    nav.go(screen)
    try:
        admin_app.orientation = "LANDSCAPE"
        try:
            assert nav.wait_visible(nav.TITLES[screen], 20)
        except Exception as e:   # say what the screen looked like, so a failure can be diagnosed from the report alone
            ids = sorted(set(re.findall(r'resource-id="([^"]+)"', admin_app.page_source)))[:40]
            raise AssertionError(f"{e}; window={admin_app.get_window_size()} orientation={admin_app.orientation} ids={ids}") from e
    finally:
        admin_app.orientation = "PORTRAIT"


@pytest.mark.tc(id="TC_RESP_007", module=M, name="Login form works in landscape", priority="P1",
                steps="Rotate; login", expected="Dashboard")
def test_login_landscape(fresh_app):
    try:
        fresh_app.orientation = "LANDSCAPE"
        LoginPage(fresh_app).login(*settings.creds("admin"))
        DashboardPage(fresh_app).wait_loaded()
    finally:
        fresh_app.orientation = "PORTRAIT"


@pytest.mark.tc(id="TC_RESP_008", module=M, name="Rotation keeps the signed-in session", priority="P0", critical=True,
                expected="Nav bar still visible after rotate and back")
def test_rotation_keeps_session(admin_app):
    admin_app.orientation = "LANDSCAPE"
    admin_app.orientation = "PORTRAIT"
    assert NavBar(admin_app).visible()


@pytest.mark.parametrize("size,density", [
    case("TC_RESP_009", M, "Small screen 720x1280 @ 240dpi renders dashboard", "720x1280", "240", priority="P1"),
    case("TC_RESP_010", M, "Large density 1080x1920 @ 480dpi renders dashboard", "1080x1920", "480", priority="P1"),
])
def test_display_size(admin_app, restore_display, size, density):
    _adb("shell", "wm", "size", size)
    _adb("shell", "wm", "density", density)
    admin_app.terminate_app(settings.APP_PACKAGE)
    admin_app.activate_app(settings.APP_PACKAGE)
    assert DashboardPage(admin_app).wait_loaded().is_visible("dashboard_total_card")
    assert NavBar(admin_app).visible()
