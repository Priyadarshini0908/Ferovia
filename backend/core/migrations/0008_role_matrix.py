"""Segregation of duties: put the three standard designations on the new matrix. Custom designations are not touched."""

from django.db import migrations

# frozen copy: a migration must not change when core/permission_codes.py does
NEW = {
    "Process Operator": ["batch.view", "batch.operate", "reading.add", "alert.acknowledge", "device.view"],
    "QC Analyst": ["batch.view", "sample.manage", "qc.verify", "report.generate"],
    "Process Engineer": ["batch.view", "batch.create", "batch.edit_setpoints", "batch.complete", "simulator.run", "ai.recommend",
                         "report.generate", "device.view", "alert.thresholds"],
}
OLD = {
    "Process Operator": ["batch.view", "batch.create", "reading.add", "alert.acknowledge", "simulator.run", "report.generate", "device.view"],
    "QC Analyst": ["batch.view", "batch.complete", "sample.manage", "alert.acknowledge", "simulator.run", "report.generate"],
    "Process Engineer": ["batch.view", "batch.create", "batch.edit_setpoints", "batch.complete", "batch.reopen", "reading.add", "sample.manage",
                         "alert.acknowledge", "simulator.run", "ai.recommend", "report.generate", "device.view"],
}


def _apply(apps, matrix):
    designations = apps.get_model("core", "Designation").objects
    for name, codes in matrix.items():
        designations.filter(name=name).update(permissions=codes)


class Migration(migrations.Migration):
    dependencies = [("core", "0007_account_admin")]
    operations = [migrations.RunPython(lambda apps, se: _apply(apps, NEW), lambda apps, se: _apply(apps, OLD))]
