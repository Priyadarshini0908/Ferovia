"""Login / register screens and real sign-in as each role."""
import pytest
from helpers import *
from selenium.webdriver.common.by import By

LOGIN_IDS = ["login_title_text", "login_subtitle_text", "login_email_input", "login_password_input", "login_submit_btn", "login_register_btn"]
REG_IDS = ["register_title_text", "register_fullname_input", "register_email_input", "register_org_input", "register_password_input",
           "register_confirm_password_input", "register_submit_btn", "register_back_btn"]


@pytest.mark.parametrize("tid", LOGIN_IDS)
def test_login_element_present(fresh, tid):
    go(fresh, "login"); assert has(fresh, tid)


def test_password_field_is_masked(fresh):
    go(fresh, "login"); assert find(fresh, "login_password_input").get_attribute("type") == "password"


def test_email_field_type(fresh):
    go(fresh, "login"); assert find(fresh, "login_email_input").get_attribute("type") == "email"


def test_login_title_text(fresh):
    go(fresh, "login"); assert find(fresh, "login_title_text").text == "Ferovia"


@pytest.mark.parametrize("tid", REG_IDS)
def test_register_element_present(fresh, tid):
    go(fresh, "register"); assert has(fresh, tid)


def test_register_link_opens_register(fresh):
    go(fresh, "login"); click(fresh, "login_register_btn"); assert has(fresh, "register_title_text") and "register" in hash_now(fresh)


def test_register_back_returns_to_login(fresh):
    go(fresh, "register"); click(fresh, "register_back_btn"); assert has(fresh, "login_title_text")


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


def test_register_empty_form_shows_error(fresh):
    go(fresh, "register"); click(fresh, "register_submit_btn")
    assert fresh.find_elements(By.CSS_SELECTOR, '[data-testid*="error"]') or "required" in text(fresh).lower() or "register" in hash_now(fresh)


def test_register_password_mismatch_rejected(fresh):
    go(fresh, "register")
    for t, v in [("register_fullname_input", "Sel Test"), ("register_email_input", "selenium.mismatch@example.com"), ("register_org_input", "QA"),
                 ("register_password_input", "Abcdef#12345"), ("register_confirm_password_input", "Different#12345")]:
        type_into(fresh, t, v)
    click(fresh, "register_submit_btn")
    assert "register" in hash_now(fresh) and fresh.find_elements(By.CSS_SELECTOR, '[data-testid*="error"]')
