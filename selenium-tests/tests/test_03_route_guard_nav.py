"""Route guards (signed out) and role-aware navigation."""
import pytest
from helpers import *
from selenium.webdriver.common.by import By

PROTECTED = ["dashboard", "batches", "batches/new", "batches/1", "twin", "afie", "alerts", "profile", "organisms", "batches/1/edit"]
TABS = {"dashboard": "nav_dashboard_tab", "batches": "nav_batches_tab",
        "alerts": "nav_alerts_tab", "profile": "nav_profile_tab"}
TITLES = {"dashboard": "dashboard_title_text", "batches": "batches_title_text", "twin": "twin_title_text", "afie": "afie_title_text",
          "alerts": "alerts_title_text", "profile": "profile_title_text"}


@pytest.mark.critical
@pytest.mark.parametrize("route", PROTECTED)
def test_signed_out_user_is_redirected_to_login(fresh, route):
    go(fresh, route); assert has(fresh, "login_title_text") and "login" in hash_now(fresh)


@pytest.mark.parametrize("route", PROTECTED)
def test_signed_out_user_sees_no_app_nav(fresh, route):
    go(fresh, route); assert absent(fresh, "nav_dashboard_tab", 1.0)


@pytest.mark.critical
@pytest.mark.parametrize("role", ["admin", "engineer"])
def test_simulator_page_for_privileged_roles(fresh, role):
    go(fresh, "twin", role); assert has(fresh, TITLES["twin"], 40)


@pytest.mark.parametrize("role", ["operator", "qc"])
def test_without_simulator_permission_cannot_open_it(fresh, role):
    go(fresh, "twin", role); assert has(fresh, "dashboard_title_text", 40) and "twin" not in hash_now(fresh)


@pytest.mark.parametrize("role", ROLES)
@pytest.mark.parametrize("route", ["dashboard", "batches", "alerts", "profile"])
def test_route_renders_for_every_role(fresh, role, route):
    go(fresh, route, role); assert has(fresh, TITLES[route], 40)


@pytest.mark.parametrize("role", ["admin", "engineer"])
def test_afie_page_for_privileged_roles(fresh, role):
    go(fresh, "afie", role); assert has(fresh, "afie_title_text", 40)


@pytest.mark.parametrize("role", ["operator", "qc"])
def test_without_ai_permission_cannot_open_afie(fresh, role):
    go(fresh, "afie", role); assert has(fresh, "dashboard_title_text", 40) and "afie" not in hash_now(fresh)


@pytest.mark.parametrize("role,tab", [(r, t) for r in ROLES for t in TABS])
def test_nav_tab_visibility_by_role(fresh, role, tab):
    # the navigation is Home, Batches, Alerts, Settings for everyone
    go(fresh, "dashboard", role); assert has(fresh, "nav_dashboard_tab", 40)
    assert fresh.find_elements(By.CSS_SELECTOR, f'[data-testid="{TABS[tab]}"]')


@pytest.mark.parametrize("role", ROLES)
@pytest.mark.parametrize("tid", ["nav_digital_twin_tab", "nav_afie_tab"])
def test_simulator_and_afie_are_not_in_the_navigation(fresh, role, tid):
    # they live in the Analysis tab of a batch now
    go(fresh, "dashboard", role); assert has(fresh, "nav_dashboard_tab", 40)
    assert not fresh.find_elements(By.CSS_SELECTOR, f'[data-testid="{tid}"]')


@pytest.mark.parametrize("tab", ["batches", "alerts", "profile"])
def test_clicking_nav_tab_changes_route(fresh, tab):
    go(fresh, "dashboard", "admin"); click(fresh, TABS[tab]); assert has(fresh, TITLES[tab], 40) and tab in hash_now(fresh)


def test_unknown_route_falls_back_to_dashboard(fresh):
    go(fresh, "no-such-route-xyz", "admin"); assert has(fresh, "dashboard_title_text", 40)


@pytest.mark.parametrize("role", ["operator", "qc"])
def test_organisms_needs_permission(fresh, role):
    go(fresh, "organisms", role); assert has(fresh, "profile_title_text", 40)


def test_organisms_admin_allowed(fresh):
    go(fresh, "organisms", "admin"); assert has(fresh, "organisms_title_text", 40)


@pytest.mark.parametrize("role", ["operator", "qc"])
def test_without_create_permission_cannot_open_new_batch_form(fresh, role):
    go(fresh, "batches/new", role); assert has(fresh, "batches_title_text", 40) and absent(fresh, "batch_form_title_text", 1)


@pytest.mark.parametrize("role", ["admin", "engineer"])
def test_writer_can_open_new_batch_form(fresh, role):
    go(fresh, "batches/new", role); assert has(fresh, "batch_form_title_text", 40)


@pytest.mark.parametrize("role", ["operator", "qc", "engineer"])
def test_roles_page_needs_user_manage(fresh, role):
    go(fresh, "roles", role); assert has(fresh, "profile_title_text", 40) and absent(fresh, "roles_title_text", 1)


def test_roles_page_for_admin(fresh):
    go(fresh, "roles", "admin"); assert has(fresh, "roles_title_text", 40) and has(fresh, "roles_table", 40)
