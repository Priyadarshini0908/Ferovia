"""Add the lifecycle permission codes to the seeded roles (Operator: upstream/downstream; QC: reject, product QC, release).

Additive: codes are added to the existing lists, nothing is taken away, and roles an Admin created are not touched.
"""
from django.db import migrations

ADDED = {
    "Process Operator": ["upstream.record", "downstream.record"],
    "QC Analyst": ["sample.reject", "product_qc.enter", "batch.release"],
}


def _forward(apps, schema_editor):
    Designation = apps.get_model("core", "Designation")
    for name, codes in ADDED.items():
        for d in Designation.objects.filter(name=name):
            d.permissions = list(d.permissions) + [c for c in codes if c not in d.permissions]
            d.save(update_fields=["permissions"])


def _backward(apps, schema_editor):
    Designation = apps.get_model("core", "Designation")
    for name, codes in ADDED.items():
        for d in Designation.objects.filter(name=name):
            d.permissions = [c for c in d.permissions if c not in codes]
            d.save(update_fields=["permissions"])


class Migration(migrations.Migration):
    dependencies = [("core", "0009_profile_extras")]
    operations = [migrations.RunPython(_forward, _backward)]
