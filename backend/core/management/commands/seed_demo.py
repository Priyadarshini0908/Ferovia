"""Management command to seed demo users and fermentation batches."""

import os
from datetime import timedelta

from django.core.management.base import BaseCommand, CommandError
from django.utils import timezone

from batches import seed_series
from batches.models import Batch, BatchStatus, Reading, Sample
from core.models import Designation, User, UserRole
from core.permission_codes import SEED_DESIGNATIONS
from intelligence.afie import evaluate_telemetry
from intelligence.models import Alert


SAMPLE_BATCHES = [
    {
        "batch_code": "FERM-2026-001",
        "name": "Ethanol Pilot Run A",
        "organism": "Saccharomyces cerevisiae",
        "status": BatchStatus.ACTIVE,
        "volume_liters": 500.0,
        "target_temperature": 30.0,
        "current_temperature": 30.2,
        "target_ph": 5.0,
        "current_ph": 5.1,
        "dissolved_oxygen": 38.0,
        "substrate_concentration": 45.0,
        "biomass_concentration": 6.4,
        "product_yield": 18.2,
        "hours_ago": 18,
        "notes": "Steady exponential growth phase; glucose feed nominal.",
    },
    {
        "batch_code": "FERM-2026-002",
        "name": "Recombinant Insulin Fed-Batch",
        "organism": "Escherichia coli",
        "status": BatchStatus.ACTIVE,
        "volume_liters": 1200.0,
        "target_temperature": 37.0,
        "current_temperature": 38.6,
        "target_ph": 7.0,
        "current_ph": 6.7,
        "dissolved_oxygen": 24.0,
        "substrate_concentration": 32.0,
        "biomass_concentration": 12.1,
        "product_yield": 9.8,
        "hours_ago": 12,
        "notes": "Slight temperature drift above setpoint; DO cascade active.",
    },
    {
        "batch_code": "FERM-2026-003",
        "name": "Citric Acid Bioreactor 03",
        "organism": "Aspergillus niger",
        "status": BatchStatus.COMPLETED,
        "volume_liters": 2500.0,
        "target_temperature": 28.0,
        "current_temperature": 28.0,
        "target_ph": 4.2,
        "current_ph": 4.2,
        "dissolved_oxygen": 55.0,
        "substrate_concentration": 5.0,
        "biomass_concentration": 14.5,
        "product_yield": 42.6,
        "hours_ago": 96,
        "notes": "Completed at peak citric acid titer.",
    },
    {
        "batch_code": "FERM-2026-004",
        "name": "Lactic Acid Starter Batch",
        "organism": "Lactobacillus plantarum",
        "status": BatchStatus.COMPLETED,
        "volume_liters": 300.0,
        "target_temperature": 35.0,
        "current_temperature": 34.9,
        "target_ph": 5.8,
        "current_ph": 5.7,
        "dissolved_oxygen": 15.0,
        "substrate_concentration": 8.0,
        "biomass_concentration": 9.2,
        "product_yield": 29.4,
        "hours_ago": 72,
        "notes": "Microaerophilic run completed within specification.",
    },
    {
        "batch_code": "FERM-2026-005",
        "name": "Monoclonal Antibody Pre-Culture",
        "organism": "Pichia pastoris",
        "status": BatchStatus.PLANNED,
        "volume_liters": 750.0,
        "target_temperature": 29.0,
        "current_temperature": 25.0,
        "target_ph": 6.0,
        "current_ph": 6.0,
        "dissolved_oxygen": 60.0,
        "substrate_concentration": 60.0,
        "biomass_concentration": 0.8,
        "product_yield": 0.0,
        "hours_ago": 2,
        "notes": "Media sterilized; awaiting inoculation.",
    },
    {
        "batch_code": "FERM-2026-006",
        "name": "Bio-Succinate Strain Trial",
        "organism": "Corynebacterium glutamicum",
        "status": BatchStatus.PAUSED,
        "volume_liters": 400.0,
        "target_temperature": 32.0,
        "current_temperature": 31.5,
        "target_ph": 6.8,
        "current_ph": 6.6,
        "dissolved_oxygen": 30.0,
        "substrate_concentration": 28.0,
        "biomass_concentration": 5.1,
        "product_yield": 11.3,
        "hours_ago": 30,
        "notes": "Paused for agitation seal inspection.",
    },
    {
        "batch_code": "FERM-2026-007",
        "name": "Riboflavin High-Density Run",
        "organism": "Bacillus subtilis",
        "status": BatchStatus.ABORTED,
        "volume_liters": 1000.0,
        "target_temperature": 37.0,
        "current_temperature": 41.8,
        "target_ph": 7.2,
        "current_ph": 8.1,
        "dissolved_oxygen": 10.0,
        "substrate_concentration": 22.0,
        "biomass_concentration": 3.4,
        "product_yield": 2.1,
        "hours_ago": 48,
        "notes": "Aborted due to cooling loop failure and pH excursion.",
    },
    {
        "batch_code": "FERM-2026-008",
        "name": "Yeast Seed Train Stage 2",
        "organism": "Saccharomyces cerevisiae",
        "status": BatchStatus.ACTIVE,
        "volume_liters": 250.0,
        "target_temperature": 30.0,
        "current_temperature": 29.9,
        "target_ph": 5.2,
        "current_ph": 5.2,
        "dissolved_oxygen": 48.0,
        "substrate_concentration": 52.0,
        "biomass_concentration": 4.9,
        "product_yield": 14.0,
        "hours_ago": 10,
        "notes": "Healthy budding morphology confirmed under microscope.",
    },
]


# Fictional demo details (555 phone numbers are reserved for fiction); not real people.
# key, email env (default), password env, name, account type, designation, profile
DEMO_USERS = [
    ("admin", ("SEED_ADMIN_EMAIL", "admin@ferovia.local"), "SEED_ADMIN_PASSWORD", "Ferovia Admin", UserRole.ADMIN, None,
     {"employee_id": "FRV-0001", "department": "Bioprocess Operations", "phone": "+1 555 010 0101"}),
    ("operator", ("SEED_OPERATOR_EMAIL", "operator@ferovia.local"), "SEED_OPERATOR_PASSWORD", "Ferovia Lead Operator", UserRole.EMPLOYEE,
     "Process Operator", {"employee_id": "FRV-0102", "department": "Fermentation Suite", "phone": "+1 555 010 0102"}),
    # reuses SEED_VIEWER_PASSWORD so the secrets that already exist keep working
    ("qc", ("SEED_QC_EMAIL", "qc@ferovia.local"), "SEED_VIEWER_PASSWORD", "Ferovia QC Analyst", UserRole.EMPLOYEE,
     "QC Analyst", {"employee_id": "FRV-0203", "department": "Quality Assurance", "phone": "+1 555 010 0103"}),
    ("engineer", ("SEED_ENGINEER_EMAIL", "engineer@ferovia.local"), "SEED_OPERATOR_PASSWORD", "Ferovia Process Engineer", UserRole.EMPLOYEE,
     "Process Engineer", {"employee_id": "FRV-0304", "department": "Process Development", "phone": "+1 555 010 0104"}),
]


class Command(BaseCommand):
    help = "Seed the demo accounts (passwords from env), designations and sample fermentation batches."

    def handle(self, *args, **options):
        user_specs = [
            (os.environ.get(env_name, default), os.environ.get(pw_env, ""), name, role, designation, profile, key)
            for key, (env_name, default), pw_env, name, role, designation, profile in DEMO_USERS
        ]

        for email, password, *_ in user_specs:
            if not password:
                raise CommandError(
                    f"Missing password env variable for seeded user '{email}'. "
                    "Set SEED_ADMIN_PASSWORD, SEED_OPERATOR_PASSWORD, and SEED_VIEWER_PASSWORD."
                )

        # every run (so every deploy) puts the three standard roles back to the segregation-of-duties matrix;
        # designations an Admin created are never touched
        designations = {name: Designation.objects.update_or_create(name=name, defaults={"permissions": list(codes)})[0]
                        for name, codes in SEED_DESIGNATIONS.items()}

        seeded_users = {}
        for email, password, full_name, role, designation, profile, key in user_specs:
            normalized_email = email.strip().lower()
            is_staff = role == UserRole.ADMIN
            user, created = User.objects.get_or_create(email=normalized_email, defaults={"organization": "Ferovia Bioprocess Lab"})
            user.full_name = full_name
            for k, v in profile.items():
                setattr(user, k, v)
            user.role = role
            user.designation = designations.get(designation)
            user.is_staff = is_staff
            user.is_superuser = is_staff
            user.set_password(password)
            user.must_change_password = False
            user.save()
            seeded_users[key] = user
            action = "Created" if created else "Updated"
            self.stdout.write(self.style.SUCCESS(f"{action} {designation or role} user: {normalized_email}"))

        operator_user = seeded_users["operator"]
        now = timezone.now()
        created_batches = 0
        updated_batches = 0

        for item in SAMPLE_BATCHES:
            data = dict(item)
            hours_ago = data.pop("hours_ago")
            started_at = now - timedelta(hours=hours_ago)
            ended_at = (
                started_at + timedelta(hours=24)
                if data["status"] in (BatchStatus.COMPLETED, BatchStatus.ABORTED)
                else None
            )
            if data["status"] == BatchStatus.PLANNED:
                started_at = None

            _, created = Batch.objects.update_or_create(
                batch_code=data["batch_code"],
                defaults={
                    **data,
                    "started_at": started_at,
                    "ended_at": ended_at,
                    "created_by": operator_user,
                },
            )
            if created:
                created_batches += 1
            else:
                updated_batches += 1

        self.stdout.write(
            self.style.SUCCESS(
                f"Seeded batches: {created_batches} created, {updated_batches} updated."
            )
        )

        self._seed_time_series(operator_user, now)

        created_alerts = 0
        for batch in Batch.objects.all():
            elapsed = 0.0
            if batch.started_at:
                end_ref = batch.ended_at or now
                elapsed = max((end_ref - batch.started_at).total_seconds() / 3600.0, 0.0)
            result = evaluate_telemetry(
                current_temperature=batch.current_temperature,
                target_temperature=batch.target_temperature,
                current_ph=batch.current_ph,
                target_ph=batch.target_ph,
                dissolved_oxygen=batch.dissolved_oxygen,
                elapsed_hours=elapsed,
            )
            for finding in result["findings"]:
                _, alert_created = Alert.objects.get_or_create(
                    batch=batch,
                    title=finding["title"],
                    defaults=finding,
                )
                if alert_created:
                    created_alerts += 1

        self.stdout.write(self.style.SUCCESS(f"Seeded AFIE alerts: {created_alerts} created."))

    def _seed_time_series(self, operator_user, now):
        """Readings for every seeded batch (except the planned one) + 2 golden reference batches per organism.

        Seeded batches are regenerated deterministically on each run; user-created batches are never touched.
        The seeded batches' current_* fields are then synced to their last reading so cards and charts agree.
        """
        total = 0
        golden_codes = []
        # golden reference batches: two per organism
        for organism, prof in seed_series.PROFILES.items():
            for label, quality in seed_series.GOLD_QUALITY.items():
                code = f"GOLD-{prof['code']}-{label}"
                golden_codes.append(code)
                started = now - timedelta(days=7, hours=0 if label == "A" else 6)
                batch, _ = Batch.objects.update_or_create(
                    batch_code=code,
                    defaults=dict(
                        name=f"Golden reference {label} - {organism}",
                        organism=organism, status=BatchStatus.COMPLETED, is_golden=True,
                        volume_liters=prof["V"], target_temperature=prof["T"], target_ph=prof["pH"],
                        started_at=started, ended_at=started + timedelta(hours=prof["dur"]),
                        notes=f"Reference run for {prof['product']}; met specification.", created_by=operator_user,
                    ),
                )
                rows = seed_series.generate(
                    prof, prof["dur"], seed_series.rng_for(code), q=quality,
                    golden_wobble=0.12 if label == "B" else 0.0,
                )
                self._replace_series(batch, rows)
                self._sync_current(batch, rows)
                total += len(rows)

        # the seeded production batches
        for batch in Batch.objects.filter(batch_code__in=list(seed_series.SCENARIOS)):
            sc = dict(seed_series.SCENARIOS[batch.batch_code])
            prof = seed_series.PROFILES.get(batch.organism)
            if prof is None or batch.started_at is None:
                continue
            hours = sc.pop("hours")
            prof = dict(prof, T=batch.target_temperature, pH=batch.target_ph)
            rows = seed_series.generate(prof, hours, seed_series.rng_for(batch.batch_code), volume=batch.volume_liters, **sc)
            self._replace_series(batch, rows)
            self._sync_current(batch, rows)
            total += len(rows)
        self.stdout.write(self.style.SUCCESS(f"Seeded time series: {total} readings, {len(golden_codes)} golden batches."))

    @staticmethod
    def _replace_series(batch, rows):
        Reading.objects.filter(batch=batch).delete()
        Sample.objects.filter(batch=batch).delete()
        readings, samples = seed_series.build_series(batch, rows)
        Reading.objects.bulk_create(readings)
        Sample.objects.bulk_create(samples)
        Batch.objects.filter(pk=batch.pk).update(kpi_snapshot=None, kpi_frozen_at=None)   # re-freeze from the regenerated samples
        batch.refresh_from_db()
        if batch.status == "completed":
            batch.freeze_kpis()

    @staticmethod
    def _sync_current(batch, rows):
        last = rows[-1]
        Batch.objects.filter(pk=batch.pk).update(
            current_temperature=last["temperature"], current_ph=last["ph"], dissolved_oxygen=last["dissolved_oxygen"],
            substrate_concentration=last["glucose_g_l"], product_yield=last["product_g_l"],
            biomass_concentration=round((last["od600"] or 0) * 0.4, 2) if last["od600"] is not None else batch.biomass_concentration,
        )
