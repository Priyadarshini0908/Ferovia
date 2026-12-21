"""Data-driven checks against the seed_demo dataset; backend API is the oracle for every row."""
import pytest

from pages.screens import BatchDetailPage, BatchesPage, NavBar
from utils.tc import case

# the six demo batches, one per lifecycle stage (the four earlier demo batches 002, 004, 006 and 007 were retired)
SEEDED = ["FERM-2026-001", "FERM-2026-003", "FERM-2026-005", "FERM-2026-008", "FERM-2026-009", "FERM-2026-010"]
ORGANISMS = ["Saccharomyces", "Escherichia", "Aspergillus", "Lactobacillus", "Pichia", "Corynebacterium", "Bacillus"]
STATUSES = ["planned", "active", "paused", "completed", "aborted"]
TABS = ["dashboard", "batches", "twin", "afie", "alerts", "profile"]


def _batches(app):
    NavBar(app).go("batches")
    return BatchesPage(app).wait_loaded()


@pytest.mark.parametrize("code", [
    case(f"TC_CRUD_{26 + i:03d}", "CRUD", f"Seeded batch {c}: detail name/status/organism equal backend", c, priority="P1",
         test_data=c, expected="Detail fields == API values")
    for i, c in enumerate(SEEDED)
])
def test_seeded_detail_matches_api(admin_app, api, code):
    api_b = api.list_batches(search=code)["results"][0]
    page = _batches(admin_app)
    page.search(code)
    page.wait_count(1)
    page.open_first()
    d = BatchDetailPage(admin_app).wait_loaded()
    assert api_b["name"] in d.text("batch_detail_name_text")
    assert api_b["status"] in d.text("batch_detail_status_text").lower()
    assert api_b["organism"] in d.text("batch_detail_organism_text")


@pytest.mark.parametrize("organism", [
    case(f"TC_SRCH_{16 + i:03d}", "Search", f"Search by organism '{o}' returns the same batches as backend", o, priority="P2",
         test_data=o, expected="UI codes == API codes (page 1)")
    for i, o in enumerate(ORGANISMS)
])
def test_search_organism_codes(admin_app, api, organism):
    expected = sorted(b["batch_code"] for b in api.list_batches(search=organism)["results"])
    page = _batches(admin_app)
    page.search(organism)
    page.wait_count(len(expected))
    assert sorted(page.item_codes()) == expected


@pytest.mark.parametrize("status", [
    case(f"TC_FILT_{16 + i:03d}", "Filters", f"Every visible row is '{s}' when filtering by {s}", s, priority="P1",
         test_data=s, expected="All row status texts contain the status")
    for i, s in enumerate(STATUSES)
])
def test_filter_rows_have_status(admin_app, api, status):
    exp = api.list_batches(status=status)["count"]
    page = _batches(admin_app)
    page.filter_status(status)
    page.wait_count(exp)
    page.close_filters()
    rows = page.list_rows("batches_item_", "status_text")
    assert all(status in text.lower() for text in rows.values()), rows
    assert len(rows) == min(exp, 20)


@pytest.mark.parametrize("tab", [
    case(f"TC_AUTHZ_{18 + i:03d}", "Authorization", f"QC Analyst: {t} tab opens (Simulator and AFIE hidden)", t, priority="P1",
         expected="Title visible; no error banner")
    for i, t in enumerate(TABS)
])
def test_qc_tabs(qc_app, tab):
    nav = NavBar(qc_app)
    hidden = {"afie": "nav_afie_tab", "twin": "nav_digital_twin_tab"}   # no ai.recommend / simulator.run
    if tab in hidden:
        nav.go("alerts")
        assert not nav.exists(hidden[tab])
        return
    nav.go(tab)
    assert not nav.exists(f"{tab}_error_banner")
