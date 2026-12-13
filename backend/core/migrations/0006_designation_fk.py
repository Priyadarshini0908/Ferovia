import django.db.models.deletion
from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [("core", "0005_migrate_roles")]

    operations = [
        migrations.RemoveField(model_name="user", name="designation"),
        migrations.RenameField(model_name="user", old_name="designation_ref", new_name="designation"),
        migrations.AlterField(
            model_name="user",
            name="designation",
            field=models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name="users", to="core.designation"),
        ),
        migrations.AlterField(
            model_name="user",
            name="role",
            field=models.CharField(choices=[("admin", "Admin"), ("employee", "Employee")], default="employee", max_length=20),
        ),
    ]
