import pytest

from automation.config import settings
from automation.pages.screens import DashboardPage, LoginPage, NavBar
from automation.utils.tc import case

M = "Session Management"


def _restart(app):
    app.terminate_app(settings.APP_PACKAGE)
    app.activate_app(settings.APP_PACKAGE)


@pytest.mark.tc(id="TC_SESS_001", module=M, name="Session persists across an app restart", priority="P0", critical=True,
                steps="Login; kill app; relaunch", expected="Dashboard without login")
def test_persist_restart(admin_app):
    _restart(admin_app)
    DashboardPage(admin_app).wait_loaded()
    assert NavBar(admin_app).visible()


@pytest.mark.tc(id="TC_SESS_002", module=M, name="After logout a restart shows the login screen", priority="P0", critical=True,
                expected="Login screen")
def test_logout_then_restart(admin_app):
    nav = NavBar(admin_app)
    nav.go("profile")
    nav.tap("profile_logout_btn")
    LoginPage(admin_app).wait_loaded()
    _restart(admin_app)
    assert LoginPage(admin_app).wait_loaded().is_login_screen()


@pytest.mark.tc(id="TC_SESS_003", module=M, name="Clearing app data logs the user out", priority="P1", critical=True,
                expected="Login screen")
def test_clear_data(admin_app):
    admin_app.terminate_app(settings.APP_PACKAGE)
    admin_app.execute_script("mobile: clearApp", {"appId": settings.APP_PACKAGE})
    admin_app.activate_app(settings.APP_PACKAGE)
    assert LoginPage(admin_app).wait_loaded().is_login_screen()


@pytest.mark.tc(id="TC_SESS_004", module=M, name="Back to home and resume keeps the session", priority="P1",
                steps="Press HOME; reactivate", expected="Still on dashboard")
def test_background_resume(admin_app):
    admin_app.press_keycode(3)
    admin_app.activate_app(settings.APP_PACKAGE)
    assert NavBar(admin_app).visible()


@pytest.mark.tc(id="TC_SESS_005", module=M, name="Role is retained across restart", priority="P1",
                expected="Viewer still has no Add button after restart")
def test_role_retained(viewer_app):
    _restart(viewer_app)
    nav = NavBar(viewer_app)
    DashboardPage(viewer_app).wait_loaded()
    nav.go("batches")
    from automation.pages.screens import BatchesPage
    page = BatchesPage(viewer_app).wait_loaded()
    assert not page.is_visible(page.ADD, 3)


@pytest.mark.tc(id="TC_SESS_006", module=M, name="Second login after logout works", priority="P1",
                expected="Dashboard again")
def test_relogin(admin_app):
    nav = NavBar(admin_app)
    nav.go("profile")
    nav.tap("profile_logout_btn")
    login = LoginPage(admin_app).wait_loaded()
    login.login(*settings.creds("operator"))
    DashboardPage(admin_app).wait_loaded()


@pytest.mark.tc(id="TC_SESS_007", module=M, name="Login screen has no leftover error after logout", priority="P2",
                expected="No error banner on fresh login screen")
def test_no_stale_error(admin_app):
    nav = NavBar(admin_app)
    nav.go("profile")
    nav.tap("profile_logout_btn")
    login = LoginPage(admin_app).wait_loaded()
    assert not login.exists(login.ERROR)


@pytest.mark.tc(id="TC_SESS_008", module=M, name="Switching users shows the new user's role", priority="P1",
                expected="Operator role after admin logout/login")
def test_switch_user(admin_app):
    nav = NavBar(admin_app)
    nav.go("profile")
    nav.tap("profile_logout_btn")
    LoginPage(admin_app).wait_loaded().login(*settings.creds("operator"))
    DashboardPage(admin_app).wait_loaded()
    nav.go("profile")
    assert nav.wait_visible("profile_role_text").text.strip().upper() == "OPERATOR"
