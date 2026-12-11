import pytest

from automation.pages.screens import BatchFormPage, BatchesPage, NavBar
from automation.utils.tc import case, unique

M = "Input Validation"


@pytest.fixture
def form(admin_app):
    NavBar(admin_app).go("batches")
    page = BatchesPage(admin_app).wait_loaded()
    page.tap(page.ADD)
    return BatchFormPage(admin_app).wait_loaded()


def _base(**over):
    d = {"code": unique("V"), "name": "Validation", "organism": "Yeast"}
    d.update(over)
    return d


INVALID = [
    ("blank code", dict(code=""), "code is required"),
    ("whitespace code", dict(code="   "), "code is required"),
    ("code over 40 chars", dict(code="X" * 41), "at most 40"),
    ("blank name", dict(name=""), "name is required"),
    ("whitespace name", dict(name="  "), "name is required"),
    ("blank organism", dict(organism=""), "organism is required"),
    ("volume zero", dict(volume="0"), "volume"),
    ("volume negative", dict(volume="-5"), "volume"),
    ("volume above max", dict(volume="500001"), "volume"),
    ("volume non-numeric", dict(volume="abc"), "must be a number"),
    ("volume empty", dict(volume=""), "must be a number"),
    ("target temp above 100", dict(target_temp="100.1"), "target temperature"),
    ("target temp negative", dict(target_temp="-0.1"), "target temperature"),
    ("current temp above 120", dict(current_temp="120.1"), "current temperature"),
    ("current temp below -10", dict(current_temp="-10.1"), "current temperature"),
    ("target pH above 14", dict(target_ph="14.1"), "target ph"),
    ("target pH negative", dict(target_ph="-1"), "target ph"),
    ("current pH above 14", dict(current_ph="15"), "current ph"),
    ("DO above 100", dict(do="100.5"), "dissolved oxygen"),
    ("DO negative", dict(do="-1"), "dissolved oxygen"),
    ("substrate above 1000", dict(substrate="1000.1"), "substrate"),
    ("biomass above 500", dict(biomass="501"), "biomass"),
    ("yield above 500", dict(**{"yield": "500.1"}), "yield"),
    ("yield negative", dict(**{"yield": "-2"}), "yield"),
    ("temp with letters", dict(current_temp="3O"), "must be a number"),
    ("pH with comma text", dict(current_ph="five"), "must be a number"),
]


@pytest.mark.parametrize("label,over,fragment", [
    case(f"TC_VAL_{i + 1:03d}", M, f"Form rejects: {lbl}", lbl, over, frag, priority="P0" if i < 6 else "P1", critical=i < 6,
         test_data=str(over), expected=f"Error containing '{frag}'; nothing saved")
    for i, (lbl, over, frag) in enumerate(INVALID)
])
def test_invalid_rejected(form, api, label, over, fragment):
    vals = _base()
    nums = {k: v for k, v in over.items() if k not in ("code", "name", "organism")}
    vals.update({k: v for k, v in over.items() if k in ("code", "name", "organism")})
    code = vals["code"]
    form.fill(code=vals["code"], name=vals["name"], organism=vals["organism"], **nums)
    form.save()
    assert fragment in form.error_text().lower()
    if code.strip() and len(code.strip()) <= 40:
        assert api.list_batches(search=code)["count"] == 0


VALID_BOUNDARY = [
    ("pH exactly 0", dict(target_ph="0", current_ph="0")),
    ("pH exactly 14", dict(target_ph="14", current_ph="14")),
    ("DO exactly 0", dict(do="0")),
    ("DO exactly 100", dict(do="100")),
    ("volume minimum 0.1", dict(volume="0.1")),
    ("volume maximum 500000", dict(volume="500000")),
    ("target temp 0", dict(target_temp="0")),
    ("target temp 100", dict(target_temp="100")),
    ("current temp -10", dict(current_temp="-10")),
    ("current temp 120", dict(current_temp="120")),
]


@pytest.mark.parametrize("label,nums", [
    case(f"TC_VAL_{27 + i:03d}", M, f"Form accepts boundary: {lbl}", lbl, nums, priority="P1",
         test_data=str(nums), expected="Saved; value persisted in backend")
    for i, (lbl, nums) in enumerate(VALID_BOUNDARY)
])
def test_boundary_accepted(form, api, admin_app, label, nums):
    code = unique("BV")
    form.fill(code=code, name="Boundary", organism="Yeast", **nums)
    form.save()
    BatchesPage(admin_app).wait_visible("batches_title_text")
    res = api.list_batches(search=code)
    assert res["count"] == 1
    api.delete_batch(res["results"][0]["id"])


@pytest.mark.parametrize("name", [
    case("TC_VAL_037", M, "Unicode batch name is stored intact", "Fermentación Ünïcode ✓", priority="P2", test_data="unicode"),
    case("TC_VAL_038", M, "HTML in name is stored as inert text", "<b>bold</b><script>x</script>", priority="P1", test_data="html"),
    case("TC_VAL_039", M, "SQL metacharacters in name are stored as text", "x'; DROP TABLE batches;--", priority="P1", test_data="sqli"),
    case("TC_VAL_040", M, "150-char name (max) accepted", "N" * 150, priority="P2", test_data="150 chars"),
])
def test_special_names(form, api, admin_app, name):
    code = unique("SP")
    form.fill(code=code, name=name, organism="Yeast")
    form.save()
    BatchesPage(admin_app).wait_visible("batches_title_text")
    res = api.list_batches(search=code)
    assert res["count"] == 1 and res["results"][0]["name"] == name
    api.delete_batch(res["results"][0]["id"])


@pytest.mark.tc(id="TC_VAL_041", module=M, name="Name longer than 150 chars is rejected by server", priority="P1",
                test_data="151 chars", expected="Error banner; nothing saved")
def test_name_too_long(form, api):
    code = unique("LN")
    form.fill(code=code, name="N" * 151, organism="Yeast")
    form.save()
    assert form.error_text()
    assert api.list_batches(search=code)["count"] == 0
