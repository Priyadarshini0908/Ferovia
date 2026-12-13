"""0004-0006: admin stays Admin, operator -> Process Operator, only viewer@ferovia.local -> QC Analyst, other viewers -> view-only."""

import pytest
from django.db import connection
from django.db.migrations.executor import MigrationExecutor

BEFORE = [("core", "0003_user_profile_fields")]


@pytest.mark.django_db(transaction=True)   # pytest-django runs these after the others
def test_existing_users_are_migrated_to_designations():
    executor = MigrationExecutor(connection)
    latest = executor.loader.graph.leaf_nodes()
    executor.migrate(BEFORE)
    try:
        old = executor.loader.project_state(BEFORE).apps.get_model("core", "User")
        for i, (email, role) in enumerate([("a@m.test", "admin"), ("o@m.test", "operator"), ("v@m.test", "viewer")]):
            old.objects.create(email=email, role=role, designation="free text", password="x", full_name=str(i))
        executor = MigrationExecutor(connection)
        executor.loader.build_graph()
        executor.migrate(latest)
        from core.models import User

        got = {u.email: (u.role, u.designation.name if u.designation else None) for u in User.objects.filter(email__endswith="@m.test")}
        assert got == {"a@m.test": ("admin", None), "o@m.test": ("employee", "Process Operator"), "v@m.test": ("employee", None)}
    finally:
        executor = MigrationExecutor(connection)
        executor.loader.build_graph()
        executor.migrate(executor.loader.graph.leaf_nodes())


@pytest.mark.django_db(transaction=True)
def test_real_upgrade_path_old_demo_accounts_then_seed_demo(monkeypatch):
    """What Render does: existing operator@/viewer@/admin@ accounts are migrated, then seed_demo runs on top."""
    from django.core.management import call_command

    executor = MigrationExecutor(connection)
    latest = executor.loader.graph.leaf_nodes()
    executor.migrate(BEFORE)
    try:
        old = executor.loader.project_state(BEFORE).apps.get_model("core", "User")
        for email, role in [("admin@ferovia.local", "admin"), ("operator@ferovia.local", "operator"), ("viewer@ferovia.local", "viewer")]:
            old.objects.create(email=email, role=role, password="x")
        executor = MigrationExecutor(connection)
        executor.loader.build_graph()
        executor.migrate(latest)
        for name in ("SEED_ADMIN_PASSWORD", "SEED_OPERATOR_PASSWORD", "SEED_VIEWER_PASSWORD"):
            monkeypatch.setenv(name, "SeedPass!12345")
        call_command("seed_demo", verbosity=0)
        from core.models import User

        got = {u.email: (u.role, u.designation.name if u.designation else None) for u in User.objects.all()}
        assert got == {
            "admin@ferovia.local": ("admin", None),
            "operator@ferovia.local": ("employee", "Process Operator"),
            "viewer@ferovia.local": ("employee", "QC Analyst"),
            "qc@ferovia.local": ("employee", "QC Analyst"),
            "engineer@ferovia.local": ("employee", "Process Engineer"),
        }
    finally:
        executor = MigrationExecutor(connection)
        executor.loader.build_graph()
        executor.migrate(executor.loader.graph.leaf_nodes())


@pytest.mark.django_db(transaction=True)
def test_only_the_demo_viewer_gets_qc_analyst_other_viewers_stay_view_only():
    """Self-registered and test viewer accounts must not gain write access silently."""
    others = ["someone@example.com", "seltest-viewer@ferovia.local", "viewer2@ferovia.local", "viewer@ferovia.local.example.com"]
    executor = MigrationExecutor(connection)
    latest = executor.loader.graph.leaf_nodes()
    executor.migrate(BEFORE)
    try:
        old = executor.loader.project_state(BEFORE).apps.get_model("core", "User")
        for email in ["viewer@ferovia.local", *others]:
            old.objects.create(email=email, role="viewer", password="x")
        executor = MigrationExecutor(connection)
        executor.loader.build_graph()
        executor.migrate(latest)
        from core.models import User

        users = {u.email: u for u in User.objects.all()}
        assert users["viewer@ferovia.local"].designation.name == "QC Analyst"
        for email in others:
            u = users[email]
            assert (u.role, u.designation) == ("employee", None), email
            assert u.permission_codes == ["batch.view"], email
    finally:
        executor = MigrationExecutor(connection)
        executor.loader.build_graph()
        executor.migrate(executor.loader.graph.leaf_nodes())
