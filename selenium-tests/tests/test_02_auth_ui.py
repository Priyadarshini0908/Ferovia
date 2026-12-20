"""Login screen, real sign-in as each role, and the forced "set a new password" screen.

These run against the live site, so nothing here creates or changes an account (admin-added accounts are
covered by backend/core/test_accounts.py and web/tests/ui_accounts_smoke.js)."""
import pytest
from helpers import *
from selenium.webdriver.common.by import By

LOGIN_IDS = ["login_title_text", "login_subtitle_text", "login_email_input", "login_password_input", "login_submit_btn"]
SET_PASSWORD_IDS = ["set_password_title_text", "set_password_old_input", "set_password_new_input", "set_password_confirm_input",
                    "set_password_save_btn", "set_password_logout_btn"]


def test_login_page_offers_no_apk_download(fresh):
    """The college does not want an APK: the login page has no install QR code, no install text and no link to an .apk."""
    go(fresh, "login"); assert has(fresh, "login_title_text")
    assert not has(fresh, "login_qr_apk_img") and not has(fresh, "login_qr_apk_text")
    page = fresh.page_source.lower()
    assert "scan to install" not in page and ".apk" not in page and "ferovia-apk-qr" not in page


def test_login_page_still_shows_the_source_code_qr(fresh):
    go(fresh, "login"); assert has(fresh, "login_qr_source_img") and has(fresh, "login_qr_source_text")


@pytest.mark.parametrize("tid", LOGIN_IDS)
def test_login_element_present(fresh, tid):
    go(fresh, "login"); assert has(fresh, tid)


def test_password_field_is_masked(fresh):
    go(fresh, "login"); assert find(fresh, "login_password_input").get_attribute("type") == "password"


def test_email_field_type(fresh):
    go(fresh, "login"); assert find(fresh, "login_email_input").get_attribute("type") == "email"


def test_login_title_text(fresh):
    go(fresh, "login"); assert find(fresh, "login_title_text").text.lower() == "ferovia"   # shown as FEROVIA, the brand wordmark


def test_login_has_no_register_link(fresh):
    go(fresh, "login")
    assert has(fresh, "login_submit_btn") and absent(fresh, "login_register_btn") and "register" not in text(fresh).lower()


def test_register_route_has_no_registration_form(fresh):
    go(fresh, "register")
    assert has(fresh, "login_title_text") and absent(fresh, "register_title_text")


def test_registration_api_is_gone():
    r = api("POST", "api/auth/register/", json={"email": "nobody@example.com", "full_name": "N", "password": "Abcdef#12345", "password_confirm": "Abcdef#12345"})
    assert r.status_code == 404


@pytest.mark.parametrize("email,pw", [("", ""), ("nobody@example.com", ""), ("", "x"), ("not-an-email", "whatever1")])
def test_login_rejects_incomplete_or_invalid_input(fresh, email, pw):
    go(fresh, "login"); type_into(fresh, "login_email_input", email); type_into(fresh, "login_password_input", pw)
    click(fresh, "login_submit_btn")
    assert has(fresh, "login_error_banner") and "login" in hash_now(fresh)


@pytest.mark.critical
@pytest.mark.parametrize("role", ROLES)
def test_valid_login_reaches_dashboard(fresh, role):
    email, pw = CREDS[role]
    if not pw: pytest.skip("CI secrets missing: no credentials for " + role)
    go(fresh, "login"); type_into(fresh, "login_email_input", email); type_into(fresh, "login_password_input", pw)
    click(fresh, "login_submit_btn")
    assert has(fresh, "dashboard_title_text", 60) and "dashboard" in hash_now(fresh)


@pytest.mark.parametrize("role", ROLES)
def test_login_stores_tokens(fresh, role):
    go(fresh, "dashboard", role)
    assert fresh.execute_script("return !!localStorage.getItem('fa') && !!localStorage.getItem('fr')")


def _forced(driver, route="set-password"):
    """Show the app to a real session flagged as "temporary password" in this browser only (the server is not changed)."""
    go(driver, "dashboard", "qc")
    driver.get(BASE_URL + "config.js")
    driver.execute_script("const u=JSON.parse(localStorage.getItem('fu')||'{}');u.must_change_password=true;localStorage.setItem('fu',JSON.stringify(u));")
    driver.get(BASE_URL + "?v=selpw#/" + route)


@pytest.mark.parametrize("tid", SET_PASSWORD_IDS)
def test_set_password_element_present(fresh, tid):
    _forced(fresh); assert has(fresh, tid)


@pytest.mark.parametrize("route", ["dashboard", "batches", "alerts", "profile"])
def test_temporary_password_blocks_other_screens(fresh, route):
    _forced(fresh, route)
    assert has(fresh, "set_password_title_text") and absent(fresh, "nav_batches_tab")


@pytest.mark.parametrize("new,confirm,message", [("weakpassword", "weakpassword", "upper and lower"), ("Abcdef#12345", "Different#12345", "do not match")])
def test_set_password_checks_before_sending(fresh, new, confirm, message):
    _forced(fresh)
    for t, v in [("set_password_old_input", "anything"), ("set_password_new_input", new), ("set_password_confirm_input", confirm)]:
        type_into(fresh, t, v)
    click(fresh, "set_password_save_btn")
    assert message in find(fresh, "set_password_error_banner").text
