"""Admin-managed accounts: add an employee, forced password change, deactivate / reactivate, reset password."""
import pytest
import requests

from automation.config import settings
from automation.pages.screens import DashboardPage, LoginPage, NavBar, SetPasswordPage
from automation.utils.api_client import ApiClient
from automation.utils.tc import case, unique

M = "Accounts"
NEW = "Passw0rd!Appium234"


@pytest.fixture
def admin():
    client = ApiClient("admin")
    created = []
    client.created = created
    yield client
    for user_id in created:
        client.delete_user(user_id)


def _new(admin, designation=None):
    user = admin.create_employee(designation)
    admin.created.append(user["id"])
    return user


def _sign_in(app, email, password):
    login = LoginPage(app)
    login.wait_loaded()
    login.login(email, password)


def _login_status(email, password):
    return requests.post(f"{settings.API_BASE_URL.rstrip('/')}/api/auth/login/", json={"email": email, "password": password}, timeout=15).status_code


@pytest.mark.tc(id="TC_ACC_001", module=M, name="First sign-in forces a new password", priority="P0", critical=True,
                steps="Sign in with the temporary password; set a new one", expected="Set-password screen, then dashboard")
def test_forced_change(fresh_app, admin):
    user = _new(admin, "QC Analyst")
    _sign_in(fresh_app, user["email"], user["temporary_password"])
    page = SetPasswordPage(fresh_app)
    page.wait_visible(page.TITLE, 30)
    assert not NavBar(fresh_app).visible()
    page.submit(user["temporary_password"], NEW, NEW)
    DashboardPage(fresh_app).wait_loaded()
    assert NavBar(fresh_app).visible()


@pytest.mark.parametrize("new,confirm,fragment", [
    case("TC_ACC_002", M, "Weak new password rejected", "weakpassword", "weakpassword", "upper and lower", expected="Strength rule shown"),
    case("TC_ACC_003", M, "Mismatched confirmation rejected", "Passw0rd!Appium234", "Passw0rd!Appium235", "do not match",
         expected="Passwords do not match."),
])
def test_new_password_is_checked(fresh_app, admin, new, confirm, fragment):
    user = _new(admin)
    _sign_in(fresh_app, user["email"], user["temporary_password"])
    page = SetPasswordPage(fresh_app)
    page.wait_visible(page.TITLE, 30)
    page.submit(user["temporary_password"], new, confirm)
    assert fragment in page.error_text().lower()
    assert not NavBar(fresh_app).visible()


@pytest.mark.tc(id="TC_ACC_004", module=M, name="Admin adds an employee and sees the temporary password once", priority="P0", critical=True,
                steps="Profile > Add employee; fill; Create", expected="Temporary password with Copy; gone after Done")
def test_add_employee_in_app(admin_app, admin):
    nav = NavBar(admin_app)
    nav.settings()
    email = f"{unique('acc').lower()}@example.com"
    nav.tap("profile_add_employee_btn")
    nav.type("employee_name_input", "Added In App")
    nav.type("employee_email_input", email)
    nav.type("employee_id_input", unique("EID"))
    nav.hide_keyboard()
    nav.tap("employee_create_btn")
    temporary = nav.wait_visible("temp_password_text", 30).text
    admin.created.extend(u["id"] for u in admin._list("api/auth/users/") if u["email"] == email)
    assert len(temporary) >= 16
    assert nav.is_visible("temp_password_copy_btn")
    nav.tap("temp_password_close_btn")
    nav.wait_gone("temp_password_text")
    assert _login_status(email, temporary) == 200


@pytest.mark.tc(id="TC_ACC_005", module=M, name="Deactivated employee cannot sign in", priority="P0", critical=True,
                steps="Deactivate; sign in", expected="Error, no session")
def test_deactivated_cannot_sign_in(fresh_app, admin):
    user = _new(admin)
    r = requests.patch(f"{admin.base}/api/auth/users/{user['id']}/", json={"is_active": False}, headers=admin.h, timeout=15)
    r.raise_for_status()
    _sign_in(fresh_app, user["email"], user["temporary_password"])
    assert LoginPage(fresh_app).error_text()
    assert not NavBar(fresh_app).visible()
