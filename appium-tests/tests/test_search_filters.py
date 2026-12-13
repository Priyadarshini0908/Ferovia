import pytest

from pages.screens import BatchesPage, NavBar
from utils.tc import case

M_S, M_F = "Search", "Filters"


def _page(app):
    NavBar(app).go("batches")
    return BatchesPage(app).wait_loaded()


@pytest.mark.parametrize("term", [
    case("TC_SRCH_001", M_S, "Search by full batch code matches backend count", "FERM-2026-001", priority="P0", critical=True),
    case("TC_SRCH_002", M_S, "Search by code prefix matches backend count", "FERM-2026", priority="P0", critical=True),
    case("TC_SRCH_003", M_S, "Search by name fragment matches backend count", "Ethanol", priority="P1"),
    case("TC_SRCH_004", M_S, "Search by organism matches backend count", "Escherichia", priority="P1"),
    case("TC_SRCH_005", M_S, "Search is case-insensitive", "ethanol", priority="P1"),
    case("TC_SRCH_006", M_S, "Upper-case search matches", "ETHANOL", priority="P2"),
    case("TC_SRCH_007", M_S, "Single character search matches backend count", "e", priority="P2"),
    case("TC_SRCH_008", M_S, "Search with surrounding spaces is trimmed", "  Aspergillus  ", priority="P2"),
    case("TC_SRCH_009", M_S, "Search with SQL metacharacters is safe", "' OR 1=1 --", priority="P1"),
    case("TC_SRCH_010", M_S, "Search with percent sign is treated literally/safely", "%", priority="P2"),
])
def test_search_count_matches_api(admin_app, api, term):
    page = _page(admin_app)
    page.search(term)
    expected = api.list_batches(search=term.strip())["count"]
    page.wait_count(expected)


@pytest.mark.parametrize("term", [
    case("TC_SRCH_011", M_S, "Search for a non-existent value shows empty state", "ZZZ-NOPE-999", priority="P0", critical=True),
    case("TC_SRCH_012", M_S, "Non-ASCII search shows empty state", "Zzü-ñö", priority="P2"),
])
def test_search_no_results(admin_app, term):
    page = _page(admin_app)
    page.search(term)
    assert page.wait_visible(page.EMPTY)
    assert page.count() == 0


@pytest.mark.tc(id="TC_SRCH_013", module=M_S, name="Clearing the search restores the full list", priority="P0", critical=True,
                steps="Search then clear", expected="Count == API total")
def test_clear_search(admin_app, api):
    page = _page(admin_app)
    page.search("Ethanol")
    page.search("")
    page.wait_count(api.list_batches()["count"])


@pytest.mark.tc(id="TC_SRCH_014", module=M_S, name="Search results contain the searched code", priority="P1",
                expected="First result code == FERM-2026-003")
def test_result_content(admin_app):
    page = _page(admin_app)
    page.search("FERM-2026-003")
    page.wait_count(1)
    assert page.item_codes() == ["FERM-2026-003"]


@pytest.mark.tc(id="TC_SRCH_015", module=M_S, name="Searching a freshly created batch finds it", priority="P1",
                expected="Exactly that batch")
def test_search_new_batch(admin_app, temp_batch):
    b = temp_batch(name="Searchable Zeta")
    page = _page(admin_app)
    page.search("Searchable Zeta")
    page.wait_count(1)
    assert page.item_codes() == [b["batch_code"]]


@pytest.mark.parametrize("status", [
    case(f"TC_FILT_{i + 1:03d}", M_F, f"Status filter '{s}' matches backend count", s, priority="P0" if s else "P1",
         critical=bool(s) and s in ("active", "completed"))
    for i, s in enumerate(["", "planned", "active", "paused", "completed", "aborted"])
])
def test_status_filter(admin_app, api, status):
    page = _page(admin_app)
    page.filter_status(status)
    page.wait_count(api.list_batches(**({"status": status} if status else {}))["count"])


@pytest.mark.tc(id="TC_FILT_007", module=M_F, name="Organism filter matches backend count", priority="P1",
                test_data="organism=Saccharomyces", expected="UI count == API count")
def test_organism_filter(admin_app, api):
    page = _page(admin_app)
    page.open_filters()
    page.type(page.ORGANISM, "Saccharomyces")
    page.hide_keyboard()
    page.wait_count(api.list_batches(organism="Saccharomyces")["count"])


@pytest.mark.tc(id="TC_FILT_008", module=M_F, name="Unknown organism filter yields empty state", priority="P1",
                test_data="organism=Nonexistentia", expected="Empty text")
def test_organism_none(admin_app):
    page = _page(admin_app)
    page.open_filters()
    page.type(page.ORGANISM, "Nonexistentia")
    page.hide_keyboard()
    page.close_filters()
    assert page.wait_visible(page.EMPTY)


@pytest.mark.tc(id="TC_FILT_009", module=M_F, name="Clear filters resets status filter", priority="P0", critical=True,
                steps="Filter aborted; Clear filters", expected="Count == total")
def test_clear_filters(admin_app, api):
    page = _page(admin_app)
    page.filter_status("aborted")
    page.tap(page.CLEAR)
    page.wait_count(api.list_batches()["count"])


@pytest.mark.tc(id="TC_FILT_010", module=M_F, name="Status + search combine (AND)", priority="P1",
                test_data="status=active, search=Yeast", expected="UI count == API count")
def test_combined(admin_app, api):
    page = _page(admin_app)
    page.search("Yeast")
    page.filter_status("active")
    page.wait_count(api.list_batches(search="Yeast", status="active")["count"])


@pytest.mark.tc(id="TC_FILT_011", module=M_F, name="Created-from date in the future yields no batches", priority="P1",
                test_data="date_from=2099-01-01", expected="Empty text")
def test_future_from(admin_app):
    page = _page(admin_app)
    page.open_filters()
    page.type("batches_date_from_input", "2099-01-01")
    page.hide_keyboard()
    page.close_filters()
    assert page.wait_visible(page.EMPTY)


@pytest.mark.tc(id="TC_FILT_012", module=M_F, name="Created-to date in the past yields no batches", priority="P1",
                test_data="date_to=2000-01-01", expected="Empty text")
def test_past_to(admin_app):
    page = _page(admin_app)
    page.open_filters()
    page.type("batches_date_to_input", "2000-01-01")
    page.hide_keyboard()
    page.close_filters()
    assert page.wait_visible(page.EMPTY)


@pytest.mark.tc(id="TC_FILT_013", module=M_F, name="Date range covering today matches backend count", priority="P1",
                test_data="2000-01-01..2099-12-31", expected="Count == API total")
def test_wide_range(admin_app, api):
    page = _page(admin_app)
    page.open_filters()
    page.type("batches_date_from_input", "2000-01-01")
    page.type("batches_date_to_input", "2099-12-31")
    page.hide_keyboard()
    page.wait_count(api.list_batches(date_from="2000-01-01", date_to="2099-12-31")["count"])


@pytest.mark.tc(id="TC_FILT_014", module=M_F, name="Malformed date shows an error banner (no crash)", priority="P1",
                test_data="date_from=not-a-date", expected="Error banner visible; app alive")
def test_bad_date(admin_app):
    page = _page(admin_app)
    page.open_filters()
    page.type("batches_date_from_input", "not-a-date")
    page.hide_keyboard()
    assert page.wait_visible("batches_error_banner")


@pytest.mark.tc(id="TC_FILT_015", module=M_F, name="Filter panel toggles open and closed", priority="P2",
                expected="Panel appears then disappears")
def test_toggle_panel(admin_app):
    page = _page(admin_app)
    page.tap(page.FILTER_TOGGLE)
    assert page.is_visible("batches_filters_panel")
    page.tap(page.FILTER_TOGGLE)
    page.wait_gone("batches_filters_panel")
