import pytest

from config import settings
from pages.screens import DashboardPage, LoginPage, NavBar, ProfilePage
from utils.api_client import ApiClient
from utils.tc import case

M = "Profile Management"


def _profile(app):
    NavBar(app).go("profile")
    return ProfilePage(app)


@pytest.fixture
def new_user(fresh_app):
    """A throwaway view-only employee (added through the API, password already set), signed in through the UI."""
    admin = ApiClient("admin")
    user = admin.create_employee()
    email, pw = user["email"], "Passw0rd!Appium234"
    admin.set_own_password(email, user["temporary_password"], pw)
    login = LoginPage(fresh_app)
    login.wait_loaded()
    login.login(email, pw)
    DashboardPage(fresh_app).wait_loaded()
    yield fresh_app, email, pw
    admin.delete_user(user["id"])


@pytest.mark.tc(id="TC_PROF_001", module=M, name="Profile shows the logged-in email", priority="P0", critical=True,
                expected="Email text contains admin email")
def test_shows_email(admin_app):
    p = _profile(admin_app)
    assert settings.creds("admin")[0] in p.text(p.EMAIL)


@pytest.mark.tc(id="TC_PROF_002", module=M, name="Profile form is pre-populated with the full name", priority="P1",
                expected="Full name input non-empty")
def test_prepopulated(admin_app, api):
    p = _profile(admin_app)
    name = api.profile()["full_name"]
    p._wait(15).until(lambda _: p.attr(p.FULLNAME, "text") == name)


@pytest.mark.tc(id="TC_PROF_003", module=M, name="Editing and saving the profile persists to backend", priority="P0", critical=True,
                steps="Change org+bio; Save", expected="Status message; API shows new values")
def test_save_profile(new_user):
    app, email, pw = new_user
    p = _profile(app)
    p.type(p.ORG, "Updated Org")
    p.type(p.BIO, "Bio written by Appium")
    p.hide_keyboard()
    p.tap(p.SAVE)
    assert "saved" in p.wait_visible(p.STATUS).text.lower()
    import requests
    tok = requests.post(f"{settings.API_BASE_URL}/api/auth/login/", json={"email": email, "password": pw}, timeout=15).json()["access"]
    prof = requests.get(f"{settings.API_BASE_URL}/api/auth/profile/", headers={"Authorization": f"Bearer {tok}"}, timeout=15).json()
    assert prof["organization"] == "Updated Org" and prof["bio"] == "Bio written by Appium"


@pytest.mark.tc(id="TC_PROF_004", module=M, name="Blank full name is rejected", priority="P0", critical=True,
                test_data="name=''", expected="Full name cannot be blank.")
def test_blank_name(new_user):
    app, *_ = new_user
    p = _profile(app)
    p.type(p.FULLNAME, "")
    p.hide_keyboard()
    p.tap(p.SAVE)
    assert "blank" in p.wait_visible(p.ERROR).text.lower()


@pytest.mark.tc(id="TC_PROF_005", module=M, name="Whitespace-only full name is rejected", priority="P1",
                test_data="name='   '", expected="Full name cannot be blank.")
def test_whitespace_name(new_user):
    app, *_ = new_user
    p = _profile(app)
    p.type(p.FULLNAME, "   ")
    p.hide_keyboard()
    p.tap(p.SAVE)
    assert "blank" in p.wait_visible(p.ERROR).text.lower()


@pytest.mark.parametrize("old,new,confirm,fragment", [
    case("TC_PROF_006", M, "Change password: mismatch rejected", "Passw0rd!234", "NewPassw0rd!1", "NewPassw0rd!2", "match", priority="P0", critical=True),
    case("TC_PROF_007", M, "Change password: too short rejected", "Passw0rd!234", "Ab1!xy", "Ab1!xy", "8", priority="P1"),
    case("TC_PROF_008", M, "Change password: wrong current password rejected", "WrongOld!999", "NewPassw0rd!1", "NewPassw0rd!1", "", priority="P0", critical=True),
    case("TC_PROF_009", M, "Change password: empty fields rejected", "", "", "", "", priority="P1"),
])
def test_change_password_invalid(new_user, old, new, confirm, fragment):
    app, *_ = new_user
    p = _profile(app)
    p.type(p.OLD, old)
    p.type(p.NEW, new)
    p.type(p.CONFIRM, confirm)
    p.hide_keyboard()
    p.tap(p.CHANGE_PW)
    assert fragment in p.wait_visible(p.ERROR).text.lower()


def _change_password(p, old, new):
    """Fill the three password fields, submit, and wait for the success message.
    If it does not come, fail with what the form actually holds (lengths only, never the values) and what the screen says."""
    steps = []

    def lengths():
        out = []
        for tag in (p.OLD, p.NEW, p.CONFIRM):
            try:
                out.append(str(len(p.wait_visible(tag, 2).text)))
            except Exception:
                out.append("-")
        return "/".join(out)   # old/new/confirm

    for tag, value in ((p.OLD, old), (p.NEW, new)):
        p.type(tag, value)
        steps.append(f"after typing {tag.split('_')[1]} ({len(value)} chars): old/new/confirm lengths {lengths()}")
    # the confirm field, one action at a time, to see which action puts a character into the new-password field
    p.scroll_to(p.CONFIRM)
    steps.append(f"scrolled to confirm: {lengths()}")
    el = p.wait_visible(p.CONFIRM)
    steps.append(f"found confirm: {lengths()}")
    el.click()
    steps.append(f"clicked confirm: {lengths()}")
    el.clear()
    steps.append(f"cleared confirm: {lengths()}")
    el.send_keys(new)
    steps.append(f"typed confirm: {lengths()}")
    typed_new = p.wait_visible(p.NEW).text
    p.hide_keyboard()
    p.tap(p.CHANGE_PW)
    try:
        return p.wait_visible(p.STATUS, 45).text.lower()   # password hashing on a busy CI runner can take longer than the default 20 s
    except Exception as exc:
        def length(tag):
            try:
                return len(p.wait_visible(tag, 3).text)
            except Exception:
                return "not visible"
        try:
            shown = p.wait_visible(p.ERROR, 3).text
        except Exception:
            shown = "no error banner"
        raise AssertionError(f"password change did not succeed: after typing [{'; '.join(steps)}]; new field read back as {typed_new!r}; field lengths old={length(p.OLD)} new={length(p.NEW)} (expected {len(new)}) "
                             f"confirm={length(p.CONFIRM)} (expected {len(new)}); screen says: {shown!r}") from exc


@pytest.mark.tc(id="TC_PROF_010", module=M, name="Change password succeeds and new password logs in", priority="P0", critical=True,
                steps="Change pw; logout; login with new pw", expected="Dashboard")
def test_change_password_success(new_user):
    app, email, old = new_user
    new_pw = "BrandNewPw!789"
    p = _profile(app)
    status = _change_password(p, old, new_pw)
    assert "updated" in status or "password" in status
    p.tap(p.LOGOUT)
    login = LoginPage(app).wait_loaded()
    login.login(email, new_pw)
    DashboardPage(app).wait_loaded()


@pytest.mark.tc(id="TC_PROF_011", module=M, name="Old password no longer works after change", priority="P0", critical=True,
                expected="Login with old password rejected")
def test_old_password_rejected(new_user):
    app, email, old = new_user
    new_pw = "AnotherPw!4567"
    p = _profile(app)
    _change_password(p, old, new_pw)
    p.tap(p.LOGOUT)
    login = LoginPage(app).wait_loaded()
    login.login(email, old)
    assert login.error_text()


@pytest.mark.tc(id="TC_PROF_012", module=M, name="Logout returns to the login screen", priority="P0", critical=True,
                expected="Login screen, nav hidden")
def test_logout(admin_app):
    p = _profile(admin_app)
    p.tap(p.LOGOUT)
    assert LoginPage(admin_app).wait_loaded().is_login_screen()
    assert not NavBar(admin_app).exists("nav_dashboard_tab")


@pytest.mark.tc(id="TC_PROF_013", module=M, name="Admin sees the user-management list with role buttons", priority="P1",
                expected="At least one role button")
def test_admin_users_list(admin_app):
    NavBar(admin_app).settings()
    p = ProfilePage(admin_app)
    p.scroll_to("profile_admin_users_card")
    assert p.is_visible("profile_admin_users_card", 10)
    assert p.is_visible("profile_roles_btn", 10)
    assert p.is_visible("profile_user_0_card", 10)
