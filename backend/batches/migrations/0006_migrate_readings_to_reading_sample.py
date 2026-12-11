"""Data migration: seed organism presets, link batches to organisms, and split each legacy BatchReading into an online
Reading (T, pH, DO) and an offline Sample (OD600, substrate, product). Legacy volume_l is dropped (batch mode: constant volume,
Batch.volume_liters holds it)."""

from django.db import migrations

from batches.organism_defaults import KEYWORDS, ORGANISM_DEFAULTS


def forward(apps, schema_editor):
    Organism = apps.get_model("batches", "Organism")
    Batch = apps.get_model("batches", "Batch")
    BatchReading = apps.get_model("batches", "BatchReading")
    Reading = apps.get_model("batches", "Reading")
    Sample = apps.get_model("batches", "Sample")

    for d in ORGANISM_DEFAULTS:
        Organism.objects.get_or_create(name=d["name"], defaults=d)

    for b in Batch.objects.all():
        low = (b.organism or "").lower()
        preset = next((p for kw, p in KEYWORDS if kw in low), None)
        org = Organism.objects.filter(name=preset).first() if preset else Organism.objects.filter(name__iexact=b.organism).first()
        b.organism_ref = org
        b.s0_g_l = b.substrate_concentration if b.s0_g_l is None else b.s0_g_l
        b.x0_g_l = b.biomass_concentration if b.x0_g_l is None else b.x0_g_l
        b.save(update_fields=["organism_ref", "s0_g_l", "x0_g_l"])

    for b in Batch.objects.all():
        rows = list(BatchReading.objects.filter(batch=b).order_by("timestamp", "id"))
        if not rows:
            continue
        t0 = rows[0].timestamp
        readings, samples = [], []
        for r in rows:
            t = round((r.timestamp - t0).total_seconds() / 3600.0, 4)
            readings.append(Reading(batch=b, time_h=t, temperature_c=r.temperature, ph=r.ph, do_pct=r.dissolved_oxygen, source="manual"))
            samples.append(Sample(batch=b, time_h=t, biomass_method="OD600", od600=r.od600, substrate_g_l=r.glucose_g_l,
                                  product_g_l=r.product_g_l, method_note="migrated from legacy reading"))
        Reading.objects.bulk_create(readings)
        Sample.objects.bulk_create(samples)


class Migration(migrations.Migration):
    dependencies = [("batches", "0005_organisms_readings_samples")]
    operations = [migrations.RunPython(forward, migrations.RunPython.noop)]
