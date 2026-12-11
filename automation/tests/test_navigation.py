import itertools

import pytest

from automation.pages.screens import BatchDetailPage, BatchFormPage, BatchesPage, NavBar
from automation.utils.tc import case

M = "Navigation"
TABS = ["dashboard", "batches", "twin", "afie", "alerts", "profile"]

_pairs = [(a, b) for a, b in itertools.permutations(TABS, 2)]
_PARAMS = [case(f"TC_NAV_{i + 1:03d}", M, f"Navigate {a} -> {b}", a, b, priority="P0" if a == "dashboard" else "P1",
                critical=(a == "dashboard"), steps=f"From {a} tab tap {b} tab", expected=f"{b} title visible")
           for i, (a, b) in enumerate(_pairs)]  # 30 distinct transitions


@pytest.mark.parametrize("src,dst", _PARAMS)
def test_tab_transition(admin_app, src, dst):
    nav = NavBar(admin_app)
    if src != "dashboard":
        nav.go(src)
    nav.go(dst)
    assert nav.is_visible(nav.TITLES[dst])


@pytest.mark.parametrize("tab", [
    case(f"TC_NAV_{31 + i:03d}", M, f"Bottom bar visible on {t}", t, priority="P1")
    for i, t in enumerate(TABS)
])
def test_bottom_bar_visible(admin_app, tab):
    nav = NavBar(admin_app)
    nav.go(tab)
    for t in TABS:
        assert nav.is_visible(nav.TABS[t]), t


@pytest.mark.tc(id="TC_NAV_037", module=M, name="Default start tab after login is Dashboard", priority="P0", critical=True,
                expected="Dashboard title")
def test_default_tab(admin_app):
    assert NavBar(admin_app).is_visible("dashboard_title_text")


@pytest.mark.tc(id="TC_NAV_038", module=M, name="Batch detail opens from list and Back returns to list", priority="P0", critical=True,
                steps="Open first batch; tap Back", expected="Batches list shown")
def test_detail_back(admin_app):
    NavBar(admin_app).go("batches")
    BatchesPage(admin_app).wait_loaded().open_first()
    d = BatchDetailPage(admin_app).wait_loaded()
    d.tap(d.BACK)
    assert d.is_visible("batches_title_text")


@pytest.mark.tc(id="TC_NAV_039", module=M, name="Bottom bar hidden on batch detail", priority="P1", expected="Nav hidden")
def test_bar_hidden_detail(admin_app):
    NavBar(admin_app).go("batches")
    BatchesPage(admin_app).wait_loaded().open_first()
    d = BatchDetailPage(admin_app).wait_loaded()
    assert not d.exists("nav_dashboard_tab")


@pytest.mark.tc(id="TC_NAV_040", module=M, name="Add opens the batch form; Cancel returns", priority="P0", critical=True,
                expected="Form then list")
def test_add_cancel(admin_app):
    NavBar(admin_app).go("batches")
    b = BatchesPage(admin_app).wait_loaded()
    b.tap(b.ADD)
    f = BatchFormPage(admin_app).wait_loaded()
    f.tap(f.CANCEL)
    assert b.is_visible("batches_title_text")


@pytest.mark.tc(id="TC_NAV_041", module=M, name="System back from batch form returns to list", priority="P2", expected="List visible")
def test_system_back_form(admin_app):
    NavBar(admin_app).go("batches")
    b = BatchesPage(admin_app).wait_loaded()
    b.tap(b.ADD)
    BatchFormPage(admin_app).wait_loaded()
    admin_app.back()
    assert b.is_visible("batches_title_text")


@pytest.mark.tc(id="TC_NAV_042", module=M, name="Selected tab survives opening/closing a detail screen", priority="P2",
                expected="Back on batches list, not dashboard")
def test_tab_state_preserved(admin_app):
    NavBar(admin_app).go("batches")
    BatchesPage(admin_app).wait_loaded().open_first()
    d = BatchDetailPage(admin_app).wait_loaded()
    d.back()
    assert d.is_visible("batches_title_text")


@pytest.mark.tc(id="TC_NAV_043", module=M, name="Rapid tab switching ends on the last tab", priority="P2",
                steps="Tap 6 tabs quickly", expected="Profile visible, app alive")
def test_rapid_switch(admin_app):
    nav = NavBar(admin_app)
    for t in TABS:
        nav.tap(nav.TABS[t])
    assert nav.wait_visible(nav.TITLES["profile"])
