"""Overview matches the phone app (stepper, header card, six tiles, yield and quality, open alerts); no Digital ID badge; the dark signature
box; Settings lists Organism presets, Alert thresholds and Sample defaults by permission; a wide screen gets a side navigation and uses the
width; Home shows at most five tasks with a View all link; no character the font cannot draw."""
import os
import re

import pytest
from helpers import *
from selenium.webdriver.common.by import By
from test_07_batch_crud_forms import PFX, _api_create, clean_after  # noqa: F401

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
WIDE = [("1280", 1280, 900), ("1440", 1440, 900)]
SMALL = [("320x568", 320, 568), ("360x740", 360, 740), ("landscape 740x360", 740, 360)]


def _overview(d, role="admin"):
    b = _api_create()
    go(d, f"batches/{b['id']}", role); assert has(d, "batch_detail_code_text", 40)
    assert has(d, "batch_detail_header_card", 30)
    return b


def test_overview_has_stepper_header_six_tiles_yield_and_alerts(fresh):
    _overview(fresh)
    for tid in ("batch_detail_stepper", "batch_detail_header_card", "batch_detail_tiles", "batch_detail_kpi_title_text", "batch_detail_kpi_panel", "batch_detail_alerts_title_text"):
        assert has(fresh, tid, 20), tid
    for tid in ("temp", "ph", "do", "volume", "metrics", "product"):
        assert has(fresh, f"batch_detail_{tid}_text", 10), tid
    assert len(find(fresh, "batch_detail_tiles").find_elements(By.CSS_SELECTOR, ".tile")) == 6
    assert "Yield and quality" in find(fresh, "batch_detail_kpi_title_text").text
    assert "Dissolved oxygen" in find(fresh, "batch_detail_do_text").text and "O₂" not in find(fresh, "batch_detail_do_text").text


@pytest.mark.parametrize("name,w,h", SMALL + WIDE)
def test_overview_does_not_overflow(fresh, name, w, h):
    _overview(fresh)
    fresh.set_window_size(w, h + 120); time.sleep(0.8)
    assert fresh.execute_script("return document.documentElement.scrollWidth - window.innerWidth") <= 1, name


@pytest.mark.parametrize("name,w,h", WIDE)
def test_wide_screen_has_a_side_navigation_and_uses_the_width(fresh, name, w, h):
    _overview(fresh)
    fresh.set_window_size(w, h + 120); time.sleep(0.8)
    nav = fresh.execute_script("const r=document.querySelector('nav.nav').getBoundingClientRect(); return {l:r.left,t:r.top,w:r.width,h:r.height,vh:window.innerHeight}")
    assert nav["l"] <= 1 and nav["t"] <= 1 and 150 <= nav["w"] <= 280, f"not a side navigation: {nav}"
    assert nav["h"] >= nav["vh"] - 2, f"the side navigation does not run the full height: {nav}"
    items = fresh.execute_script("return [...document.querySelectorAll('nav.nav button[data-testid^=nav_]')].map(b=>{const r=b.getBoundingClientRect();return [r.left,r.top,r.width]})")
    assert len(items) == 4 and all(i[0] >= 0 and i[2] > 120 for i in items) and items == sorted(items, key=lambda i: i[1]), items   # stacked, not in a row
    main = fresh.execute_script("const r=document.querySelector('main.shell > *:nth-child(2)').getBoundingClientRect(); return {l:r.left,w:r.width}")
    assert main["l"] >= nav["w"] - 2, f"content sits under the navigation: {main}"
    assert main["w"] >= w - nav["w"] - 170, f"content does not use the width: {main}"
    tiles = fresh.execute_script("return new Set([...document.querySelectorAll('.tile')].map(t=>Math.round(t.getBoundingClientRect().top))).size")
    assert tiles == 1, "the six tiles should sit in one row on a wide screen"


@pytest.mark.parametrize("name,w,h", [("phone", 390, 800), ("landscape", 740, 360)])
def test_narrow_screens_keep_the_bottom_navigation(fresh, name, w, h):
    _overview(fresh)
    fresh.set_window_size(w, h + 120); time.sleep(0.8)
    nav = fresh.execute_script("const r=document.querySelector('nav.nav').getBoundingClientRect(); return {t:r.top,h:r.height,vh:window.innerHeight,w:r.width,vw:window.innerWidth}")
    assert nav["t"] > nav["vh"] / 2 and nav["w"] >= nav["vw"] - 20, nav


@pytest.mark.parametrize("role", ["engineer", "operator", "qc", "admin"])
@pytest.mark.parametrize("name,w,h", [("1280", 1280, 800), ("1440", 1440, 900)])
def test_wide_sidebar_holds_logo_user_sync_theme_and_version_and_the_top_bar_is_gone(fresh, role, name, w, h):
    go(fresh, "dashboard", role); assert has(fresh, "nav_dashboard_tab", 40)
    fresh.set_window_size(w, h + 120); time.sleep(0.8)
    nav = fresh.execute_script("const r=document.querySelector('nav.nav').getBoundingClientRect(); return {l:r.left,t:r.top,r:r.right,b:r.bottom,vh:window.innerHeight}")
    for tid in ("app_wordmark", "side_user_name_text", "side_role_badge", "side_logout_btn", "sync_status_text", "theme_toggle_btn", "side_version_text"):
        box = fresh.execute_script("const e=document.querySelector(`[data-testid=${arguments[0]}]`); if(!e) return null; const r=e.getBoundingClientRect(); return {l:r.left,t:r.top,r:r.right,b:r.bottom,w:r.width,h:r.height}", tid)
        assert box and box["w"] > 0 and box["h"] > 0, f"{tid} is not shown in the sidebar"
        assert box["l"] >= nav["l"] - 1 and box["r"] <= nav["r"] + 1 and box["t"] >= nav["t"] - 1 and box["b"] <= nav["vh"] + 1, (tid, box, nav)
    assert fresh.execute_script("return getComputedStyle(document.querySelector('.topbar')).display") == "none"      # nothing useful is left in the top bar
    me = api("GET", "api/auth/profile/", role).json()
    assert (me["full_name"] or me["email"]) in find(fresh, "side_user_name_text").text and find(fresh, "side_role_badge").text.strip()
    assert fresh.execute_script("return document.documentElement.scrollWidth - window.innerWidth") <= 1


@pytest.mark.parametrize("name,w,h", [("320", 320, 568), ("360", 360, 740), ("landscape", 740, 360)])
def test_phone_layout_keeps_the_top_bar_and_has_no_sidebar_footer(fresh, name, w, h):
    go(fresh, "dashboard", "operator"); assert has(fresh, "nav_dashboard_tab", 40)
    fresh.set_window_size(w, h + 120); time.sleep(0.8)
    fresh.execute_cdp_cmd("Emulation.setDeviceMetricsOverride", {"width": w, "height": h, "deviceScaleFactor": 1, "mobile": False}); time.sleep(0.8)   # a desktop window will not go this narrow
    try:
        assert fresh.execute_script("return getComputedStyle(document.querySelector('.topbar')).display") != "none"
        assert fresh.execute_script("return !!document.querySelector('.topbar [data-testid=app_wordmark]') && !!document.querySelector('.topbar [data-testid=theme_toggle_btn]') && !!document.querySelector('.topbar [data-testid=sync_status_text]')")
        assert fresh.execute_script("return getComputedStyle(document.querySelector('.side-foot')).display") == "none"
        assert fresh.execute_script("return document.documentElement.scrollWidth - window.innerWidth") <= 1
    finally:
        fresh.execute_cdp_cmd("Emulation.clearDeviceMetricsOverride", {})


def test_the_sidebar_chrome_moves_back_to_the_top_bar_when_the_window_gets_narrow(fresh):
    go(fresh, "dashboard", "admin"); assert has(fresh, "nav_dashboard_tab", 40)
    fresh.set_window_size(1280, 920); time.sleep(0.8)
    assert fresh.execute_script("return !!document.querySelector('nav .side-brand [data-testid=app_wordmark]')")
    fresh.set_window_size(500, 920); time.sleep(0.8)
    assert fresh.execute_script("return !!document.querySelector('.topbar [data-testid=app_wordmark]') && !!document.querySelector('.topbar [data-testid=theme_toggle_btn]')")


def test_no_digital_id_badge_but_the_employee_id_is_shown(fresh):
    go(fresh, "profile", "admin"); assert has(fresh, "profile_header_card", 40)
    assert absent(fresh, "profile_id_badge", 0.5) and absent(fresh, "profile_qr_code", 0.5)
    assert "FRV-0001" in find(fresh, "profile_employee_id_text").text
    assert "DIGITAL ID" not in fresh.find_element(By.CSS_SELECTOR, "main.shell").text.upper()
    # shown once (in the card at the top), not repeated in the details block below it
    page = fresh.find_element(By.CSS_SELECTOR, "main.shell").text
    assert len(fresh.find_elements(By.CSS_SELECTOR, '[data-testid="profile_employee_id_text"]')) == 1
    assert page.count("FRV-0001") == 1 and page.upper().count("EMPLOYEE ID") == 1, page


STAT_NEEDS = {"batches": "batch.create", "samples": "sample.manage", "verified": "qc.verify", "alerts": "alert.acknowledge", "reports": "report.generate"}
STAT_KEY = {"batches": "batches", "samples": "samples", "verified": "samples_verified", "alerts": "alerts_handled", "reports": "reports"}


@pytest.mark.parametrize("role", ["engineer", "operator", "qc", "admin"])
def test_profile_for_every_role_says_the_role_once_and_shows_real_counters(fresh, role):
    go(fresh, "profile", role); assert has(fresh, "profile_header_card", 40)
    head = find(fresh, "profile_header_card").text.lower()
    assert [l.strip() for l in head.splitlines()].count(TITLE[role]) == 1, head                          # the role is said once in the card (badge), not as badge + sentence + designation
    page = fresh.find_element(By.CSS_SELECTOR, "main.shell").text
    assert page.count("FRV-") == 1                                      # Employee ID once
    perms = api("GET", "api/auth/profile/", role).json()["permissions"]
    stats = api("GET", "api/auth/stats/", role).json()
    assert has(fresh, "profile_stat_batches_text", 40)
    for k, need in STAT_NEEDS.items():
        shown = find(fresh, f"profile_stat_{k}_text").text
        assert shown == (str(stats[STAT_KEY[k]]) if need in perms else "–"), (role, k, shown, stats)
    summary = find(fresh, "profile_summary_card").text
    for label in ("Designation", "Department", "Employee ID", "Batches created"):
        assert label not in summary, (label, summary)                   # these live in the card at the top, not repeated below


def test_signature_box_fits_the_dark_theme_and_has_a_hint(fresh):
    go(fresh, "profile", "admin"); assert has(fresh, "profile_signature_canvas", 40)
    css = fresh.execute_script("const w=document.querySelector('.sig-wrap'); const c=getComputedStyle(w); return {bg:c.backgroundColor, bw:c.borderTopWidth, bs:c.borderTopStyle}")
    assert css["bg"] not in ("rgb(255, 255, 255)", "#fff", "white"), f"still a white box: {css}"
    assert css["bs"] != "none" and float(css["bw"].replace("px", "")) >= 1.5, f"no visible border: {css}"
    assert "draw your signature here" in find(fresh, "profile_signature_hint_text").text.lower()
    assert has(fresh, "profile_stat_batches_text", 40)   # the profile draws, fetches its data, then draws again: draw on the final canvas, not one about to be replaced
    assert has(fresh, "profile_signature_canvas", 40)
    fresh.execute_script("const c=document.querySelector('[data-testid=profile_signature_canvas]'); const r=c.getBoundingClientRect();"
                         "for (const [t,x] of [['pointerdown',20],['pointermove',60],['pointerup',60]]) c.dispatchEvent(new PointerEvent(t,{clientX:r.left+x,clientY:r.top+40,pointerId:1,bubbles:true}));")
    wait(fresh, 10).until(lambda d: not find(d, "profile_signature_hint_text").is_displayed(), "the hint should disappear once you draw")


@pytest.mark.parametrize("role,thresholds,defaults", [("admin", True, True), ("engineer", True, False), ("operator", False, False), ("qc", False, False)])
def test_settings_lists_presets_thresholds_and_defaults_by_permission(fresh, role, thresholds, defaults):
    go(fresh, "profile", role); assert has(fresh, "settings_about_title_text", 40)
    assert (not absent(fresh, "profile_thresholds_btn", 1)) == thresholds
    assert (not absent(fresh, "profile_sample_defaults_btn", 1)) == defaults


def test_thresholds_page_shows_only_the_limits_and_defaults_page_only_the_od_factor(fresh):
    go(fresh, "organisms/thresholds", "admin"); assert has(fresh, "organisms_item_0_card", 40)
    assert find(fresh, "organisms_title_text").text == "Alert thresholds"
    for k in ("t_min", "t_max", "ph_min", "ph_max", "do_min"):
        assert has(fresh, f"organisms_item_0_{k}_input", 5), k
    assert absent(fresh, "organisms_item_0_mu_max_input", 0.5)
    go(fresh, "organisms/defaults", "admin"); assert has(fresh, "organisms_item_0_gdcw_per_od_input", 40)
    assert find(fresh, "organisms_title_text").text == "Sample defaults" and absent(fresh, "organisms_item_0_t_min_input", 0.5)


def test_home_shows_at_most_five_tasks_with_a_view_all_link(fresh):
    for _ in range(7):
        _api_create()                                   # seven more planned batches: plenty of tasks
    go(fresh, "dashboard", "admin"); assert has(fresh, "home_tasks_title_text", 40)
    assert wait(fresh, 30).until(lambda d: len(d.find_elements(By.CSS_SELECTOR, '[data-testid^="home_task_"][data-testid$="_card"]')) >= 1)
    cards = fresh.find_elements(By.CSS_SELECTOR, '[data-testid^="home_task_"][data-testid$="_card"]')
    assert len(cards) == 5, len(cards)
    click(fresh, "home_tasks_view_all_btn")
    assert has(fresh, "tasks_title_text", 30)
    assert wait(fresh, 30).until(lambda d: len(d.find_elements(By.CSS_SELECTOR, '[data-testid^="tasks_item_"][data-testid$="_card"]')) > 5)


def test_the_first_task_is_the_most_urgent(fresh):
    go(fresh, "dashboard", "admin"); assert has(fresh, "home_tasks_title_text", 40)
    assert has(fresh, "home_task_0_card", 30)
    # the urgency order is alerts, live runs, release blockers, downstream, QC, completing, starting, preparing
    texts = [e.text.split("\n")[0] for e in fresh.find_elements(By.CSS_SELECTOR, '[data-testid^="home_task_"][data-testid$="_card"]')]
    rank = lambda t: 0 if t.startswith("Acknowledge") else 1 if t.startswith(("Enter readings", "Resume")) else 2 if t.startswith(("Release", "Enter final")) else 3 if "downstream" in t.lower() else 4 if t.startswith("Verify") else 5 if t.startswith("Complete") else 6 if t.startswith("Start") else 7
    assert [rank(t) for t in texts] == sorted(rank(t) for t in texts), texts


def test_upstream_checklist_uses_drawn_boxes_not_font_glyphs(fresh):
    b = _api_create()
    go(fresh, f"batches/{b['id']}", "admin"); assert has(fresh, "batch_detail_code_text", 40)
    click(fresh, "batch_tab_process"); assert has(fresh, "batch_tab_process_panel", 30)
    wait(fresh, 30).until(lambda d: len(d.find_elements(By.CSS_SELECTOR, ".cb")) >= 5)   # the checklist loads after the panel on a slow (live) server
    boxes = fresh.find_elements(By.CSS_SELECTOR, ".cb")
    assert len(boxes) >= 5 and not any(c in fresh.find_element(By.CSS_SELECTOR, "main.shell").text for c in "☑☐")


# --- characters the bundled font (Poppins) cannot draw show as empty boxes: none may be in the UI text ---
OK_EXTRA = set("–—‘’‚“”„†‡•…‰‹›€™−≤≥≈≠∞√∑∂∆")   # the non-Latin-1 characters Poppins really contains
SOURCES = ["web/app.js", "web/styles.css", "web/index.html"]


def _bad_chars(path):
    text = open(os.path.join(ROOT, path), encoding="utf-8").read()
    # drawn by the font: Latin-1, general punctuation Poppins has, and a few maths signs
    return sorted({c for c in text if ord(c) > 0xFF and c not in OK_EXTRA})


@pytest.mark.parametrize("path", SOURCES)
def test_web_source_has_no_character_the_font_cannot_draw(path):
    assert _bad_chars(path) == [], f"{path} contains characters that render as empty boxes: {_bad_chars(path)}"


def test_phone_app_source_has_no_character_the_font_cannot_draw():
    bad = {}
    for base, _d, files in os.walk(os.path.join(ROOT, "flutter_app", "lib")):
        for f in files:
            if f.endswith(".dart"):
                p = os.path.relpath(os.path.join(base, f), ROOT)
                b = _bad_chars(p)
                if b:
                    bad[p] = b
    assert bad == {}, f"characters the font cannot draw: {bad}"


def test_pdf_report_source_has_only_characters_the_pdf_fonts_can_draw():
    winansi_extra = set("–—‘’“”•…€™‹›")
    for f in ("backend/batches/report.py", "backend/batches/report_lifecycle.py"):
        text = open(os.path.join(ROOT, f), encoding="utf-8").read()
        bad = sorted({c for c in text if ord(c) > 0xFF and c not in winansi_extra})
        assert bad == [], f"{f}: {bad}"
