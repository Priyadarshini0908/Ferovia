"""Sample edit / delete (Operator/Admin only), duplicate time_h rejection, biomass-or-OD600, KPIs/phase recompute."""

import pytest
from django.urls import reverse

from batches.models import Batch, BatchStatus, Organism, Sample
from core.tests import api_client, clear_throttle_cache, users  # noqa: F401

pytestmark = pytest.mark.django_db


@pytest.fixture
def batch(users):  # noqa: F811
    org = Organism.objects.get(name="Saccharomyces cerevisiae")
    return Batch.objects.create(batch_code="SE-1", name="s", organism=org.name, organism_ref=org, status=BatchStatus.ACTIVE, volume_liters=5,
                                current_temperature=30, target_temperature=30, current_ph=5, target_ph=5, dissolved_oxygen=40,
                                substrate_concentration=20, biomass_concentration=1, product_yield=0, s0_g_l=20, x0_g_l=0.2, created_by=users["operator"])


def _url(b): return reverse("batch-samples", args=[b.id])
def _detail(b, s): return reverse("batch-sample-detail", args=[b.id, s["id"] if isinstance(s, dict) else s.id])


def _add(client, b, **kw):
    r = client.post(_url(b), kw, format="json")
    assert r.status_code == 201, r.data
    return r.data if isinstance(r.data, dict) else r.data[0]


def test_duplicate_time_rejected_with_clear_message(api_client, users, batch):  # noqa: F811
    api_client.force_authenticate(users["operator"])
    _add(api_client, batch, time_h=6, biomass_g_l=2)
    r = api_client.post(_url(batch), {"time_h": 6, "biomass_g_l": 3}, format="json")
    assert r.status_code == 400 and "already exists" in str(r.data["time_h"][0]) and "6 h" in str(r.data["time_h"][0])
    assert batch.samples.count() == 1


def test_duplicate_time_inside_one_bulk_request_rejected(api_client, users, batch):  # noqa: F811
    api_client.force_authenticate(users["operator"])
    r = api_client.post(_url(batch), [{"time_h": 1, "biomass_g_l": 1}, {"time_h": 1, "biomass_g_l": 2}], format="json")
    assert r.status_code == 400 and batch.samples.count() == 0


def test_biomass_has_priority_over_od600_and_od600_alone_is_estimated(api_client, users, batch):  # noqa: F811
    api_client.force_authenticate(users["operator"])
    both = _add(api_client, batch, time_h=1, biomass_g_l=2.0, od600=10)
    assert both["biomass_value"] == 2.0 and both["biomass_estimated"] is False
    od = _add(api_client, batch, time_h=2, od600=10)
    assert od["biomass_estimated"] is True and od["biomass_value"] == pytest.approx(10 * Organism.objects.get(name="Saccharomyces cerevisiae").gdcw_per_od, rel=1e-3)


def test_edit_sample_updates_values_and_recomputes_kpis(api_client, users, batch):  # noqa: F811
    api_client.force_authenticate(users["operator"])
    for t, x, s, p in [(0, .2, 20, 0), (6, 1, 14, .5), (12, 3, 6, 3)]:
        smp = _add(api_client, batch, time_h=t, biomass_g_l=x, substrate_g_l=s, product_g_l=p)
    k1 = api_client.get(reverse("batch-kpis", args=[batch.id])).data
    r = api_client.patch(_detail(batch, smp), {"product_g_l": 6.0}, format="json")
    assert r.status_code == 200 and r.data["product_g_l"] == 6.0
    k2 = api_client.get(reverse("batch-kpis", args=[batch.id])).data
    assert k2 != k1 and "6" in str(k2.get("kpis", k2).get("titre"))


def test_edit_to_a_taken_time_is_rejected_but_own_time_is_fine(api_client, users, batch):  # noqa: F811
    api_client.force_authenticate(users["operator"])
    a = _add(api_client, batch, time_h=1, biomass_g_l=1)
    b = _add(api_client, batch, time_h=2, biomass_g_l=2)
    assert api_client.patch(_detail(batch, b), {"time_h": 1}, format="json").status_code == 400
    assert api_client.patch(_detail(batch, a), {"time_h": 1, "biomass_g_l": 1.5}, format="json").status_code == 200


def test_edit_cannot_empty_a_sample(api_client, users, batch):  # noqa: F811
    api_client.force_authenticate(users["operator"])
    s = _add(api_client, batch, time_h=1, biomass_g_l=1)
    assert api_client.patch(_detail(batch, s), {"biomass_g_l": None}, format="json").status_code == 400


def test_delete_sample_and_kpis_recompute(api_client, users, batch):  # noqa: F811
    api_client.force_authenticate(users["admin"])
    for t, x, p in [(0, .2, 0), (6, 1, 1), (12, 3, 4)]:
        s = _add(api_client, batch, time_h=t, biomass_g_l=x, product_g_l=p, substrate_g_l=10)
    assert api_client.delete(_detail(batch, s)).status_code == 204
    assert batch.samples.count() == 2
    assert "1" in str(api_client.get(reverse("batch-kpis", args=[batch.id])).data.get("kpis", {}).get("titre", ""))


def test_completed_batch_locks_samples_and_keeps_kpis_frozen(api_client, users, batch):  # noqa: F811
    api_client.force_authenticate(users["operator"])
    for t, x, s, p in [(0, .2, 20, 0), (12, 3, 6, 3)]:
        smp = _add(api_client, batch, time_h=t, biomass_g_l=x, substrate_g_l=s, product_g_l=p)
    batch.status = BatchStatus.COMPLETED; batch.save()
    batch.refresh_from_db(); frozen = dict(batch.kpi_snapshot); assert frozen
    msg = "Reopen the batch to change samples"
    for who in ("operator", "admin"):
        api_client.force_authenticate(users[who])
        for r in (api_client.post(_url(batch), {"time_h": 20, "biomass_g_l": 4}, format="json"),
                  api_client.post(_url(batch), [{"time_h": 21, "biomass_g_l": 4}], format="json"),
                  api_client.patch(_detail(batch, smp), {"product_g_l": 9.0}, format="json"),
                  api_client.delete(_detail(batch, smp))):
            assert r.status_code == 400 and msg in str(r.data)
    from django.core.files.uploadedfile import SimpleUploadedFile
    csv = SimpleUploadedFile("s.csv", b"time_h,biomass_g_l\n30,5\n", content_type="text/csv")
    r = api_client.post(reverse("batch-samples-import", args=[batch.id]), {"file": csv}, format="multipart")
    assert r.status_code == 400 and msg in str(r.data)
    assert batch.samples.count() == 2
    batch.refresh_from_db(); assert batch.kpi_snapshot == frozen
    # reopening unlocks editing and the KPIs are live again
    batch.status = BatchStatus.ACTIVE; batch.save()
    assert api_client.patch(_detail(batch, smp), {"product_g_l": 9.0}, format="json").status_code == 200
    assert api_client.delete(_detail(batch, smp)).status_code == 204


def test_viewer_cannot_edit_or_delete_and_anonymous_is_401(api_client, users, batch):  # noqa: F811
    api_client.force_authenticate(users["operator"])
    s = _add(api_client, batch, time_h=1, biomass_g_l=1)
    api_client.force_authenticate(users["viewer"])
    assert api_client.get(_detail(batch, s)).status_code == 200
    assert api_client.patch(_detail(batch, s), {"biomass_g_l": 5}, format="json").status_code == 403
    assert api_client.delete(_detail(batch, s)).status_code == 403
    assert Sample.objects.filter(pk=s["id"]).exists()
    api_client.force_authenticate(None)
    assert api_client.delete(_detail(batch, s)).status_code == 401


def test_sample_of_another_batch_is_404(api_client, users, batch):  # noqa: F811
    api_client.force_authenticate(users["operator"])
    other = Batch.objects.create(batch_code="SE-2", name="o", organism="x", status=BatchStatus.ACTIVE, created_by=users["operator"])
    s = _add(api_client, other, time_h=1, biomass_g_l=1)
    assert api_client.delete(reverse("batch-sample-detail", args=[batch.id, s["id"]])).status_code == 404
