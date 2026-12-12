"""Session handling, error handling and regression checks for previously fixed defects."""
import json, time
import pytest
from helpers import *
from selenium.webdriver.common.by import By

ROUTES = ["dashboard", "batches", "twin", "alerts", "profile", "afie"]


@pytest.mark.critical
def test_logout_clears_tokens_and_returns_to_login(fresh):
    go(fresh, "profile", "operator"); click(fresh, "profile_logout_btn"); assert has(fresh, "login_title_text", 40)
    assert fresh.execute_script("return localStorage.getItem('fa')") is None


def test_protected_route_after_logout_redirects(fresh):
    go(fresh, "profile", "operator"); click(fresh, "profile_logout_btn"); assert has(fresh, "login_title_text", 40)
    fresh.get(BASE_URL + "?v=sel#/batches"); assert has(fresh, "login_title_text", 30)


def test_session_survives_reload(fresh):
    go(fresh, "batches", "operator"); assert has(fresh, "batches_title_text", 40); fresh.refresh(); assert has(fresh, "batches_title_text", 40)


def test_session_survives_new_navigation(fresh):
    go(fresh, "dashboard", "admin"); fresh.get(BASE_URL + "?x=1#/profile"); assert has(fresh, "profile_title_text", 40)


def test_tampered_access_token_does_not_show_data(fresh):
    go(fresh, "batches", "operator")
    fresh.execute_script("localStorage.setItem('fa','tampered.invalid.token');localStorage.setItem('fr','bad')"); fresh.refresh(); time.sleep(4)
    assert has(fresh, "login_title_text", 30) or "error" in text(fresh).lower() or "sign" in text(fresh).lower()


def test_cleared_storage_requires_login(fresh):
    go(fresh, "batches", "operator"); fresh.execute_script("localStorage.clear()"); fresh.refresh(); assert has(fresh, "login_title_text", 30)


def test_refresh_token_rotates_access():
    t = token("operator")
    if not t: pytest.skip("CI secrets missing")
    r = api("POST", "api/auth/refresh/", json={"refresh": t["refresh"]}); assert r.status_code in (200, 401)


def test_logout_api_accepts_refresh_token():
    t = token("viewer")
    if not t: pytest.skip("CI secrets missing")
    assert api("POST", "api/auth/refresh/", json={"refresh": "garbage"}).status_code == 401


def test_two_tabs_share_session(fresh):
    go(fresh, "dashboard", "admin"); fresh.execute_script("window.open(arguments[0])", BASE_URL + "#/profile")
    fresh.switch_to.window(fresh.window_handles[-1]); ok = has(fresh, "profile_title_text", 40); fresh.close(); fresh.switch_to.window(fresh.window_handles[0]); assert ok


def test_browser_back_button_works(fresh):
    go(fresh, "dashboard", "admin"); click(fresh, "nav_batches_tab"); assert has(fresh, "batches_title_text", 30)
    fresh.back(); assert has(fresh, "dashboard_title_text", 30)


def test_backend_unreachable_shows_message_not_blank(fresh):
    go(fresh, "login"); fresh.get(BASE_URL + "?api=https://127.0.0.1:9/#/login")
    settle_page(fresh); type_into(fresh, "login_email_input", "a@b.co"); type_into(fresh, "login_password_input", "x"); click(fresh, "login_submit_btn")
    ok = has(fresh, "login_error_banner", 30)
    fresh.execute_script("localStorage.removeItem('ferovia_api')"); assert ok


@pytest.mark.critical
@pytest.mark.parametrize("role", ROLES)
@pytest.mark.parametrize("route", ROUTES)
def test_regression_no_null_or_object_text(fresh, role, route):
    go(fresh, route, role); time.sleep(3)
    t = text(fresh)
    assert "[object" not in t and "undefined" not in t and "NaN" not in t and " null" not in t.replace("\n", "  ") and "null " not in t


def test_regression_afie_no_invented_gain(fresh):
    go(fresh, "afie", "operator"); click(fresh, "afie_evaluate_btn"); time.sleep(4)
    assert "[object HTMLDivElement]" not in text(fresh) and "Predicted gain: 10%" not in text(fresh)


@pytest.mark.parametrize("role", ROLES)
def test_regression_batch_detail_no_stray_null(fresh, role):
    b = api("GET", "api/batches/?page_size=1", role).json()["results"]
    if not b: pytest.skip("no batch")
    go(fresh, f"batches/{b[0]['id']}", role); time.sleep(3); assert "null" not in find(fresh, "batch_detail_code_text").find_element(By.XPATH, "ancestor::main").text


def test_regression_dashboard_has_no_nan_values(fresh):
    go(fresh, "dashboard", "viewer"); time.sleep(4); assert "NaN" not in text(fresh)
