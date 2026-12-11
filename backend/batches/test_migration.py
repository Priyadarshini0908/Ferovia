"""The data migration must split every legacy BatchReading into one online Reading and one offline Sample, and seed organisms."""

from datetime import datetime, timedelta, timezone as dt_tz

import pytest
from django.db import connection
from django.db.migrations.executor import MigrationExecutor


@pytest.mark.django_db(transaction=True)
def test_legacy_batchreading_is_migrated_into_reading_and_sample():
    ex = MigrationExecutor(connection)
    ex.migrate([("batches", "0004_batch_readings_golden")])
    apps = ex.loader.project_state([("batches", "0004_batch_readings_golden")]).apps
    Batch, BatchReading = apps.get_model("batches", "Batch"), apps.get_model("batches", "BatchReading")
    b = Batch.objects.create(batch_code="MIG-1", name="m", organism="Saccharomyces cerevisiae", substrate_concentration=44.0, biomass_concentration=2.5)
    other = Batch.objects.create(batch_code="MIG-2", name="m2", organism="Unknown sp.")
    t0 = datetime(2026, 1, 1, 8, tzinfo=dt_tz.utc)
    for h, od, g, p in ((0, 1.0, 50.0, 0.0), (2, 3.0, 40.0, 1.5), (5, None, 20.0, 6.0)):
        BatchReading.objects.create(batch=b, timestamp=t0 + timedelta(hours=h), temperature=30.0 + h, ph=5.0, dissolved_oxygen=60.0,
                                    od600=od, glucose_g_l=g, product_g_l=p, volume_l=100.0)

    ex = MigrationExecutor(connection)
    ex.migrate(ex.loader.graph.leaf_nodes())
    apps = ex.loader.project_state(ex.loader.graph.leaf_nodes()).apps
    Batch, Reading, Sample, Organism = (apps.get_model("batches", n) for n in ("Batch", "Reading", "Sample", "Organism"))
    b = Batch.objects.get(batch_code="MIG-1")
    assert b.organism_ref.name == "Saccharomyces cerevisiae" and (b.s0_g_l, b.x0_g_l) == (44.0, 2.5)
    assert Batch.objects.get(batch_code="MIG-2").organism_ref is None
    rd = list(Reading.objects.filter(batch=b).order_by("time_h").values_list("time_h", "temperature_c", "ph", "do_pct"))
    assert rd == [(0.0, 30.0, 5.0, 60.0), (2.0, 32.0, 5.0, 60.0), (5.0, 35.0, 5.0, 60.0)]
    sm = list(Sample.objects.filter(batch=b).order_by("time_h").values_list("time_h", "od600", "substrate_g_l", "product_g_l"))
    assert sm == [(0.0, 1.0, 50.0, 0.0), (2.0, 3.0, 40.0, 1.5), (5.0, None, 20.0, 6.0)]
    assert Organism.objects.count() >= 6
    with pytest.raises(LookupError):
        apps.get_model("batches", "BatchReading")       # the legacy model is gone: no two parallel models
