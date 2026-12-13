"""admin stays Admin; operator -> Employee/Process Operator; the demo viewer@ferovia.local -> Employee/QC Analyst.

Every other former viewer (self-registered, test accounts) becomes an Employee with no designation (view-only), so no
account gains write access without an Admin choosing it.
"""

from django.db import migrations

# frozen copy: a migration must not change when core/permission_codes.py does
_SEED = {
    "Process Operator": ["batch.view", "batch.create", "reading.add", "alert.acknowledge", "simulator.run", "report.generate", "device.view"],
    "QC Analyst": ["batch.view", "sample.manage", "batch.complete", "alert.acknowledge", "simulator.run", "report.generate"],
    "Process Engineer": ["batch.view", "batch.create", "batch.edit_setpoints", "batch.complete", "batch.reopen", "reading.add", "sample.manage",
                         "alert.acknowledge", "simulator.run", "ai.recommend", "report.generate", "device.view"],
}
_DEMO_VIEWER = "viewer@ferovia.local"


def forwards(apps, schema_editor):
    Designation = apps.get_model("core", "Designation")
    User = apps.get_model("core", "User")
    made = {name: Designation.objects.get_or_create(name=name, defaults={"permissions": codes})[0] for name, codes in _SEED.items()}
    User.objects.filter(role="operator").update(role="employee", designation_ref=made["Process Operator"])
    User.objects.filter(role="viewer", email__iexact=_DEMO_VIEWER).update(role="employee", designation_ref=made["QC Analyst"])
    User.objects.filter(role="viewer").update(role="employee")   # no designation: view-only


def backwards(apps, schema_editor):
    User = apps.get_model("core", "User")
    User.objects.filter(role="employee", designation_ref__name="QC Analyst").update(role="viewer")
    User.objects.filter(role="employee", designation_ref__isnull=True).update(role="viewer")   # rolling back must not grant write access
    User.objects.filter(role="employee").update(role="operator")


class Migration(migrations.Migration):
    dependencies = [("core", "0004_designation")]
    operations = [migrations.RunPython(forwards, backwards)]
