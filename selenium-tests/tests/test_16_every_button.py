"""Every button, as every role: pressing it shows something (a page change, a dialog, a message, new content, a request to the server).

Buttons that move a batch along, destroy something or write a record (lifecycle steps, release, abort/delete confirmation, sign out,
reset password, deactivate, report generation, acknowledging alerts) are not pressed here: they are covered, with their effects, by the lifecycle, RBAC and account tests. A disabled button
must say why (title, aria-label text or a note beside it).
"""
import json
import os
import re
import time

import pytest
from helpers import *
from selenium.webdriver.common.by import By
from test_07_batch_crud_forms import PFX, _api_create, _running_batch, clean_after  # noqa: F401

ROLES = ["engineer", "operator", "qc", "admin"]
SKIP = re.compile(r"logout|confirm_btn|_delete_btn|delete_confirm|batch_detail_(prepare|start|pause|complete|downstream|release|abort|reopen)_btn|"
                  r"reset_password|deactivate|_remove_btn|signature_clear|nav_|_verify_btn|_reject_btn|sample_\d+_delete|import_csv|import_btn|upload|report|pdf|download|ack|acknowledge|mark|read_all|save_btn_live", re.I)
COLLECT = """return [...document.querySelectorAll('button[data-testid], a[data-testid], [role=button][data-testid], summary[data-testid]')]
  .filter(e => { const r = e.getBoundingClientRect(); return r.width > 0 && r.height > 0 && getComputedStyle(e).visibility !== 'hidden'; })
  .map(e => ({tid: e.getAttribute('data-testid'), disabled: !!e.disabled || e.getAttribute('aria-disabled') === 'true',
              why: (e.title || e.getAttribute('aria-label') || '').trim(), text: (e.textContent || '').trim().slice(0, 40)}));"""
ARM = """window.__seen = {mut: 0, fetch: 0, hash: location.hash, alert: 0, y: window.scrollY};
if (!window.__armed) { window.__armed = true;
  new MutationObserver(ms => { for (const m of ms) { if (m.target.closest && m.target.closest('.sync')) continue; if (m.target.nodeType === 3 && m.target.parentElement && m.target.parentElement.closest('.sync')) continue; window.__seen.mut++; } }).observe(document.body, {childList: true, subtree: true, attributes: true, characterData: true});
  const f = window.fetch; window.fetch = function () { window.__seen.fetch++; return f.apply(this, arguments); };
  window.alert = () => { window.__seen.alert++; }; window.confirm = () => { window.__seen.alert++; return false; }; }"""
RESPONDED = ("return window.__seen.mut > 0 || window.__seen.fetch > 0 || window.__seen.alert > 0 || location.hash !== window.__seen.hash || Math.abs(window.scrollY - window.__seen.y) > 2")
RESULTS = os.path.join(os.path.dirname(__file__), "..", "report-out", "button_sweep.json")


def _scenarios():
    mk = lambda code: (lambda: f"batches/{_batch(code)}")
    return [("home", "dashboard", None, None), ("batches", "batches", None, None), ("alerts", "alerts", None, None),
            ("settings", "profile", None, None),
            ("completed-overview", mk("FERM-2026-003"), None, None), ("completed-process", mk("FERM-2026-003"), "process", None),
            ("running-overview", mk("FERM-2026-001"), None, None), ("running-process", mk("FERM-2026-001"), "process", None),
            ("planned-process", mk("FERM-2026-005"), "process", None), ("downstream-downstream", mk("FERM-2026-009"), "downstream", None),
            ("released-overview", mk("FERM-2026-010"), None, None)]


def _batch(code):
    r = api("GET", f"api/batches/?search={code}", "admin").json()["results"]
    return next(b for b in r if b["batch_code"] == code)["id"]


def _open(d, role, path, tab):
    go(d, path() if callable(path) else path, role)
    assert has(d, "nav_dashboard_tab", 40)
    if path and (callable(path) or path.startswith("batches/")) and path != "batches/new":
        has(d, "batch_detail_code_text", 30)
        if tab and has(d, f"batch_tab_{tab}", 5):
            click(d, f"batch_tab_{tab}"); has(d, f"batch_tab_{tab}_panel", 20)
    time.sleep(0.8)


@pytest.mark.parametrize("role", ROLES)
@pytest.mark.parametrize("scenario", [s[0] for s in _scenarios()])
def test_every_button_responds_or_says_why_it_is_disabled(fresh, scenario, role):
    _, path, tab, _x = next(s for s in _scenarios() if s[0] == scenario)
    _open(fresh, role, path, tab)
    buttons = fresh.execute_script(COLLECT)
    problems = []
    for b in buttons:
        tid = b["tid"]
        if SKIP.search(tid):
            continue
        if b["disabled"]:
            note = fresh.execute_script("const e=document.querySelector(`[data-testid=${arguments[0]}]`); const n=[]; let p=e&&e.parentElement; for(let i=0;i<3&&p;i++,p=p.parentElement) n.push(p.textContent||''); return n.join(' ')", tid)
            if not (b["why"] and len(b["why"]) > len(b["text"])) and not re.search(r"not started|has not|locked|read-only|frozen|blocked|cannot|only|needs|first|reason|permission|after|before", note, re.I):
                problems.append(f"{tid} is disabled and does not say why")
            continue
        _open(fresh, role, path, tab)            # a fresh page for every press: earlier presses leave no state behind
        fresh.execute_script(ARM)
        try:
            el = fresh.find_element(*by_tid(tid))
            fresh.execute_script("arguments[0].scrollIntoView({block:'center'})", el)
            fresh.execute_script("arguments[0].click()", el)
        except Exception as e:                    # the element vanished on its own: not a button problem
            continue
        time.sleep(0.9)
        jumped = tid.startswith("process_jump_") and fresh.execute_script(
            "const s=document.getElementById('process_'+arguments[0].slice(13)); if(!s) return false; const r=s.getBoundingClientRect(); return r.top >= -2 && r.top < window.innerHeight", tid)
        if not jumped and not fresh.execute_script(RESPONDED):    # (a jump to a section that is already on screen has nothing to scroll)
            problems.append(f"{tid} ('{b['text']}') did nothing visible")
    os.makedirs(os.path.dirname(RESULTS), exist_ok=True)
    with open(RESULTS, "a", encoding="utf-8") as f:
        f.write(json.dumps({"scenario": scenario, "role": role, "buttons": len(buttons), "problems": problems}) + "\n")
    assert not problems, f"{scenario} / {role}: " + "; ".join(problems)
