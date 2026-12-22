"""Part 4: KPI formulas (hand-computed), % of theoretical + check-data flag, freezing on Completed, grouping, best past batch."""

import math

import pytest
from rest_framework.test import APIClient

from batches import science
from batches.models import Batch, Organism, Sample
from core.models import User, UserRole

PW = "KpiPass!123456"


def _client(role):
    User.objects.create_user(email=f"{role}@kpi.test", password=PW, full_name=role, role=role)
    c = APIClient()
    tok = c.post("/api/auth/login/", {"email": f"{role}@kpi.test", "password": PW}, format="json").json()["access"]
    c.credentials(HTTP_AUTHORIZATION=f"Bearer {tok}")
    return c


@pytest.fixture(autouse=True)
def _clear():
    from django.core.cache import cache
    cache.clear()


@pytest.fixture
def admin(db):
    return _client(UserRole.ADMIN)


def mk(code="K1", organism="Saccharomyces cerevisiae", status="active", golden=False):
    return Batch.objects.create(batch_code=code, name=code, organism=organism, status=status, is_golden=golden)


def samples(batch, rows):
    """rows: (t, X g/L, S g/L, P g/L); biomass given directly as DCW."""
    Sample.objects.bulk_create(Sample(batch=batch, time_h=t, biomass_g_l=x, biomass_method="DCW", substrate_g_l=s, product_g_l=p) for t, x, s, p in rows)


@pytest.mark.django_db
def test_all_kpis_hand_computed():
    b = mk()
    # t=0: X 1, S 100, P 0 ; t=10: X 5, S 20, P 38  (S. cerevisiae theoretical Yps = 0.511)
    samples(b, [(0, 1.0, 100.0, 0.0), (5, 2.0, 70.0, 20.0), (10, 5.0, 20.0, 38.0)])
    k = science.batch_kpis(b)
    assert k["titre"] == 38.0                                   # P_end
    assert k["yp_s"] == 0.475                                   # (38-0)/(100-20)
    assert k["pct_of_theoretical"] == round(100 * 0.475 / 0.511, 1)   # 93.0
    assert k["yx_s"] == 0.05                                    # (5-1)/80
    assert k["productivity"] == 3.8                             # 38 g/L over 10 h
    assert k["substrate_conversion_pct"] == 80.0                # (100-20)/100
    mu_max_obs = max(math.log(2 / 1) / 5, math.log(5 / 2) / 5)  # 0.1833 1/h (second interval)
    assert k["max_mu_obs"] == round(mu_max_obs, 4)
    assert k["doubling_time_h"] == round(math.log(2) / mu_max_obs, 2)
    assert k["check_data"] is False and k["frozen"] is False and k["biomass_estimated"] is False
    assert k["samples"] == 3 and k["duration_h"] == 10.0


@pytest.mark.django_db
def test_above_theoretical_yield_is_flagged_check_data():
    b = mk()
    samples(b, [(0, 1.0, 50.0, 0.0), (8, 3.0, 30.0, 12.0)])    # Yp/s = 12/20 = 0.6 > 0.511
    k = science.batch_kpis(b)
    assert k["yp_s"] == 0.6 and k["check_data"] is True and "check the data" in k["check_data_reasons"][0]
    assert k["pct_of_theoretical"] == round(100 * 0.6 / 0.511, 1)


@pytest.mark.django_db
def test_no_theoretical_yield_means_no_percentage_and_no_flag():
    b = mk("K2", "Escherichia coli")                            # recombinant protein: no stoichiometric maximum
    assert Organism.objects.get(name="Escherichia coli").theoretical_yps is None
    samples(b, [(0, 1.0, 20.0, 0.0), (8, 3.0, 10.0, 9.0)])
    k = science.batch_kpis(b)
    assert k["yp_s"] == 0.9 and k["pct_of_theoretical"] is None and k["check_data"] is False


@pytest.mark.django_db
def test_estimated_biomass_is_labelled_and_missing_data_gives_none():
    b = mk()
    Sample.objects.create(batch=b, time_h=0, od600=2.0, substrate_g_l=50, product_g_l=0)
    Sample.objects.create(batch=b, time_h=8, od600=10.0, substrate_g_l=30, product_g_l=8)
    k = science.batch_kpis(b)
    assert k["biomass_estimated"] is True and k["yx_s"] == round((10 * 0.4 - 2 * 0.4) / 20, 3)
    one = mk("K3")
    Sample.objects.create(batch=one, time_h=0, substrate_g_l=50, product_g_l=0)
    k1 = science.batch_kpis(one)
    assert k1["yp_s"] is None and k1["max_mu_obs"] is None and k1["doubling_time_h"] is None and k1["productivity"] is None
    assert science.batch_kpis(mk("K4"))["titre"] is None        # no samples at all


@pytest.mark.django_db
def test_kpis_freeze_when_completed_and_unfreeze_when_reopened(admin):
    b = mk("F1")
    samples(b, [(0, 1.0, 100.0, 0.0), (10, 5.0, 20.0, 38.0)])
    assert admin.patch(f"/api/batches/{b.id}/", {"status": "completed"}, format="json").status_code == 200
    b.refresh_from_db()
    assert b.kpi_snapshot["titre"] == 38.0 and b.kpi_frozen_at is not None
    # a later sample is refused while completed, so the frozen results cannot change
    r = admin.post(f"/api/batches/{b.id}/samples/", {"time_h": 12, "substrate_g_l": 10, "product_g_l": 50, "od600": 20}, format="json")
    assert r.status_code == 400 and "Reopen the batch to change samples" in str(r.json())
    d = admin.get(f"/api/batches/{b.id}/kpis/").json()
    assert d["kpis"]["titre"] == 38.0 and d["kpis"]["frozen"] is True and d["kpis"]["frozen_at"]
    # re-open -> live again; the sample can now be added and is included
    assert admin.patch(f"/api/batches/{b.id}/", {"status": "active", "reason": "Late sample to add"}, format="json").status_code == 200
    assert admin.post(f"/api/batches/{b.id}/samples/", {"time_h": 12, "substrate_g_l": 10, "product_g_l": 50, "od600": 20}, format="json").status_code == 201
    d = admin.get(f"/api/batches/{b.id}/kpis/").json()
    assert d["kpis"]["frozen"] is False and d["kpis"]["titre"] == 50.0
    # units are returned with the KPIs
    assert d["units"]["productivity"] == "g/L/h" and d["units"]["pct_of_theoretical"] == "%" and d["units"]["max_mu_obs"] == "1/h"


@pytest.mark.django_db
def test_completing_a_batch_without_samples_freezes_nothing():
    b = mk("F2", status="completed")
    b.refresh_from_db()
    assert b.kpi_snapshot is None


@pytest.mark.django_db
def test_dashboard_groups_by_organism_and_product_without_cross_organism_averages(admin):
    y1, y2, e1 = mk("Y1"), mk("Y2"), mk("E1", "Escherichia coli")
    samples(y1, [(0, 1, 100, 0), (10, 5, 20, 38)])      # Yp/s 0.475
    samples(y2, [(0, 1, 100, 0), (10, 5, 20, 40)])      # Yp/s 0.5
    samples(e1, [(0, 1, 20, 0), (10, 5, 10, 2)])        # Yp/s 0.2
    d = admin.get("/api/dashboard/analytics/").json()
    orgs = {o["organism"]: o for o in d["organisms"]}
    assert set(orgs) == {"Saccharomyces cerevisiae", "Escherichia coli"}
    y, e = orgs["Saccharomyces cerevisiae"], orgs["Escherichia coli"]
    assert y["product"] == "ethanol" and e["product"] == "recombinant protein" and y["theoretical_yps"] == 0.511 and e["theoretical_yps"] is None
    assert y["summary"]["yp_s"]["mean"] == round((0.475 + 0.5) / 2, 3) and y["summary"]["yp_s"]["n"] == 2
    assert e["summary"]["yp_s"]["mean"] == 0.2 and e["summary"]["pct_of_theoretical"]["mean"] is None
    for key in ("substrate_conversion_pct", "max_mu_obs", "doubling_time_h"):
        assert key in y["summary"]
    # the summary endpoint no longer averages T / pH / yield over all batches (mixed organisms)
    s = admin.get("/api/dashboard/summary/").json()
    assert not any(k.startswith("avg_") for k in s)


@pytest.mark.django_db
def test_best_past_batch_comparison(admin):
    cur = mk("C1", status="active")
    a, b = mk("P1", status="completed"), mk("P2", status="completed")
    other = mk("O1", "Escherichia coli", status="completed")
    samples(cur, [(0, 1.0, 100, 0), (6, 3.0, 60, 12)])
    samples(a, [(0, 1.0, 100, 0), (10, 5.0, 20, 30)])
    samples(b, [(0, 1.0, 100, 0), (10, 6.0, 20, 40)])          # best titre of the yeast batches
    samples(other, [(0, 1.0, 100, 0), (10, 6.0, 20, 99)])      # higher titre but another organism: must be ignored
    for x in (a, b, other):
        x.freeze_kpis()
    d = admin.get(f"/api/batches/{cur.id}/golden-compare/").json()
    assert d["best_batch"]["batch_code"] == "P2" and d["best_batch"]["titre"] == 40.0 and d["unit"] == "g/L" and d["variable"] == "biomass_g_l"
    assert len(d["hours"]) == len(d["current"]) == len(d["best"]) == 25
    assert d["current"][0] == 1.0 and d["current"][-1] is None          # current run is shorter than the best one
    assert d["best"][-1] == 6.0
    assert admin.get(f"/api/batches/{cur.id}/golden-compare/?variable=bogus").status_code == 400
    assert admin.get("/api/batches/99999/golden-compare/").status_code == 404
    # no past batch of the organism -> best is null, current series is still returned
    lone = mk("L1", "Aspergillus niger")
    samples(lone, [(0, 1.0, 100, 0), (6, 2.0, 60, 5)])
    d = admin.get(f"/api/batches/{lone.id}/golden-compare/").json()
    assert d["best_batch"] is None and d["best"] is None and d["current"][0] == 1.0


def test_check_data_names_the_samples_and_the_values_it_came_from():
    """The warning says which measurements gave the impossible yield (first and last sample with substrate and product) and which sample is the suspect."""
    from batches.science import Point, compute_kpis
    pts = [Point(t=0, temperature=None, ph=None, dissolved_oxygen=None, od600=None, glucose_g_l=100, product_g_l=0, biomass_g_l=1),
           Point(t=24, temperature=None, ph=None, dissolved_oxygen=None, od600=None, glucose_g_l=20, product_g_l=95, biomass_g_l=8)]
    k = compute_kpis(pts, 0.511)
    assert k["check_data"] and k["check_data_samples"] == [{"time_h": 0, "role": "first"}, {"time_h": 24, "role": "last"}]
    why = k["check_data_reasons"][0]
    assert "t = 0 h" in why and "t = 24 h" in why and "product rose 95.0 g/L" in why and "check the data" in why
    assert compute_kpis(pts[:1], 0.511)["check_data_samples"] == []
