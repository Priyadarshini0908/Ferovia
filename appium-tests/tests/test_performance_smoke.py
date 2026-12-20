"""Screen-load smoke timings. Thresholds are generous (CI emulators are slow); measured values are recorded in the report."""
import time

import pytest

from config import settings
from pages.screens import AfiePage, BatchesPage, DashboardPage, LoginPage, NavBar, TwinPage
from utils.tc import case

M = "Performance Smoke"


def _record(record_property, name, secs, limit):
    record_property("metric:seconds", round(secs, 3))
    record_property("metric:threshold_s", limit)
    assert secs <= limit, f"{name} took {secs:.2f}s (limit {limit}s)"


@pytest.mark.tc(id="TC_PERF_001", module=M, name="Cold start to login screen", priority="P1", expected="<= 20s")
def test_cold_start(driver, record_property):
    driver.terminate_app(settings.APP_PACKAGE)
    driver.execute_script("mobile: clearApp", {"appId": settings.APP_PACKAGE})
    t = time.perf_counter()
    driver.activate_app(settings.APP_PACKAGE)
    LoginPage(driver).wait_loaded()
    _record(record_property, "cold start", time.perf_counter() - t, 20)


@pytest.mark.tc(id="TC_PERF_002", module=M, name="Login to dashboard loaded", priority="P0", critical=True, expected="<= 12s")
def test_login_to_dashboard(fresh_app, record_property):
    p = LoginPage(fresh_app)
    p.type(p.EMAIL, settings.creds("admin")[0])
    p.type(p.PASSWORD, settings.creds("admin")[1])
    p.hide_keyboard()
    t = time.perf_counter()
    p.tap(p.SUBMIT)
    DashboardPage(fresh_app).wait_loaded()
    _record(record_property, "login->dashboard", time.perf_counter() - t, 12)


@pytest.mark.parametrize("tab,limit", [
    case(f"TC_PERF_{3 + i:03d}", M, f"Tab '{t}' loads its screen", t, lim, priority="P1", expected=f"<= {lim}s")
    for i, (t, lim) in enumerate([("batches", 10), ("twin", 5), ("afie", 5), ("alerts", 10), ("profile", 8), ("dashboard", 10)])
])
def test_tab_load(admin_app, record_property, tab, limit):
    nav = NavBar(admin_app)
    start = "twin" if tab == "dashboard" else "dashboard"
    nav.go(start)
    t = time.perf_counter()
    nav.go(tab)
    if tab == "batches":
        BatchesPage(admin_app).wait_loaded()
    if tab == "dashboard":
        DashboardPage(admin_app).wait_loaded()
    _record(record_property, f"tab {tab}", time.perf_counter() - t, limit)


@pytest.mark.tc(id="TC_PERF_009", module=M, name="Batch detail opens", priority="P1", expected="<= 8s")
def test_detail_open(admin_app, record_property):
    NavBar(admin_app).go("batches")
    page = BatchesPage(admin_app).wait_loaded()
    t = time.perf_counter()
    page.open_first()
    page.wait_visible("batch_detail_code_text", 20)
    _record(record_property, "detail", time.perf_counter() - t, 8)


@pytest.mark.tc(id="TC_PERF_010", module=M, name="Kinetic Simulator simulation round-trip", priority="P1", expected="<= 10s")
def test_twin_roundtrip(admin_app, record_property):
    NavBar(admin_app).go("twin")
    p = TwinPage(admin_app)
    p.scroll_to(p.RUN)   # finding the button is not part of the round trip
    t = time.perf_counter()
    p.run()
    p.wait_visible("twin_final_x_card", 30)
    _record(record_property, "simulate", time.perf_counter() - t, 10)


@pytest.mark.tc(id="TC_PERF_011", module=M, name="AFIE evaluation round-trip", priority="P1", expected="<= 8s")
def test_afie_roundtrip(admin_app, record_property):
    NavBar(admin_app).go("afie")
    p = AfiePage(admin_app)
    t = time.perf_counter()
    p.evaluate()
    p.wait_visible(p.OVERALL, 20)
    _record(record_property, "afie", time.perf_counter() - t, 8)


@pytest.mark.tc(id="TC_PERF_012", module=M, name="Search results update", priority="P1", expected="<= 8s")
def test_search_latency(admin_app, record_property, api):
    NavBar(admin_app).go("batches")
    page = BatchesPage(admin_app).wait_loaded()
    t = time.perf_counter()
    page.search("FERM-2026-001")
    page.wait_count(api.list_batches(search="FERM-2026-001")["count"])
    _record(record_property, "search", time.perf_counter() - t, 8)
