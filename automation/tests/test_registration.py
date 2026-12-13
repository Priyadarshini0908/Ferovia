import pytest

from automation.config import settings
from automation.pages.screens import DashboardPage, LoginPage, NavBar, RegisterPage
from automation.utils.tc import case, unique

M = "Registration"


@pytest.fixture
def reg(fresh_app):
    LoginPage(fresh_app).tap("login_register_btn")
    p = RegisterPage(fresh_app)
    p.wait_visible(p.TITLE)
    return p


def _email():
    return f"{unique('reg').lower()}@example.com"


@pytest.mark.tc(id="TC_REG_001", module=M, name="Registration form shows all fields", priority="P0", critical=True,
                expected="Five inputs + submit visible")
def test_form_elements(reg):
    for tag in (reg.FULLNAME, reg.EMAIL, reg.ORG, reg.PASSWORD, reg.CONFIRM, reg.SUBMIT, reg.BACK):
        assert reg.is_visible(tag), tag


@pytest.mark.tc(id="TC_REG_002", module=M, name="Successful registration lands on dashboard", priority="P0", critical=True,
                steps="Fill valid unique data; submit", expected="Dashboard + nav bar")
def test_register_success(fresh_app, reg):
    reg.fill("QA Tester", _email(), "QA Org", "Passw0rd!234", "Passw0rd!234")
    reg.submit()
    DashboardPage(fresh_app).wait_loaded()
    assert NavBar(fresh_app).visible()


@pytest.mark.tc(id="TC_REG_003", module=M, name="Self-registered user has no designation (view-only)", priority="P0", critical=True,
                steps="Register; open Profile", expected="Badge NO DESIGNATION YET")
def test_registered_has_no_designation(fresh_app, reg):
    reg.fill("Role Check", _email(), "QA Org", "Passw0rd!234", "Passw0rd!234")
    reg.submit()
    DashboardPage(fresh_app).wait_loaded()
    nav = NavBar(fresh_app)
    nav.go("profile")
    assert nav.wait_visible("profile_role_text").text.strip().upper() == "NO DESIGNATION YET"


@pytest.mark.parametrize("name,email,pw,confirm,fragment", [
    case("TC_REG_004", M, "Blank full name rejected", "", "a1@example.com", "Passw0rd!234", "Passw0rd!234", "full name",
         test_data="name=''", expected="Full name is required."),
    case("TC_REG_005", M, "Whitespace full name rejected", "   ", "a2@example.com", "Passw0rd!234", "Passw0rd!234", "full name",
         test_data="name='   '", expected="Full name is required."),
    case("TC_REG_006", M, "Email without @ rejected", "Bad Email", "no-at-sign", "Passw0rd!234", "Passw0rd!234", "valid email",
         test_data="no-at-sign", expected="valid email"),
    case("TC_REG_007", M, "Empty email rejected", "Empty Email", "", "Passw0rd!234", "Passw0rd!234", "valid email",
         test_data="email=''", expected="valid email"),
    case("TC_REG_008", M, "Password shorter than 8 rejected", "Short Pw", "a3@example.com", "Ab1!xyz", "Ab1!xyz", "at least 8",
         test_data="7 chars", expected="at least 8 characters"),
    case("TC_REG_009", M, "Empty password rejected", "No Pw", "a4@example.com", "", "", "at least 8",
         test_data="empty", expected="at least 8 characters"),
    case("TC_REG_010", M, "Password mismatch rejected", "Mismatch", "a5@example.com", "Passw0rd!234", "Passw0rd!235", "do not match",
         test_data="differ by last char", expected="Passwords do not match."),
    case("TC_REG_011", M, "Confirm password missing rejected", "NoConfirm", "a6@example.com", "Passw0rd!234", "", "do not match",
         test_data="confirm=''", expected="Passwords do not match."),
])
def test_client_validation(fresh_app, reg, name, email, pw, confirm, fragment):
    reg.fill(name, email, "Org", pw, confirm)
    reg.submit()
    assert fragment in reg.error_text().lower()
    assert not NavBar(fresh_app).visible()


@pytest.mark.tc(id="TC_REG_012", module=M, name="Existing email rejected by server", priority="P0", critical=True,
                steps="Register with admin email", expected="Server error shown")
def test_duplicate_email(fresh_app, reg):
    reg.fill("Dup User", settings.creds("admin")[0], "Org", "Passw0rd!234", "Passw0rd!234")
    reg.submit()
    assert reg.error_text()
    assert not NavBar(fresh_app).visible()


@pytest.mark.tc(id="TC_REG_013", module=M, name="Common/numeric password rejected by server policy", priority="P1",
                steps="Register with 12345678", test_data="12345678", expected="Error shown, no session")
def test_weak_password(fresh_app, reg):
    reg.fill("Weak Pw", _email(), "Org", "12345678", "12345678")
    reg.submit()
    assert reg.error_text()
    assert not NavBar(fresh_app).visible()


@pytest.mark.tc(id="TC_REG_014", module=M, name="Registered user can log in again after logout", priority="P1",
                steps="Register, logout, login", expected="Dashboard", test_data="unique email")
def test_register_logout_login(fresh_app, reg):
    email = _email()
    reg.fill("Relogin", email, "Org", "Passw0rd!234", "Passw0rd!234")
    reg.submit()
    DashboardPage(fresh_app).wait_loaded()
    nav = NavBar(fresh_app)
    nav.go("profile")
    nav.tap("profile_logout_btn")
    login = LoginPage(fresh_app)
    login.wait_loaded()
    login.login(email, "Passw0rd!234")
    DashboardPage(fresh_app).wait_loaded()
