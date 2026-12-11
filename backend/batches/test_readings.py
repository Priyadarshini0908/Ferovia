"""Tests for BatchReading time series, yield KPIs, % time in spec, golden envelope, analytics and the seeded data."""

from datetime import datetime, timedelta, timezone as dt_tz
from io import BytesIO, StringIO

import pytest
from django.core.files.uploadedfile import SimpleUploadedFile
from django.core.management import call_command
from rest_framework.test import APIClient

from batches import science
from batches.models import Batch, BatchReading
from core.models import User, UserRole

PW = "ReadingsPass!123"
T0 = datetime(2026, 1, 1, 8, 0, tzinfo=dt_tz.utc)


def _client(email, role):
    User.objects.create_user(email=email, password=PW, full_name=email, role=role)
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
    return _client("viewer@read.test", UserRole.VIEWER)


def mk_batch(code="B1", organism="Saccharomyces cerevisiae", golden=False, tt=30.0, tp=5.0):
    return Batch.objects.create(batch_code=code, name=code, organism=organism, target_temperature=tt, target_ph=tp, is_golden=golden)


def mk_readings(batch, rows):
    """rows: (hour, T, pH, DO, OD, glucose, product, volume)"""
    BatchReading.objects.bulk_create(
        BatchReading(batch=batch, timestamp=T0 + timedelta(hours=h), temperature=t, ph=p, dissolved_oxygen=do,
                     od600=od, glucose_g_l=g, product_g_l=pr, volume_l=v)
        for h, t, p, do, od, g, pr, v in rows
    )


# ---------- pure science functions: hand-computed expectations ----------

@pytest.mark.django_db
def test_yield_kpis_exact_values():
    b = mk_batch()
    mk_readings(b, [(0, 30, 5, 90, 1.0, 50.0, 0.0, 100), (10, 30, 5, 40, 11.0, 30.0, 8.0, 100)])
    k = science.yield_kpis(science.to_points(b.readings.all()))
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
    k = science.yield_kpis(science.to_points(b.readings.all()))
    assert k["yp_s"] is None and k["yx_s"] is None and k["titre"] == 2.0 and k["productivity"] == 0.4
    one = science.yield_kpis(science.to_points(b.readings.all()[:1]))
    assert one["titre"] == 0.0 and one["productivity"] is None
    assert science.yield_kpis([])["titre"] is None


@pytest.mark.django_db
def test_pct_in_spec_time_weighted_and_deviation():
    b = mk_batch(tt=30.0, tp=5.0)
    # intervals: 0-2h in spec, 2-6h T out (31.5), 6-10h in spec; last point reuses previous 4 h interval
    mk_readings(b, [(0, 30, 5.0, 50, 1, 20, 0, 1), (2, 31.5, 5.0, 50, 1, 20, 0, 1), (6, 30, 5.0, 50, 1, 20, 0, 1), (10, 30, 5.0, 50, 1, 20, 0, 1)])
    s = science.spec_kpis(science.to_points(b.readings.all()), 30.0, 5.0)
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
    s1 = science.interpolate(science.to_points(b1.readings.all()), "product_g_l", hours)
    s2 = science.interpolate(science.to_points(b2.readings.all()), "product_g_l", hours)
    assert s1 == [0.0, 5.0, 10.0, None]   # None after the batch ended
    env = science.envelope([s1, s2])
    assert env["min"] == [0.0, 3.0, 6.0, None] and env["max"] == [0.0, 5.0, 10.0, None] and env["mean"][1] == 4.0


# ---------- API ----------

@pytest.mark.django_db
def test_readings_crud_permissions_and_validation(admin, viewer):
    b = mk_batch()
    url = f"/api/batches/{b.id}/readings/"
    good = dict(timestamp="2026-01-01T08:00:00Z", temperature=30.1, ph=5.0, dissolved_oxygen=60, od600=1.2,
                glucose_g_l=40, product_g_l=0.5, volume_l=100)
    assert admin.post(url, good, format="json").status_code == 201
    assert viewer.post(url, good, format="json").status_code == 403
    assert viewer.get(url).status_code == 200
    r = admin.get(url).json()
    assert r["count"] == 1 and r["results"][0]["od600"] == 1.2
    # optional OD600
    nood = {k: v for k, v in good.items() if k != "od600"} | {"timestamp": "2026-01-01T09:00:00Z"}
    assert admin.post(url, nood, format="json").status_code == 201
    # validation: pH 15, negative glucose, missing field
    assert admin.post(url, good | {"ph": 15}, format="json").status_code == 400
    assert admin.post(url, good | {"glucose_g_l": -1}, format="json").status_code == 400
    assert admin.post(url, {"temperature": 30}, format="json").status_code == 400
    # bulk list + all-or-nothing
    bulk = [good | {"timestamp": f"2026-01-02T0{i}:00:00Z"} for i in range(3)]
    assert admin.post(url, bulk, format="json").status_code == 201
    assert admin.post(url, bulk + [good | {"ph": 99}], format="json").status_code == 400
    assert b.readings.count() == 5
    # since filter + bad since + unknown batch
    assert admin.get(url + "?since=2026-01-01T08:30:00Z").json()["count"] == 4
    assert admin.get(url + "?since=garbage").status_code == 400
    assert admin.get("/api/batches/99999/readings/").status_code == 404
    # unauthenticated
    assert APIClient().get(url).status_code == 401


@pytest.mark.django_db
def test_readings_csv_import(admin, viewer):
    b = mk_batch()
    url = f"/api/batches/{b.id}/readings/import-csv/"
    csv = (
        "timestamp,temperature,ph,dissolved_oxygen,od600,glucose_g_l,product_g_l,volume_l\n"
        "2026-01-01T08:00:00Z,30.0,5.0,80,1.0,50,0,100\n"
        "2026-01-01T09:00:00Z,30.2,5.0,70,,48,0.4,100\n"
    )
    f = lambda body, name="r.csv": {"file": SimpleUploadedFile(name, body.encode(), content_type="text/csv")}  # noqa: E731
    assert viewer.post(url, f(csv), format="multipart").status_code == 403
    r = admin.post(url, f(csv), format="multipart")
    assert r.status_code == 201 and r.json()["created_count"] == 2
    assert b.readings.filter(od600__isnull=True).count() == 1
    # one bad row rejects everything
    bad = csv + "2026-01-01T10:00:00Z,30,99,70,1,40,1,100\n"
    r = admin.post(url, f(bad), format="multipart")
    assert r.status_code == 400 and b.readings.count() == 2
    # missing column, formula injection, wrong extension
    assert admin.post(url, f("timestamp,temperature\n2026,1\n"), format="multipart").status_code == 400
    inj = csv.replace("50,0,100", "=1+1,0,100")
    assert admin.post(url, f(inj), format="multipart").status_code == 400
    assert admin.post(url, f(csv, "r.txt"), format="multipart").status_code == 400


@pytest.mark.django_db
def test_batch_csv_import_writes_a_reading(admin):
    csv = "batch_code,name,organism,current_temperature,current_ph,dissolved_oxygen,substrate_concentration,product_yield,volume_liters\nIMP-1,Imported,E. coli,36.5,6.9,40,22,3.5,300\n"
    r = admin.post("/api/batches/import-csv/", {"file": SimpleUploadedFile("b.csv", csv.encode(), content_type="text/csv")}, format="multipart")
    assert r.status_code == 201
    rd = BatchReading.objects.get(batch__batch_code="IMP-1")
    assert (rd.temperature, rd.ph, rd.glucose_g_l, rd.product_g_l, rd.volume_l) == (36.5, 6.9, 22.0, 3.5, 300.0)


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
        assert g.status == "completed" and g.readings.count() >= 49
        k = science.yield_kpis(science.to_points(g.readings.all()))
        assert 0 < k["yp_s"] < 1 and k["titre"] > 0 and k["productivity"] > 0
        s = science.spec_kpis(science.to_points(g.readings.all()), g.target_temperature, g.target_ph, science.do_min_for(g.organism))
        assert s["pct_in_spec_overall"] >= 95, (g.batch_code, s)       # golden = within spec
    # every non-planned demo batch has readings, the planned one has none
    for b in Batch.objects.filter(batch_code__startswith="FERM-"):
        assert (b.readings.count() == 0) == (b.status == "planned"), b.batch_code


@pytest.mark.django_db
def test_seed_is_deterministic_and_idempotent(seeded, monkeypatch):
    def snap():
        return list(BatchReading.objects.filter(batch__batch_code="GOLD-SCE-A").values_list("temperature", "ph", "product_g_l"))
    first = snap()
    n = BatchReading.objects.count()
    call_command("seed_demo", stdout=StringIO())
    assert BatchReading.objects.count() == n and snap() == first


@pytest.mark.django_db
def test_seeded_scenarios_show_expected_process_behaviour(seeded):
    def spec(code):
        b = Batch.objects.get(batch_code=code)
        return science.spec_kpis(science.to_points(b.readings.all()), b.target_temperature, b.target_ph, science.do_min_for(b.organism))
    assert spec("FERM-2026-007")["pct_in_spec_overall"] < 70      # aborted run: excursions
    assert spec("FERM-2026-007")["max_abs_dev_temperature"] > 4
    assert spec("FERM-2026-002")["max_abs_dev_temperature"] > 1.5  # E. coli temperature drift
    b = Batch.objects.get(batch_code="FERM-2026-007")
    assert (b.current_temperature, b.current_ph) == (41.8, 8.1)    # stored values still consistent with alerts
    # batch 004 has no OD600 -> Yx/s not reported
    p = science.to_points(Batch.objects.get(batch_code="FERM-2026-004").readings.all())
    assert science.yield_kpis(p)["yx_s"] is None and science.yield_kpis(p)["yp_s"] is not None


@pytest.mark.django_db
def test_seeded_analytics_endpoint_end_to_end(seeded):
    c = APIClient()
    tok = c.post("/api/auth/login/", {"email": "viewer@ferovia.local", "password": "SeedPass!12345"}, format="json").json()["access"]
    c.credentials(HTTP_AUTHORIZATION=f"Bearer {tok}")
    d = c.get("/api/dashboard/analytics/").json()
    assert len(d["organisms"]) == 7
    for o in d["organisms"]:
        assert o["golden_count"] == 2 and o["envelope"] and len(o["envelope"]["max"]) == 25
        assert o["envelope"]["min"][0] is not None
    yeast = next(o for o in d["organisms"] if o["organism"] == "Saccharomyces cerevisiae")
    assert yeast["summary"]["yp_s"]["n"] == 2 and 0.3 < yeast["summary"]["yp_s"]["mean"] < 0.6
