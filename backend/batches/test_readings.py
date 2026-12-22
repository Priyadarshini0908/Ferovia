"""Tests for the Reading/Sample time series, yield KPIs, % time in spec, golden envelope, analytics and the seeded data."""

from datetime import datetime, timedelta, timezone as dt_tz
from io import BytesIO, StringIO

import pytest
from django.core.files.uploadedfile import SimpleUploadedFile
from django.core.management import call_command
from rest_framework.test import APIClient

from batches import science
from batches.models import Batch, Organism, Reading, Sample
from core.models import User, UserRole
from core.testing import account

PW = "ReadingsPass!123"
T0 = datetime(2026, 1, 1, 8, 0, tzinfo=dt_tz.utc)


def _client(email, role):
    User.objects.create_user(email=email, password=PW, full_name=email, **account(role))
    c = APIClient()
    tok = c.post("/api/auth/login/", {"email": email, "password": PW}, format="json").json()["access"]
    c.credentials(HTTP_AUTHORIZATION=f"Bearer {tok}")
    return c


@pytest.fixture(autouse=True)
def _clear_throttle():
    from django.core.cache import cache
    cache.clear()


@pytest.fixture
def admin(db):
    return _client("admin@read.test", UserRole.ADMIN)


@pytest.fixture
def viewer(db):
    return _client("viewer@read.test", "plain")


def mk_batch(code="B1", organism="Saccharomyces cerevisiae", golden=False, tt=30.0, tp=5.0, status="active"):
    """A RUNNING batch by default: readings and lab samples can only be added while a batch runs (see test_run_data_gates.py)."""
    return Batch.objects.create(batch_code=code, name=code, organism=organism, target_temperature=tt, target_ph=tp, is_golden=golden, status=status)


def mk_readings(batch, rows):
    """rows: (hour, T, pH, DO, OD, glucose, product, volume) -> one online Reading + one offline Sample per row."""
    Reading.objects.bulk_create(Reading(batch=batch, time_h=h, temperature_c=t, ph=p, do_pct=do) for h, t, p, do, od, g, pr, v in rows)
    Sample.objects.bulk_create(
        Sample(batch=batch, time_h=h, biomass_method="OD600", od600=od, substrate_g_l=g, product_g_l=pr) for h, t, p, do, od, g, pr, v in rows
    )


# ---------- pure science functions: hand-computed expectations ----------

@pytest.mark.django_db
def test_yield_kpis_exact_values():
    b = mk_batch()
    mk_readings(b, [(0, 30, 5, 90, 1.0, 50.0, 0.0, 100), (10, 30, 5, 40, 11.0, 30.0, 8.0, 100)])
    k = science.yield_kpis(science.batch_points(b))
    assert k["yp_s"] == 0.4            # (8-0)/(50-30)
    assert k["yx_s"] == 0.2            # (11-1)*0.4/(20)
    assert k["titre"] == 8.0           # g/L
    assert k["productivity"] == 0.8    # 8 g/L over 10 h
    assert k["duration_h"] == 10.0


@pytest.mark.django_db
def test_yield_kpis_null_when_not_computable():
    b = mk_batch()
    # no OD600 -> Yx/s null; substrate not consumed -> yields null; single reading -> only titre
    mk_readings(b, [(0, 30, 5, 90, None, 20.0, 0.0, 100), (5, 30, 5, 90, None, 20.0, 2.0, 100)])
    k = science.yield_kpis(science.batch_points(b))
    assert k["yp_s"] is None and k["yx_s"] is None and k["titre"] == 2.0 and k["productivity"] == 0.4
    one = science.yield_kpis(science.batch_points(b)[:1])
    assert one["titre"] == 0.0 and one["productivity"] is None
    assert science.yield_kpis([])["titre"] is None


@pytest.mark.django_db
def test_pct_in_spec_time_weighted_and_deviation():
    b = mk_batch(tt=30.0, tp=5.0)
    # intervals: 0-2h in spec, 2-6h T out (31.5), 6-10h in spec; last point reuses previous 4 h interval
    mk_readings(b, [(0, 30, 5.0, 50, 1, 20, 0, 1), (2, 31.5, 5.0, 50, 1, 20, 0, 1), (6, 30, 5.0, 50, 1, 20, 0, 1), (10, 30, 5.0, 50, 1, 20, 0, 1)])
    s = science.spec_kpis(science.batch_points(b), 30.0, 5.0)
    # weights 2,4,4,4 -> total 14 ; temperature out of spec only for the 4 h weight
    assert s["pct_in_spec_temperature"] == round(100 * 10 / 14, 1)
    assert s["pct_in_spec_ph"] == 100.0 and s["pct_in_spec_dissolved_oxygen"] == 100.0
    assert s["pct_in_spec_overall"] == round(100 * 10 / 14, 1)
    assert s["max_abs_dev_temperature"] == 1.5
    assert s["mean_abs_dev_temperature"] == round(1.5 * 4 / 14, 3)
    assert science.spec_kpis([], 30, 5)["pct_in_spec_overall"] is None


def test_organism_specific_do_limit():
    assert science.do_min_for("Lactobacillus plantarum") == 5.0
    assert science.do_min_for(" Escherichia coli ") == science.DO_MIN_PERCENT


@pytest.mark.django_db
def test_interpolate_and_envelope():
    b1, b2 = mk_batch("G1", golden=True), mk_batch("G2", golden=True)
    mk_readings(b1, [(0, 30, 5, 50, 1, 20, 0.0, 1), (10, 30, 5, 50, 1, 20, 10.0, 1)])
    mk_readings(b2, [(0, 30, 5, 50, 1, 20, 0.0, 1), (10, 30, 5, 50, 1, 20, 6.0, 1)])
    hours = [0.0, 5.0, 10.0, 12.0]
    s1 = science.interpolate(science.batch_points(b1), "product_g_l", hours)
    s2 = science.interpolate(science.batch_points(b2), "product_g_l", hours)
    assert s1 == [0.0, 5.0, 10.0, None]   # None after the batch ended
    env = science.envelope([s1, s2])
    assert env["min"] == [0.0, 3.0, 6.0, None] and env["max"] == [0.0, 5.0, 10.0, None] and env["mean"][1] == 4.0


# ---------- API ----------

@pytest.mark.django_db
def test_readings_crud_permissions_and_validation(admin, viewer):
    b = mk_batch()
    url = f"/api/batches/{b.id}/readings/"
    good = dict(time_h=0.0, temperature_c=30.1, ph=5.0, do_pct=60, agitation_rpm=300)
    assert admin.post(url, good, format="json").status_code == 201
    assert viewer.post(url, good, format="json").status_code == 403
    assert viewer.get(url).status_code == 200
    r = admin.get(url).json()
    assert r["count"] == 1 and r["results"][0]["agitation_rpm"] == 300 and r["results"][0]["source"] == "manual"
    assert admin.post(url, {k: v for k, v in good.items() if k != "agitation_rpm"} | {"time_h": 1.0}, format="json").status_code == 201   # rpm optional
    for bad in (good | {"ph": 15}, good | {"time_h": -1}, good | {"do_pct": 120}, {"temperature_c": 30}):
        assert admin.post(url, bad, format="json").status_code == 400
    bulk = [good | {"time_h": 2.0 + i} for i in range(3)]
    assert admin.post(url, bulk, format="json").status_code == 201
    assert admin.post(url, bulk + [good | {"ph": 99}], format="json").status_code == 400     # all-or-nothing
    assert b.online_readings.count() == 5
    assert admin.get(url + "?since_h=1.5").json()["count"] == 3
    assert admin.get(url + "?since_h=garbage").status_code == 400
    assert admin.get("/api/batches/99999/readings/").status_code == 404
    assert APIClient().get(url).status_code == 401
    b.refresh_from_db()
    assert (b.current_temperature, b.current_ph) == (30.1, 5.0)   # card values follow the latest reading


@pytest.mark.django_db
def test_samples_crud_estimated_biomass_and_derived_product(admin, viewer):
    org = Organism.objects.get(name="Saccharomyces cerevisiae")
    b = mk_batch()
    assert b.organism_ref_id == org.id                               # linked automatically by name
    url = f"/api/batches/{b.id}/samples/"
    assert admin.post(url, {"time_h": 0, "od600": 2.0, "substrate_g_l": 50, "product_g_l": 0}, format="json").status_code == 201
    assert admin.post(url, {"time_h": 6, "biomass_g_l": 3.1, "biomass_method": "DCW", "substrate_g_l": 30, "product_g_l": 8.5}, format="json").status_code == 201
    assert viewer.post(url, {"time_h": 7, "od600": 1}, format="json").status_code == 403
    rows = {r["time_h"]: r for r in admin.get(url).json()["results"]}
    assert rows[0]["biomass_value"] == round(2.0 * org.gdcw_per_od, 4) and rows[0]["biomass_estimated"] is True   # OD600 only -> estimated
    assert rows[6]["biomass_value"] == 3.1 and rows[6]["biomass_estimated"] is False
    assert admin.post(url, {"time_h": 1}, format="json").status_code == 400           # nothing measured
    assert admin.post(url, {"time_h": 1, "substrate_g_l": -1}, format="json").status_code == 400
    b.refresh_from_db()
    assert b.product_yield == 8.5 and b.substrate_concentration == 30 and b.biomass_concentration == 3.1   # derived from the latest sample
    # product_yield is read-only through the batch API
    r = admin.patch(f"/api/batches/{b.id}/", {"product_yield": 99}, format="json")
    assert r.status_code == 200 and r.json()["product_yield"] == 8.5


@pytest.mark.django_db
def test_readings_csv_import(admin, viewer):
    b = mk_batch()
    url = f"/api/batches/{b.id}/readings/import-csv/"
    csv = "time_h,temperature_c,ph,do_pct,agitation_rpm\n0,30.0,5.0,80,250\n1,30.2,5.0,70,\n"
    f = lambda body, name="r.csv": {"file": SimpleUploadedFile(name, body.encode(), content_type="text/csv")}  # noqa: E731
    assert viewer.post(url, f(csv), format="multipart").status_code == 403
    r = admin.post(url, f(csv), format="multipart")
    assert r.status_code == 201 and r.json()["created_count"] == 2
    assert b.online_readings.filter(source="csv").count() == 2 and b.online_readings.filter(agitation_rpm__isnull=True).count() == 1
    r = admin.post(url, f(csv + "2,30,99,70,\n"), format="multipart")
    assert r.status_code == 400 and b.online_readings.count() == 2             # one bad row rejects everything
    assert admin.post(url, f("time_h,temperature_c\n1,2\n"), format="multipart").status_code == 400
    assert admin.post(url, f(csv.replace("80", "=1+1")), format="multipart").status_code == 400
    assert admin.post(url, f(csv, "r.txt"), format="multipart").status_code == 400


@pytest.mark.django_db
def test_samples_csv_import(admin):
    b = mk_batch()
    url = f"/api/batches/{b.id}/samples/import-csv/"
    csv = "time_h,od600,substrate_g_l,product_g_l,method_note\n0,1.0,50,0,start\n4,3.5,41,1.2,\n"
    r = admin.post(url, {"file": SimpleUploadedFile("s.csv", csv.encode(), content_type="text/csv")}, format="multipart")
    assert r.status_code == 201 and r.json()["created_count"] == 2 and b.samples.count() == 2


@pytest.mark.django_db
def test_batch_csv_import_writes_first_reading_and_sample(admin):
    """Imported FINISHED history (status completed) carries its first reading and sample; a planned import records nothing (see below)."""
    csv = "batch_code,name,organism,status,current_temperature,current_ph,dissolved_oxygen,substrate_concentration,product_yield,volume_liters\nIMP-1,Imported,E. coli,completed,36.5,6.9,40,22,3.5,300\n"
    r = admin.post("/api/batches/import-csv/", {"file": SimpleUploadedFile("b.csv", csv.encode(), content_type="text/csv")}, format="multipart")
    assert r.status_code == 201
    rd = Reading.objects.get(batch__batch_code="IMP-1")
    sm = Sample.objects.get(batch__batch_code="IMP-1")
    assert (rd.temperature_c, rd.ph, rd.do_pct, rd.source) == (36.5, 6.9, 40.0, "csv")
    assert (sm.substrate_g_l, sm.product_g_l) == (22.0, 3.5)
    assert Batch.objects.get(batch_code="IMP-1").product_yield == 3.5


@pytest.mark.django_db
def test_importing_a_planned_batch_records_no_reading_or_sample(admin):
    csv = "batch_code,name,organism,current_temperature,current_ph,dissolved_oxygen,substrate_concentration,product_yield,volume_liters\nIMP-2,Planned,E. coli,36.5,6.9,40,22,3.5,300\n"
    assert admin.post("/api/batches/import-csv/", {"file": SimpleUploadedFile("b.csv", csv.encode(), content_type="text/csv")}, format="multipart").status_code == 201
    b = Batch.objects.get(batch_code="IMP-2")
    assert b.status == "planned" and not b.online_readings.exists() and not b.samples.exists() and b.product_yield == 0


@pytest.mark.django_db
def test_batch_create_takes_defaults_from_organism_and_links_by_name(admin):
    r = admin.post("/api/batches/", {"batch_code": "ORG-1", "name": "n", "organism": "E. coli BL21", "volume_liters": 10}, format="json")
    assert r.status_code == 201, r.json()
    d = r.json()
    ec = Organism.objects.get(name="Escherichia coli")
    assert d["organism_ref"] == ec.id and d["target_temperature"] == ec.t_opt and d["target_ph"] == ec.ph_opt
    assert d["s0_g_l"] == 20.0 and d["x0_g_l"] == 1.0 and d["mode"] == "batch" and d["substrate_name"] == "Glucose"
    # explicit values win over the preset
    r = admin.post("/api/batches/", {"batch_code": "ORG-2", "name": "n", "organism": "E. coli", "target_temperature": 33, "target_ph": 6.5, "s0_g_l": 55}, format="json")
    assert (r.json()["target_temperature"], r.json()["target_ph"], r.json()["s0_g_l"]) == (33.0, 6.5, 55.0)
    # organism by id, name filled from it; unknown organisms stay unlinked
    r = admin.post("/api/batches/", {"batch_code": "ORG-3", "name": "n", "organism_ref": ec.id}, format="json")
    assert r.status_code == 201 and r.json()["organism"] == "Escherichia coli"
    r = admin.post("/api/batches/", {"batch_code": "ORG-4", "name": "n", "organism": "Weird sp."}, format="json")
    assert r.status_code == 201 and r.json()["organism_ref"] is None
    assert admin.post("/api/batches/", {"batch_code": "ORG-5", "name": "n"}, format="json").status_code == 400
    # keyword order: Lactobacillus must not be mistaken for Bacillus
    assert admin.post("/api/batches/", {"batch_code": "ORG-6", "name": "n", "organism": "Lactobacillus plantarum"}, format="json").json()["organism_ref"] == Organism.objects.get(name="Lactobacillus").id
    assert admin.post("/api/batches/", {"batch_code": "ORG-7", "name": "n", "organism": "Bacillus subtilis 168"}, format="json").json()["organism_ref"] == Organism.objects.get(name="Bacillus subtilis").id


@pytest.mark.django_db
def test_organism_presets_seeded_and_admin_only_edit(admin, viewer):
    names = set(Organism.objects.values_list("name", flat=True))
    assert {"Saccharomyces cerevisiae", "Escherichia coli", "Bacillus subtilis", "Penicillium chrysogenum", "Aspergillus niger", "Lactobacillus"} <= names
    y = Organism.objects.get(name="Saccharomyces cerevisiae")
    assert y.theoretical_yps == 0.511 and y.oxygen_requirement == "facultative" and y.do_alerts is False and (y.ph_min, y.ph_max) == (4.5, 5.5)
    lb = Organism.objects.get(name="Lactobacillus")
    assert lb.oxygen_requirement == "microaerophilic" and lb.do_alerts is False
    assert Organism.objects.get(name="Escherichia coli").do_min == 30 and Organism.objects.get(name="Aspergillus niger").ph_max == 3.0
    assert "typical defaults" in y.notes
    assert viewer.get("/api/organisms/").json()["count"] >= 6 if isinstance(viewer.get("/api/organisms/").json(), dict) else True
    assert viewer.patch(f"/api/organisms/{y.id}/", {"mu_max": 0.5}, format="json").status_code == 403
    assert admin.patch(f"/api/organisms/{y.id}/", {"mu_max": 0.5}, format="json").status_code == 200
    assert admin.patch(f"/api/organisms/{y.id}/", {"t_opt": 60}, format="json").status_code == 400      # T_opt must lie inside (T_min, T_max)
    assert admin.patch(f"/api/organisms/{y.id}/", {"mu_max": -1}, format="json").status_code == 400


@pytest.mark.django_db
def test_kpi_endpoint_and_glossary(admin, viewer):
    b = mk_batch()
    mk_readings(b, [(0, 30, 5, 90, 1.0, 50.0, 0.0, 100), (10, 30, 5, 40, 11.0, 30.0, 8.0, 100)])
    d = viewer.get(f"/api/batches/{b.id}/kpis/").json()
    assert d["kpis"]["yp_s"] == 0.4 and d["units"]["productivity"] == "g/L/h" and d["spec"]["pct_in_spec_overall"] == 100.0
    g = viewer.get("/api/glossary/").json()
    terms = {t["term"]: t for t in g["terms"]}
    for needed in ("Yp/s", "Yx/s", "Titre", "Volumetric productivity", "% time in spec", "Golden batch"):
        assert terms[needed]["definition"]
    assert terms["Yp/s"]["unit"] == "g/g" and terms["Titre"]["unit"] == "g/L"
    assert APIClient().get("/api/glossary/").status_code == 401


@pytest.mark.django_db
def test_analytics_groups_by_organism_without_cross_organism_averages(admin):
    yeast_a, yeast_b = mk_batch("Y1", "Saccharomyces cerevisiae"), mk_batch("Y2", "saccharomyces cerevisiae ")
    ecoli = mk_batch("E1", "Escherichia coli")
    g1, g2 = mk_batch("YG1", "Saccharomyces cerevisiae", golden=True), mk_batch("YG2", "Saccharomyces cerevisiae", golden=True)
    mk_readings(yeast_a, [(0, 30, 5, 90, 1, 50, 0, 1), (10, 30, 5, 40, 11, 30, 8, 1)])     # Yp/s 0.4
    mk_readings(yeast_b, [(0, 30, 5, 90, 1, 50, 0, 1), (10, 30, 5, 40, 11, 30, 12, 1)])    # Yp/s 0.6
    mk_readings(ecoli, [(0, 37, 7, 90, 1, 50, 0, 1), (10, 37, 7, 40, 11, 30, 2, 1)])       # Yp/s 0.1
    mk_readings(g1, [(0, 30, 5, 90, 1, 50, 0, 1), (10, 30, 5, 40, 11, 30, 10, 1)])
    mk_readings(g2, [(0, 30, 5, 90, 1, 50, 0, 1), (10, 30, 5, 40, 11, 30, 6, 1)])
    d = admin.get("/api/dashboard/analytics/").json()
    assert d["variable"] == "product_g_l" and d["unit"] == "g/L"
    orgs = {o["organism"].lower(): o for o in d["organisms"]}
    assert set(orgs) == {"saccharomyces cerevisiae", "escherichia coli"}   # case/whitespace variants merged
    y, e = orgs["saccharomyces cerevisiae"], orgs["escherichia coli"]
    assert y["summary"]["yp_s"] == {"mean": 0.5, "n": 2, "unit": "g/g"}     # mean of the two yeast batches only
    assert e["summary"]["yp_s"]["mean"] == 0.1 and e["summary"]["yp_s"]["n"] == 1
    assert y["golden_count"] == 2 and e["golden_count"] == 0 and e["envelope"] is None
    assert y["envelope"]["min"][-1] == 6.0 and y["envelope"]["max"][-1] == 10.0 and len(y["hours"]) == len(y["envelope"]["min"])
    row = next(b for b in y["batches"] if b["batch_code"] == "Y1")
    assert row["series"][-1] == 8.0 and row["spec"]["pct_in_spec_overall"] == 100.0
    # golden batches are excluded from the organism KPI mean
    assert y["summary"]["titre"]["n"] == 2
    # other variables + validation
    assert admin.get("/api/dashboard/analytics/?variable=ph").json()["unit"] == "pH"
    assert admin.get("/api/dashboard/analytics/?variable=bogus").status_code == 400


@pytest.mark.django_db
def test_analytics_handles_batches_without_readings(admin):
    mk_batch("EMPTY", "Pichia pastoris")
    o = admin.get("/api/dashboard/analytics/").json()["organisms"][0]
    assert o["batches"][0]["has_readings"] is False and o["summary"]["yp_s"]["mean"] is None and o["envelope"] is None


# ---------- seeded data ----------

@pytest.fixture
def seeded(db, monkeypatch):
    for k in ("ADMIN", "OPERATOR", "VIEWER"):
        monkeypatch.setenv(f"SEED_{k}_PASSWORD", "SeedPass!12345")
    call_command("seed_demo", stdout=StringIO())


@pytest.mark.django_db
def test_seed_has_two_golden_batches_per_organism_with_series(seeded):
    from django.db.models import Count
    gold = Batch.objects.filter(is_golden=True).values("organism").annotate(n=Count("id"))
    assert gold.count() == 7 and all(g["n"] == 2 for g in gold)
    for g in Batch.objects.filter(is_golden=True):
        assert g.status == "completed" and g.online_readings.count() >= 49 and g.samples.count() >= 10
        k = science.yield_kpis(science.batch_points(g))
        assert 0 < k["yp_s"] < 1 and k["titre"] > 0 and k["productivity"] > 0
        s = science.spec_kpis(science.batch_points(g), g.target_temperature, g.target_ph, science.do_min_for(g.organism))
        assert s["pct_in_spec_overall"] >= 95, (g.batch_code, s)       # golden = within spec
    # every demo batch that has started has readings; the Planned and the Prepared one have none
    for b in Batch.objects.filter(batch_code__startswith="FERM-"):
        assert (b.online_readings.count() == 0) == (b.status in ("planned", "prepared")), b.batch_code


@pytest.mark.django_db
def test_seed_is_deterministic_and_idempotent(seeded, monkeypatch):
    def snap():
        return (list(Reading.objects.filter(batch__batch_code="GOLD-SCE-A").values_list("temperature_c", "ph")),
                list(Sample.objects.filter(batch__batch_code="GOLD-SCE-A").values_list("product_g_l", "od600")))
    first = snap()
    n = (Reading.objects.count(), Sample.objects.count())
    call_command("seed_demo", stdout=StringIO())
    assert (Reading.objects.count(), Sample.objects.count()) == n and snap() == first


@pytest.mark.django_db
def test_seeded_demo_set_is_six_batches_one_per_lifecycle_stage(seeded):
    demo = {b.batch_code: b for b in Batch.objects.filter(is_golden=False)}
    assert {c: b.status for c, b in demo.items()} == {
        "FERM-2026-005": "planned", "FERM-2026-008": "prepared", "FERM-2026-001": "active",
        "FERM-2026-003": "completed", "FERM-2026-009": "downstream", "FERM-2026-010": "released"}
    assert len({b.status for b in demo.values()}) == 6
    for code in ("FERM-2026-002", "FERM-2026-004", "FERM-2026-006", "FERM-2026-007"):    # the retired demo batches
        assert code not in demo


@pytest.mark.django_db
def test_seeded_runs_are_scientifically_sensible(seeded):
    """Substrate falls, biomass and product rise, and the KPIs come out realistic. Only FERM-2026-003 carries a quality flag, on purpose."""
    for code in ("FERM-2026-001", "FERM-2026-003", "FERM-2026-009", "FERM-2026-010"):
        b = Batch.objects.get(batch_code=code)
        pts = science.batch_points(b)
        rows = list(b.samples.order_by("time_h"))
        assert len(rows) >= 6, code
        assert rows[-1].substrate_g_l < rows[0].substrate_g_l, code
        assert rows[-1].product_g_l > rows[0].product_g_l, code
        grown = [r.biomass_g_l if r.biomass_g_l is not None else r.od600 for r in rows]   # some demo batches record OD600 only
        assert grown[-1] > grown[0], code
        sub = [r.substrate_g_l for r in rows if r.substrate_g_l is not None]
        assert all(later <= earlier + 1.0 for earlier, later in zip(sub, sub[1:])), code     # never rises beyond analytical noise
        k = science.batch_kpis(b)
        assert k["titre"] > 0 and k["productivity"] > 0, (code, k)
        if code == "FERM-2026-003":      # the one deliberately flagged demo batch (product recorded too high)
            assert k["check_data"] and k["yp_s"] > k["theoretical_yps"], (code, k)
        else:                            # every other demo batch is clean: realistic yields and no warning
            assert 0 < k["yp_s"] < 1 and not k["check_data"] and k["check_data_reasons"] == [], (code, k)
        in_spec = science.spec_kpis(pts, b.target_temperature, b.target_ph, science.do_min_for(b.organism))["pct_in_spec_overall"]
        if code == "FERM-2026-001":      # the running batch drifts (temperature up, pH down) in its last hours, on purpose: AFIE alerts on it
            assert 70 <= in_spec < 90, (code, in_spec)
        else:
            assert in_spec >= 90, (code, in_spec)


@pytest.mark.django_db
def test_seed_retires_only_the_named_demo_batches(seeded, monkeypatch):
    from django.core.management import call_command
    from core.models import User
    keep = Batch.objects.create(batch_code="USER-001", name="Mine", organism="Escherichia coli", created_by=User.objects.first())
    old = Batch.objects.create(batch_code="FERM-2026-007", name="old demo", organism="Bacillus subtilis", created_by=User.objects.first())
    call_command("seed_demo")
    assert not Batch.objects.filter(pk=old.pk).exists()          # a retired demo code is removed
    assert Batch.objects.filter(pk=keep.pk).exists()             # a batch a person made is never touched
    assert Batch.objects.filter(is_golden=False, batch_code__startswith="FERM-").count() == 6


@pytest.mark.django_db
def test_batch_list_leaves_out_reference_runs_unless_asked(seeded):
    c = APIClient()
    tok = c.post("/api/auth/login/", {"email": "qc@ferovia.local", "password": "SeedPass!12345"}, format="json").json()["access"]
    c.credentials(HTTP_AUTHORIZATION=f"Bearer {tok}")
    codes = [b["batch_code"] for b in c.get("/api/batches/").json()["results"]]
    assert len(codes) == 6 and not any(x.startswith("GOLD") for x in codes)
    with_ref = c.get("/api/batches/?include_reference=true").json()
    assert with_ref["count"] == 20
    gold = Batch.objects.filter(is_golden=True).first()
    assert c.get(f"/api/batches/{gold.id}/").status_code == 200   # opening one by id still works
    assert c.get("/api/dashboard/summary/").json()["total_batches"] == 6


@pytest.mark.django_db
def test_seeded_analytics_endpoint_end_to_end(seeded):
    c = APIClient()
    tok = c.post("/api/auth/login/", {"email": "qc@ferovia.local", "password": "SeedPass!12345"}, format="json").json()["access"]
    c.credentials(HTTP_AUTHORIZATION=f"Bearer {tok}")
    d = c.get("/api/dashboard/analytics/").json()
    assert len(d["organisms"]) == 7
    for o in d["organisms"]:
        assert o["golden_count"] == 2 and o["envelope"] and len(o["envelope"]["max"]) == 25
        assert o["envelope"]["min"][0] is not None
    yeast = next(o for o in d["organisms"] if o["organism"] == "Saccharomyces cerevisiae")
    # golden references are excluded from the mean; the yeast demo batches with a yield are the running FERM-2026-001 and the released
    # FERM-2026-010 (Released keeps its frozen KPIs)
    assert yeast["summary"]["yp_s"]["n"] == 2 and 0.3 < yeast["summary"]["yp_s"]["mean"] < 0.6


@pytest.mark.django_db
def test_headline_demo_batch_is_clean_and_exactly_one_batch_is_flagged(seeded):
    flagged = [b.batch_code for b in Batch.objects.filter(is_golden=False) if science.batch_kpis(b)["check_data"]]
    assert flagged == ["FERM-2026-003"]
    assert science.batch_kpis(Batch.objects.get(batch_code="FERM-2026-001"))["check_data_reasons"] == []


@pytest.mark.django_db
def test_seeded_alerts_come_from_afie_layer1_one_open_alert_per_variable(seeded):
    """The demo has exactly two alerts, both real Layer 1 episodes on the running batch: de-duplicated (several occurrences, one row
    per variable), critical, and none on reference runs or batches without readings."""
    from intelligence.models import Alert
    rows = list(Alert.objects.all())
    assert sorted((a.batch.batch_code, a.variable) for a in rows) == [("FERM-2026-001", "ph"), ("FERM-2026-001", "temperature")]
    assert all(a.severity == "critical" and a.state == "open" and a.occurrences > 1 for a in rows)
    assert not Alert.objects.filter(batch__is_golden=True).exists()


@pytest.mark.django_db
def test_seeded_starting_values_are_consistent_and_physical(seeded):
    """S0 / X0 (the header) agree with the tiles' starting state and with the first lab sample; a pre-culture does not start at 50 g/L biomass."""
    for b in Batch.objects.filter(batch_code__startswith="FERM-"):
        assert b.s0_g_l is not None and b.x0_g_l is not None, b.batch_code
        assert 0.1 <= b.x0_g_l <= 1.0, (b.batch_code, "X0 of a starting culture is 0.1-1 g/L")
        assert b.s0_g_l >= b.substrate_concentration - 1e-9 or b.status not in ("planned", "prepared"), b.batch_code
        if b.status in ("planned", "prepared"):      # nothing measured yet: the stored starting state IS S0 / X0, and no product
            assert (b.substrate_concentration, b.biomass_concentration, b.product_yield) == (b.s0_g_l, b.x0_g_l, 0.0), b.batch_code
        else:
            first = b.samples.order_by("time_h", "id").first()
            assert abs(first.substrate_g_l - b.s0_g_l) <= 0.05 * b.s0_g_l, (b.batch_code, first.substrate_g_l, b.s0_g_l)
            assert abs(first.biomass_value - b.x0_g_l) <= 0.1, (b.batch_code, first.biomass_value, b.x0_g_l)
    for g in Batch.objects.filter(is_golden=True):
        assert 0.1 <= g.x0_g_l <= 1.0 and g.s0_g_l > 0, g.batch_code


@pytest.mark.django_db
def test_seeded_names_and_products_match_the_organism(seeded):
    """No product the organism is not used for (full monoclonal antibodies are made in CHO cells, not Pichia)."""
    planned = Batch.objects.get(batch_code="FERM-2026-005")
    assert planned.organism == "Pichia pastoris" and planned.name == "Recombinant Protein Pre-Culture"
    assert "antibod" not in " ".join(Batch.objects.values_list("name", flat=True)).lower()
    pre = {"Saccharomyces cerevisiae": "ethanol", "Aspergillus niger": "citric"}     # demo batches: name says what the organism makes
    for b in Batch.objects.filter(batch_code__startswith="FERM-"):
        for org, word in pre.items():
            if word in b.name.lower():
                assert b.organism == org, b.batch_code
    from batches.seed_series import PROFILES
    assert PROFILES["Corynebacterium glutamicum"]["product"] == "L-glutamate" and PROFILES["Bacillus subtilis"]["product"] == "riboflavin"
