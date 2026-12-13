import pytest

from automation.config import settings
from automation.utils.tc import case
from automation.pages.screens import DashboardPage, LoginPage, NavBar

M = "Authentication"


@pytest.mark.parametrize("role", [
    case("TC_AUTH_001", M, "Valid admin login reaches dashboard", "admin", priority="P0", critical=True,
         steps="Enter admin credentials; tap Sign in", expected="Dashboard visible"),
    case("TC_AUTH_002", M, "Valid operator login reaches dashboard", "operator", priority="P0", critical=True,
         steps="Enter operator credentials; tap Sign in", expected="Dashboard visible"),
    case("TC_AUTH_003", M, "Valid QC Analyst login reaches dashboard", "qc", priority="P0", critical=True,
         steps="Enter QC Analyst credentials; tap Sign in", expected="Dashboard visible"),
])
def test_valid_login(fresh_app, role):
    email, pw = settings.creds(role)
    LoginPage(fresh_app).login(email, pw)
    DashboardPage(fresh_app).wait_loaded()
    assert NavBar(fresh_app).visible()


@pytest.mark.parametrize("email", [
    case("TC_AUTH_004", M, "Empty email rejected", "", test_data="email=''", expected="valid email error"),
    case("TC_AUTH_005", M, "Whitespace-only email rejected", "   ", test_data="email='   '", expected="valid email error"),
    case("TC_AUTH_006", M, "Email without @ rejected", "adminferovia.local", test_data="no @", expected="valid email error"),
    case("TC_AUTH_007", M, "Plain word email rejected", "admin", test_data="admin", expected="valid email error"),
    case("TC_AUTH_008", M, "Digits-only email rejected", "12345", test_data="12345", expected="valid email error"),
    case("TC_AUTH_009", M, "Special chars w/o @ rejected", "!#$%^&*()", test_data="!#$%^&*()", expected="valid email error"),
])
def test_invalid_email_client_validation(fresh_app, email):
    p = LoginPage(fresh_app)
    p.login(email, "Whatever123!")
    assert "valid email" in p.error_text().lower()
    assert p.is_login_screen()


@pytest.mark.tc(id="TC_AUTH_010", module=M, name="Empty password rejected", priority="P0", critical=True,
                steps="Enter valid email, blank password", expected="Password is required.")
def test_empty_password(fresh_app):
    p = LoginPage(fresh_app)
    p.login(settings.creds("admin")[0], "")
    assert "password is required" in p.error_text().lower()


@pytest.mark.tc(id="TC_AUTH_011", module=M, name="Wrong password rejected by server", priority="P0", critical=True,
                steps="Valid email, wrong password", expected="Error banner, stays on login")
def test_wrong_password(fresh_app):
    p = LoginPage(fresh_app)
    p.login(settings.creds("admin")[0], "definitely-wrong-pass")
    assert p.error_text()
    assert p.is_login_screen()
    assert not NavBar(fresh_app).visible()


@pytest.mark.tc(id="TC_AUTH_012", module=M, name="Unknown account rejected", priority="P0", critical=True,
                steps="Unregistered email", expected="Error banner")
def test_unknown_user(fresh_app):
    p = LoginPage(fresh_app)
    p.login("nobody.exists@ferovia.local", "Whatever123!")
    assert p.error_text()
    assert p.is_login_screen()


@pytest.mark.tc(id="TC_AUTH_013", module=M, name="Email is case-insensitive", priority="P1",
                steps="Login with UPPERCASE email", expected="Dashboard")
def test_email_case_insensitive(fresh_app):
    email, pw = settings.creds("admin")
    LoginPage(fresh_app).login(email.upper(), pw)
    DashboardPage(fresh_app).wait_loaded()


@pytest.mark.tc(id="TC_AUTH_014", module=M, name="Surrounding whitespace in email is trimmed", priority="P1",
                steps="Login with ' email '", expected="Dashboard")
def test_email_whitespace_trimmed(fresh_app):
    email, pw = settings.creds("admin")
    LoginPage(fresh_app).login(f"  {email}  ", pw)
    DashboardPage(fresh_app).wait_loaded()


@pytest.mark.parametrize("payload", [
    case("TC_AUTH_015", M, "SQL-injection email does not authenticate", "' OR '1'='1'--@x.com", test_data="' OR '1'='1'--@x.com"),
    case("TC_AUTH_016", M, "SQL-injection password does not authenticate", "' OR 1=1--", test_data="' OR 1=1--"),
    case("TC_AUTH_017", M, "Script tag password does not authenticate", "<script>alert(1)</script>", test_data="<script>"),
    case("TC_AUTH_018", M, "Very long password rejected without crash", "A" * 600, test_data="600 chars"),
])
def test_malicious_credentials_rejected(fresh_app, payload):
    p = LoginPage(fresh_app)
    email = payload if payload.startswith("' OR '1") else settings.creds("admin")[0]
    p.login(email, payload if not payload.startswith("' OR '1") else "x")
    assert p.is_login_screen()
    assert not NavBar(fresh_app).visible()


@pytest.mark.tc(id="TC_AUTH_019", module=M, name="Login screen shows title, fields and submit", priority="P0", critical=True,
                expected="All login controls displayed")
def test_login_screen_elements(fresh_app):
    p = LoginPage(fresh_app)
    for tag in (p.TITLE, p.EMAIL, p.PASSWORD, p.SUBMIT, p.REGISTER, "login_subtitle_text"):
        assert p.is_visible(tag), tag


@pytest.mark.tc(id="TC_AUTH_020", module=M, name="Bottom navigation hidden on login screen", priority="P1",
                expected="Nav bar absent")
def test_nav_hidden_on_login(fresh_app):
    assert not NavBar(fresh_app).exists("nav_dashboard_tab")


@pytest.mark.tc(id="TC_AUTH_021", module=M, name="Password is masked by default", priority="P1",
                steps="Type password", expected="Field reports password=true")
def test_password_masked(fresh_app):
    p = LoginPage(fresh_app)
    p.type(p.PASSWORD, "secret123")
    assert p.attr(p.PASSWORD, "password") == "true"


@pytest.mark.tc(id="TC_AUTH_022", module=M, name="Password visibility toggle reveals text", priority="P2",
                steps="Tap eye icon", expected="password attr false")
def test_password_toggle(fresh_app):
    p = LoginPage(fresh_app)
    p.type(p.PASSWORD, "secret123")
    p.tap("login_password_input_toggle_btn")
    assert p.attr(p.PASSWORD, "password") == "false"


@pytest.mark.tc(id="TC_AUTH_023", module=M, name="Register link opens registration", priority="P1", expected="Register title")
def test_open_register(fresh_app):
    p = LoginPage(fresh_app)
    p.tap(p.REGISTER)
    assert p.is_visible("register_title_text")


@pytest.mark.tc(id="TC_AUTH_024", module=M, name="Back from registration returns to login", priority="P1", expected="Login title")
def test_register_back_to_login(fresh_app):
    p = LoginPage(fresh_app)
    p.tap(p.REGISTER)
    p.tap("register_back_btn")
    assert p.is_login_screen()


@pytest.mark.tc(id="TC_AUTH_025", module=M, name="Error message disappears after successful retry", priority="P1",
                steps="Fail login then login correctly", expected="Dashboard")
def test_retry_after_failure(fresh_app):
    p = LoginPage(fresh_app)
    email, pw = settings.creds("admin")
    p.login(email, "wrong-password-1")
    p.wait_visible(p.ERROR)
    p.login(email, pw)
    DashboardPage(fresh_app).wait_loaded()


@pytest.mark.tc(id="TC_AUTH_026", module=M, name="Failed login keeps entered email", priority="P2", expected="Email input retains value")
def test_email_retained_after_failure(fresh_app):
    p = LoginPage(fresh_app)
    email = settings.creds("admin")[0]
    p.login(email, "wrong-password-2")
    p.wait_visible(p.ERROR)
    assert email in p.attr(p.EMAIL, "text")


@pytest.mark.tc(id="TC_AUTH_027", module=M, name="Back button on login does not enter app", priority="P2", expected="Not authenticated")
def test_back_on_login(fresh_app):
    fresh_app.back()
    fresh_app.activate_app(settings.APP_PACKAGE)
    assert LoginPage(fresh_app).wait_loaded().is_login_screen()


@pytest.mark.tc(id="TC_AUTH_028", module=M, name="Login screen is the start screen after data clear", priority="P0", critical=True,
                expected="Login title visible")
def test_login_is_start_screen(fresh_app):
    assert LoginPage(fresh_app).is_login_screen()


@pytest.mark.tc(id="TC_AUTH_029", module=M, name="Double-tapping Sign in does not crash", priority="P2",
                steps="Tap submit twice quickly", expected="Dashboard reached, app alive")
def test_double_tap_submit(fresh_app):
    p = LoginPage(fresh_app)
    email, pw = settings.creds("admin")
    p.type(p.EMAIL, email)
    p.type(p.PASSWORD, pw)
    p.hide_keyboard()
    p.tap(p.SUBMIT)
    try:
        p.tap(p.SUBMIT)
    except Exception:
        pass  # button may already be gone because login succeeded
    DashboardPage(fresh_app).wait_loaded()


@pytest.mark.tc(id="TC_AUTH_030", module=M, name="Wrong role password for another account rejected", priority="P1",
                steps="Admin email with another password", expected="Rejected")
def test_cross_account_password(fresh_app):
    p = LoginPage(fresh_app)
    p.login(settings.creds("admin")[0], settings.creds("qc")[1] + "x")
    assert p.is_login_screen()
