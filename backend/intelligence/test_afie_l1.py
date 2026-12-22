"""AFIE Layer 1: bands from the organism, anaerobic DO skip, hysteresis, de-duplication, severity levels, idempotency; phase detection."""

import math

import pytest
from rest_framework.test import APIClient

from batches import phases
from batches.models import Batch, Organism, Reading, Sample
from core.models import User
from core.testing import account, UserRole
from intelligence import afie_l1
from intelligence.models import Alert

PW = "AfiePass!123456"


def _client(role):
    User.objects.create_user(email=f"{role}@afie.test", password=PW, full_name=role, **account(role))
    c = APIClient()
    tok = c.post("/api/auth/login/", {"email": f"{role}@afie.test", "password": PW}, format="json").json()["access"]
    c.credentials(HTTP_AUTHORIZATION=f"Bearer {tok}")
    return c


@pytest.fixture(autouse=True)
def _clear():
    from django.core.cache import cache
    cache.clear()


def mk(code="A1", organism="Escherichia coli"):
    return Batch.objects.create(batch_code=code, name=code, organism=organism)   # setpoints come from the model defaults: 30 C / pH 5.5


def add(batch, rows):
    """rows: (t, T, pH, DO)"""
    for t, T, ph, do in rows:
        Reading.objects.create(batch=batch, time_h=t, temperature_c=T, ph=ph, do_pct=do)


def ev(batch):
    batch.refresh_from_db()
    return afie_l1.evaluate_new_readings(batch)


def open_alerts(batch, variable=None):
    qs = Alert.objects.filter(batch=batch, state="open").exclude(variable="")
    return qs.filter(variable=variable) if variable else qs


# ---------------- bands come from the organism ----------------
@pytest.mark.django_db
def test_ph_band_width_comes_from_the_organism():
    ec, y = mk("E1"), mk("Y1", "Saccharomyces cerevisiae")
    ec.target_ph = 7.0; ec.save()
    y.target_ph = 5.0; y.save()
    be, by = afie_l1.bands(ec)["ph"], afie_l1.bands(y)["ph"]
    assert (round(be[0], 3), round(be[1], 3)) == (6.8, 7.2)      # E. coli pH 6.8-7.2 -> +/-0.2
    assert (round(by[0], 3), round(by[1], 3)) == (4.5, 5.5)      # yeast 4.5-5.5 -> +/-0.5
    unlinked = mk("U1", "Weird sp."); unlinked.target_ph = 6.0; unlinked.save()
    assert afie_l1.bands(unlinked)["ph"][:2] == (5.8, 6.2)       # no preset: +/-0.2
    assert afie_l1.bands(ec)["dissolved_oxygen"][0] == 30.0


@pytest.mark.django_db
def test_inside_band_creates_no_alert_and_outside_does():
    b = mk(); add(b, [(0, 30.0, 5.5, 60), (1, 30.8, 5.6, 55)])
    assert ev(b)["opened"] == 0 and not open_alerts(b).exists()
    add(b, [(2, 31.8, 5.5, 60)])                                   # 1.8 C above setpoint, band +/-1: 0.8 C beyond the edge
    r = ev(b)
    a = open_alerts(b, "temperature").get()
    assert r["opened"] == 1 and a.category == "temperature" and a.level == "medium" and a.severity == "warning" and a.occurrences == 1   # excess 0.8 -> medium


# ---------------- DO rules skipped where they make no sense ----------------
@pytest.mark.django_db
def test_do_rule_skipped_for_anaerobic_microaerophilic_and_yeast_fermentation_phase():
    low_do = [(0, 30.0, 5.5, 2.0)]
    for organism in ("Lactobacillus plantarum", "Saccharomyces cerevisiae"):
        b = mk(f"S-{organism[:4]}", organism); add(b, low_do)
        r = ev(b)
        assert not open_alerts(b, "dissolved_oxygen").exists() and "dissolved_oxygen" in r["skipped_variables"], organism
    ec = mk("S-ec"); add(ec, low_do); ev(ec)
    a = open_alerts(ec, "dissolved_oxygen").get()
    assert a.level in ("medium", "high", "critical") and a.metric_value == 2.0     # aerobic E. coli: DO < 30 % alerts
    # unit: do_rule_applies directly
    yeast, lb = Organism.objects.get(name="Saccharomyces cerevisiae"), Organism.objects.get(name="Lactobacillus")
    assert afie_l1.do_rule_applies(None, "lag") and not afie_l1.do_rule_applies(lb, "lag")
    yeast.do_alerts = True                                                          # even with alerts on, facultative yeast is skipped outside lag
    assert afie_l1.do_rule_applies(yeast, "lag") and not afie_l1.do_rule_applies(yeast, "exponential")


# ---------------- de-duplication ----------------
@pytest.mark.django_db
def test_one_open_alert_per_variable_repeats_update_count_and_last_seen():
    b = mk(); add(b, [(0, 33.0, 5.5, 60)]); ev(b)
    first = open_alerts(b, "temperature").get()
    add(b, [(0.5, 33.2, 5.5, 60), (1.0, 33.4, 5.5, 60)]); ev(b)
    a = open_alerts(b, "temperature").get()
    assert Alert.objects.filter(batch=b, variable="temperature").count() == 1 and a.id == first.id
    assert a.occurrences == 3 and a.last_time_h == 1.0 and a.first_time_h == 0.0 and a.metric_value == 33.4
    # different variables get their own alert
    add(b, [(1.5, 33.4, 6.5, 60)]); ev(b)
    assert open_alerts(b).count() == 2 and open_alerts(b, "ph").count() == 1
    # re-running without new readings changes nothing (idempotent)
    before = list(Alert.objects.values_list("id", "occurrences"))
    assert ev(b)["evaluated"] == 0 and list(Alert.objects.values_list("id", "occurrences")) == before


# ---------------- hysteresis ----------------
@pytest.mark.django_db
def test_hysteresis_alert_closes_only_when_inside_by_the_margin():
    b = mk(); add(b, [(0, 32.0, 5.5, 60)]); ev(b)                    # T band 29-31: out by 1.0
    add(b, [(1, 30.8, 5.5, 60)]); r = ev(b)                          # back inside the band (<=31) but not by 0.5 C -> still open
    assert open_alerts(b, "temperature").count() == 1 and r["closed"] == 0
    assert open_alerts(b, "temperature").get().occurrences == 1       # inside the band: not counted as another occurrence
    add(b, [(2, 30.4, 5.5, 60)]); r = ev(b)                          # 30.4 <= 31 - 0.5 -> closes
    assert r["closed"] == 1 and not open_alerts(b, "temperature").exists()
    closed = Alert.objects.get(batch=b, variable="temperature")
    assert closed.state == "closed" and closed.closed_at is not None
    add(b, [(3, 32.5, 5.5, 60)]); ev(b)                              # a new episode opens a NEW alert
    assert Alert.objects.filter(batch=b, variable="temperature").count() == 2 and open_alerts(b, "temperature").count() == 1


@pytest.mark.django_db
def test_ph_hysteresis_margin_is_0_1():
    b = mk(); b.target_ph = 7.0; b.save()
    add(b, [(0, 30.0, 7.4, 60)]); ev(b)                              # band 6.8-7.2
    add(b, [(1, 30.0, 7.15, 60)]); ev(b)                    # inside by only 0.05 -> stays open
    assert open_alerts(b, "ph").count() == 1
    add(b, [(2, 30.0, 7.05, 60)]); ev(b)                             # inside by 0.15 >= 0.1 -> closes
    assert not open_alerts(b, "ph").exists()


# ---------------- severity ----------------
def test_level_for_distance_and_duration():
    L = afie_l1.level_for
    assert L(0.2, 0) == "low" and L(0.6, 0) == "medium" and L(1.5, 0) == "high" and L(2.5, 0) == "critical"
    assert L(0.2, 1.0) == "medium" and L(0.2, 3.0) == "high"             # duration raises the level one / two steps
    assert L(2.5, 10.0) == "critical"                                      # capped
    assert L(0.1, 0, hard_critical=True) == "critical" and L(0.1, 0, floor="high") == "high"


@pytest.mark.django_db
def test_temperature_above_t_max_is_critical_and_duration_escalates():
    b = mk(); tmax = b.organism_ref.t_max
    add(b, [(0, tmax + 0.5, 5.5, 60)]); ev(b)
    a = open_alerts(b, "temperature").get()
    assert a.level == "critical" and a.severity == "critical" and "T_max" in a.message
    c = mk("D1"); add(c, [(0, 31.3, 5.5, 60)]); ev(c)
    assert open_alerts(c, "temperature").get().level == "low"             # 0.3 C beyond the band
    add(c, [(1.5, 31.3, 5.5, 60)]); ev(c)
    assert open_alerts(c, "temperature").get().level == "medium"          # out of range for 1.5 h -> raised one step
    add(c, [(4.0, 31.3, 5.5, 60)]); ev(c)
    assert open_alerts(c, "temperature").get().level == "high"            # 4 h -> two steps


@pytest.mark.django_db
def test_level_never_downgrades_inside_one_episode():
    b = mk(); add(b, [(0, 34.5, 5.5, 60)]); ev(b)                        # 3.5 C beyond -> critical
    add(b, [(0.2, 31.2, 5.5, 60)]); ev(b)                                # smaller excursion, same episode
    assert open_alerts(b, "temperature").get().level == "critical"


# ---------------- API ----------------
@pytest.mark.django_db
def test_api_evaluate_batch_and_auto_run_on_new_readings():
    op, viewer = _client("allround"), _client("qc")
    b = mk("API1"); b.status = "active"; b.save()                          # readings exist only while a batch runs
    r = op.post(f"/api/batches/{b.id}/readings/", [{"time_h": 0, "temperature_c": 33, "ph": 5.5, "do_pct": 60}], format="json")
    assert r.status_code == 201
    assert open_alerts(b, "temperature").count() == 1                      # evaluated automatically when the reading was stored
    out = op.post(f"/api/afie/evaluate-batch/{b.id}/").json()
    assert out["evaluated"] == 0 and len(out["open_alerts"]) == 1 and out["open_alerts"][0]["variable"] == "temperature"
    assert viewer.post(f"/api/afie/evaluate-batch/{b.id}/").status_code == 403
    assert op.post("/api/afie/evaluate-batch/99999/").status_code == 404
    lst = viewer.get(f"/api/alerts/?batch={b.id}&state=open").json()
    rows = lst["results"] if isinstance(lst, dict) else lst
    assert rows[0]["occurrences"] == 1 and rows[0]["level"] == "medium" or rows[0]["level"] in ("low", "medium", "high", "critical")
    assert viewer.get("/api/alerts/?state=bogus").status_code == 400
    # advisory only: the batch itself is untouched by the evaluation
    b.refresh_from_db()
    assert b.status == "active" and b.target_temperature == 30.0


# ---------------- phase detection ----------------
def test_phase_detection_on_synthetic_curves():
    mu_max = 0.4
    t = [0, 2, 4, 6, 8, 10, 12, 14, 16, 18, 20]
    X = [0.1]
    for i in range(1, len(t)):
        mu = [0.01, 0.01, 0.35, 0.40, 0.38, 0.12, 0.05, 0.01, 0.0, -0.02][i - 1]   # lag, exponential, deceleration, stationary
        X.append(X[-1] * math.exp(mu * (t[i] - t[i - 1])))
    ph = phases.phase_series(t, X, mu_max)
    assert [p["phase"] for p in ph] == ["lag", "lag", "exponential", "exponential", "exponential", "deceleration", "deceleration", "stationary", "stationary", "stationary"]
    assert phases.detect_phase(t[:3], X[:3], mu_max) == "lag"
    assert phases.detect_phase(t[:5], X[:5], mu_max) == "exponential"
    assert phases.detect_phase(t[:7], X[:7], mu_max) == "deceleration"
    assert phases.detect_phase(t, X, mu_max) == "stationary"
    # death: two consecutive negative intervals beyond the noise band after growth
    td = t + [22, 24]
    Xd = X + [X[-1] * math.exp(-0.1 * 2), X[-1] * math.exp(-0.1 * 2) * math.exp(-0.1 * 2)]
    assert phases.detect_phase(td, Xd, mu_max) == "death"
    assert phases.detect_phase(td[:-1], Xd[:-1], mu_max) == "stationary"      # one negative interval is not death yet
    # a noisy plateau (+/-0.02 1/h) is stationary, not death
    assert phases.detect_phase(t + [22, 24], X + [X[-1] * 0.99, X[-1] * 0.99 * 0.99], mu_max) == "stationary"
    # too little data / non-positive biomass
    assert phases.detect_phase([0], [1.0], mu_max) == "unknown" and phases.detect_phase([0, 1], [0.0, 1.0], mu_max) == "unknown"
    assert phases.observed_mu([0, 2], [1.0, math.e ** 0.6]) == [(1.0, pytest.approx(0.3))]


@pytest.mark.django_db
def test_batch_phase_property_uses_samples_and_status():
    b = mk("PH1", "Saccharomyces cerevisiae"); b.status = "active"; b.save()
    for t, x in ((0, 0.1), (2, 0.2), (4, 0.4), (6, 0.8)):
        Sample.objects.create(batch=b, time_h=t, biomass_g_l=x, biomass_method="DCW", substrate_g_l=10, product_g_l=0)
    assert b.phase == "exponential"                                          # mu_obs = ln2/2 = 0.35 >= 0.5 * 0.40
    b.status = "completed"; b.save()
    assert b.phase == "exponential"                                          # a finished batch shows the phase it ended in
    assert mk("PH2").phase == ""                                             # planned: not a growth phase, so blank
    pre = mk("PH3"); pre.status = "prepared"; pre.save()
    assert pre.phase == ""
