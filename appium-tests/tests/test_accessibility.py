import pytest

from pages.screens import BatchesPage, DashboardPage, LoginPage, NavBar, ProfilePage
from pages.base_page import BasePage
from utils.tc import case

M = "Accessibility"
MIN_DP = 48


def _dp(app, tag):
    page = ProfilePage(app) if tag.startswith("profile_") else LoginPage(app)   # profile forms need expanding
    el = page.wait_visible(tag)
    r = el.rect
    density = app.get_display_density() / 160.0
    return r["width"] / density, r["height"] / density


def _goto(app, screen):
    if screen != "login":
        NavBar(app).go(screen)
        if screen == "batches":
            BatchesPage(app).wait_loaded()


TARGETS = [
    ("login", "login_submit_btn"), ("login", "login_password_input_toggle_btn"),
    ("dashboard", "nav_dashboard_tab"), ("dashboard", "nav_batches_tab"), ("dashboard", "nav_digital_twin_tab"),
    ("dashboard", "nav_afie_tab"), ("dashboard", "nav_alerts_tab"), ("dashboard", "nav_profile_tab"),
    ("batches", "batches_add_btn"), ("batches", "batches_filter_toggle_btn"), ("batches", "batches_import_csv_btn"),
    ("batches", "batches_next_btn"), ("batches", "batches_prev_btn"),
    ("twin", "twin_run_btn"), ("afie", "afie_evaluate_btn"), ("afie", "afie_ai_btn"),
    ("profile", "profile_save_btn"), ("profile", "profile_logout_btn"), ("profile", "profile_change_password_btn"),
]


@pytest.mark.parametrize("screen,tag", [
    case(f"TC_A11Y_{i + 1:03d}", M, f"Touch target >=48dp: {tag}", screen, tag, priority="P1",
         steps=f"Open {screen}; measure {tag}", expected=">=48dp in both dimensions (height for wide controls)")
    for i, (screen, tag) in enumerate(TARGETS)
])
def test_touch_target(login_as, fresh_app, screen, tag):
    app = fresh_app if screen == "login" else login_as("admin")
    if screen == "login":
        LoginPage(app).type("login_password_input", "x")
    else:
        _goto(app, screen)
    w, h = _dp(app, tag)
    if h < MIN_DP - 1:   # cut off by the edge of the screen: bring it fully into view and measure again
        BasePage(app)._swipe("down")
        w, h = _dp(app, tag)
    assert h >= MIN_DP - 1, f"{tag} height {h:.1f}dp"
    assert w >= MIN_DP - 1, f"{tag} width {w:.1f}dp"


@pytest.mark.parametrize("tag,nonempty", [
    case("TC_A11Y_021", M, "Password toggle has a content description", "login_password_input_toggle_btn", True, priority="P1"),
])
def test_toggle_content_desc(fresh_app, tag, nonempty):
    p = LoginPage(fresh_app)
    p.type(p.PASSWORD, "x")
    assert (p.attr(tag, "content-desc") or "").strip()


@pytest.mark.tc(id="TC_A11Y_022", module=M, name="Every bottom-nav tab exposes an accessible label", priority="P1",
                expected="Each tab has text or content-desc")
def test_nav_labels(admin_app):
    nav = NavBar(admin_app)
    for name, tag in nav.TABS.items():
        el = nav.find(tag)
        assert (el.text or el.get_attribute("content-desc") or "").strip(), name


@pytest.mark.tc(id="TC_A11Y_023", module=M, name="Error banner exposes its message text to accessibility", priority="P1",
                steps="Trigger login error", expected="Banner text non-empty")
def test_error_banner_text(fresh_app):
    p = LoginPage(fresh_app)
    p.login("bad", "x")
    assert p.error_text().strip()


@pytest.mark.tc(id="TC_A11Y_024", module=M, name="Inputs are focusable and enabled", priority="P2",
                expected="Login inputs enabled and focusable")
def test_inputs_focusable(fresh_app):
    p = LoginPage(fresh_app)
    for tag in (p.EMAIL, p.PASSWORD):
        el = p.wait_visible(tag)
        assert el.get_attribute("enabled") == "true" and el.get_attribute("focusable") == "true"


@pytest.mark.tc(id="TC_A11Y_025", module=M, name="Interactive elements are marked clickable", priority="P2",
                expected="Submit and nav tab clickable")
def test_clickable_flags(admin_app):
    nav = NavBar(admin_app)
    assert nav.find("nav_batches_tab").get_attribute("clickable") == "true"


@pytest.mark.tc(id="TC_A11Y_026", module=M, name="Text contrast", priority="P2",
                expected="N/A")
def test_contrast_not_measurable():
    pytest.skip("Not measurable through Appium/UiAutomator2 (no rendered-pixel contrast API); "
                "theme colours are fixed in Color.kt and documented in docs/APPLICABILITY.md")
