"""No screen changed on the night of 22 Dec scrolls sideways, for any of the four roles, at 320x568, 360x740 and landscape.

A desktop Chrome window will not go that narrow, so the viewport is emulated (as a phone has it, also with a classic scrollbar).
When it fails it names the elements that stick out, so the cause is visible in the report.
"""
import time

import pytest
from helpers import *
from selenium.webdriver.common.by import By

ROLES = ["engineer", "operator", "qc", "admin"]
SIZES = [("320x568", 320, 568), ("360x740", 360, 740), ("landscape", 740, 360)]
STICKING_OUT = """const w = window.innerWidth, out = [];
for (const e of document.querySelectorAll('body *')) { const r = e.getBoundingClientRect(); if (r.width && r.right > w + 1 && getComputedStyle(e).position !== 'fixed') { const a = e.closest('[data-testid]'); out.push((e.getAttribute('data-testid') || e.tagName + '.' + e.className) + ' in ' + (a ? a.getAttribute('data-testid') : '?') + ' right=' + Math.round(r.right) + ' "' + (e.textContent || '').slice(0, 40) + '"'); } }
return {page: document.documentElement.scrollWidth - w, out: out.slice(0, 6)}"""


def _batch(code):
    r = api("GET", f"api/batches/?search={code}", "admin").json()["results"]
    return next(b for b in r if b["batch_code"] == code)["id"]


def _screens():
    # (name, path, how to get the screen into the state worth checking)
    return [
        ("home", "dashboard", None),
        ("batches", "batches", None),
        ("batches-filters-open", "batches", lambda d: click(d, "batches_filter_toggle_btn")),
        ("batches-nothing-matches", "batches", lambda d: (type_into(d, "batches_search_input", "zzzz-no-such"), d.find_element(*by_tid("batches_search_input")).send_keys("\n"), has(d, "batches_empty_clear_btn", 20))),
        ("settings", "profile", None),
        ("alerts", "alerts", None),
        ("completed-overview-frozen-and-check-data", "B:FERM-2026-003", None),
        ("completed-process-record", "B:FERM-2026-003", lambda d: click(d, "batch_tab_process")),
        ("check-data-samples-highlighted", "B:FERM-2026-003", lambda d: (click(d, "batch_detail_check_data_link_btn") if has(d, "batch_detail_check_data_link_btn", 5) else None, time.sleep(1))),
        ("running-process", "B:FERM-2026-001", lambda d: click(d, "batch_tab_process")),
        ("planned-process-forms-disabled", "B:FERM-2026-005", lambda d: click(d, "batch_tab_process")),
        ("downstream-overview", "B:FERM-2026-009", None),
        ("released-overview", "B:FERM-2026-010", None),
        ("reopen-dialog", "B:FERM-2026-003", lambda d: (click(d, "batch_detail_reopen_btn") if has(d, "batch_detail_reopen_btn", 3) else None)),
    ]


@pytest.mark.parametrize("name,w,h", SIZES)
@pytest.mark.parametrize("role", ROLES)
@pytest.mark.parametrize("screen", [s[0] for s in _screens()])
def test_no_screen_scrolls_sideways(fresh, screen, role, name, w, h):
    _, path, prep = next(s for s in _screens() if s[0] == screen)
    if path.startswith("B:"):
        path = f"batches/{_batch(path[2:])}"
    go(fresh, path, role)
    assert has(fresh, "nav_dashboard_tab", 40)
    try:
        fresh.set_window_size(w, h + 120); time.sleep(0.4)
        fresh.execute_cdp_cmd("Emulation.setDeviceMetricsOverride", {"width": w, "height": h, "deviceScaleFactor": 1, "mobile": False}); time.sleep(0.8)
        if prep:
            if path.startswith("batches/"):
                has(fresh, "batch_detail_code_text", 40)
            prep(fresh); time.sleep(0.8)
        res = fresh.execute_script(STICKING_OUT)
        assert res["page"] <= 1, f"{screen} / {role} / {name}: the page scrolls sideways by {res['page']} px: {res['out']}"
    finally:
        fresh.execute_cdp_cmd("Emulation.clearDeviceMetricsOverride", {})


@pytest.mark.parametrize("role", ROLES)
@pytest.mark.parametrize("name,w,h", [("1280", 1280, 800), ("1440", 1440, 900)])
@pytest.mark.parametrize("screen", [s[0] for s in _screens()])
def test_no_screen_scrolls_sideways_on_a_desktop(fresh, screen, role, name, w, h):
    _, path, prep = next(s for s in _screens() if s[0] == screen)
    if path.startswith("B:"):
        path = f"batches/{_batch(path[2:])}"
    go(fresh, path, role); assert has(fresh, "nav_dashboard_tab", 40)
    fresh.set_window_size(w, h + 120); time.sleep(0.8)
    if prep:
        if path.startswith("batches/"):
            has(fresh, "batch_detail_code_text", 40)
        prep(fresh); time.sleep(0.8)
    res = fresh.execute_script(STICKING_OUT)
    assert res["page"] <= 1, f"{screen} / {role} / {name}: {res}"
