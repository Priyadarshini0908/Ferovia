"""Management command to seed demo users and fermentation batches."""

import os
from datetime import timedelta

from django.core.management.base import BaseCommand, CommandError
from django.utils import timezone

from batches import seed_series
from batches.models import LOCKED_STATUSES, Batch, BatchStatus, Reading, Sample
from core.models import Designation, User, UserRole
from core.permission_codes import SEED_DESIGNATIONS
from intelligence.models import Alert


# The demo set: six batches, one at each lifecycle stage, so the whole lifecycle can be seen at a glance.
#   Planned FERM-2026-005, Prepared FERM-2026-008, Running FERM-2026-001, Completed FERM-2026-003,
#   Downstream FERM-2026-009, Released FERM-2026-010.
# These four earlier demo batches are retired (deleted on the next seed run). Only these exact codes are ever deleted.
RETIRED_DEMO_CODES = ("FERM-2026-002", "FERM-2026-004", "FERM-2026-006", "FERM-2026-007")
# Shown as Prepared now: any readings or samples an earlier deploy gave it are cleared so the batch is consistent.
NO_DATA_DEMO_CODES = ("FERM-2026-008",)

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
        "s0_g_l": 47.5,   # S0 and X0 are the starting values of the seeded run (see seed_series.generate): P/Yp/s + residual, and 0.3 g/L
        "x0_g_l": 0.3,
        "hours_ago": 18,
        "notes": "Pilot run with online readings every 30 minutes and lab samples every 2 hours.",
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
        "s0_g_l": 65.9,
        "x0_g_l": 0.3,
        "hours_ago": 96,
        "notes": "Completed at peak citric acid titer.",
    },
    {
        "batch_code": "FERM-2026-005",
        "name": "Recombinant Protein Pre-Culture",
        "organism": "Pichia pastoris",
        "status": BatchStatus.PLANNED,
        "substrate_name": "Glycerol",   # BMGY pre-culture medium (see the upstream record): 10 g/L glycerol
        "volume_liters": 750.0,
        "target_temperature": 29.0,
        # Planned: nothing is measured yet. The stored "current" values are the starting state (sterile medium at the setpoints, inoculum X0), and
        # the apps show setpoints only until the batch is started.
        "current_temperature": 29.0,
        "target_ph": 6.0,
        "current_ph": 6.0,
        "dissolved_oxygen": 100.0,
        "substrate_concentration": 10.0,
        "biomass_concentration": 0.5,
        "product_yield": 0.0,
        "s0_g_l": 10.0,
        "x0_g_l": 0.5,
        "hours_ago": 2,
        "notes": "Media sterilized; awaiting inoculation.",
    },
    {
        "batch_code": "FERM-2026-008",
        "name": "Yeast Seed Train, Stage 2",
        "organism": "Saccharomyces cerevisiae",
        "status": BatchStatus.PREPARED,
        "volume_liters": 250.0,
        "target_temperature": 30.0,
        "current_temperature": 30.0,
        "target_ph": 5.2,
        "current_ph": 5.2,
        "dissolved_oxygen": 100.0,
        "substrate_concentration": 20.0,   # YPD seed medium (20 g/L glucose, see the upstream record); X0 is the stage-1 inoculum
        "biomass_concentration": 0.5,
        "product_yield": 0.0,
        "s0_g_l": 20.0,
        "x0_g_l": 0.5,
        "hours_ago": 10,
        "notes": "Upstream checklist complete (media, sterilisation, seed train, probe calibration, strain). Ready to start.",
    },
    {
        "batch_code": "FERM-2026-009",
        "name": "Citric Acid Production Run 09",
        "organism": "Aspergillus niger",
        "status": BatchStatus.DOWNSTREAM,
        "volume_liters": 2500.0,
        "target_temperature": 28.0,
        "current_temperature": 28.0,
        "target_ph": 4.2,
        "current_ph": 4.2,
        "dissolved_oxygen": 55.0,
        "substrate_concentration": 5.0,
        "biomass_concentration": 14.0,
        "product_yield": 42.0,
        "s0_g_l": 65.9,
        "x0_g_l": 0.3,
        "hours_ago": 70,
        "notes": "Fermentation complete; harvest and separation done, purification next.",
    },
    {
        "batch_code": "FERM-2026-010",
        "name": "Ethanol Production Run 10",
        "organism": "Saccharomyces cerevisiae",
        "status": BatchStatus.RELEASED,
        "volume_liters": 500.0,
        "target_temperature": 30.0,
        "current_temperature": 30.0,
        "target_ph": 5.0,
        "current_ph": 5.0,
        "dissolved_oxygen": 35.0,
        "substrate_concentration": 2.0,
        "biomass_concentration": 7.0,
        "product_yield": 19.0,
        "s0_g_l": 47.5,
        "x0_g_l": 0.3,
        "hours_ago": 140,
        "notes": "Fully processed, QC verified and released: use it to follow the traceability chain end to end.",
    },
]


# Fictional demo details (obviously fake Indian numbers, +91 98765 432xx); not real people.
# key, email env (default), password env, name, account type, designation, profile
DEMO_USERS = [
    ("admin", ("SEED_ADMIN_EMAIL", "admin@ferovia.local"), "SEED_ADMIN_PASSWORD", "Anika Rao", UserRole.ADMIN, None,
     {"employee_id": "FRV-0001", "department": "Bioprocess Operations", "phone": "+91 98765 43201"}),
    ("operator", ("SEED_OPERATOR_EMAIL", "operator@ferovia.local"), "SEED_OPERATOR_PASSWORD", "Daniel Okafor", UserRole.EMPLOYEE,
     "Process Operator", {"employee_id": "FRV-0102", "department": "Fermentation Suite", "phone": "+91 98765 43202"}),
    # reuses SEED_VIEWER_PASSWORD so the secrets that already exist keep working
    ("qc", ("SEED_QC_EMAIL", "qc@ferovia.local"), "SEED_VIEWER_PASSWORD", "Sofia Martins", UserRole.EMPLOYEE,
     "QC Analyst", {"employee_id": "FRV-0203", "department": "Quality Control", "phone": "+91 98765 43203"}),
    ("engineer", ("SEED_ENGINEER_EMAIL", "engineer@ferovia.local"), "SEED_OPERATOR_PASSWORD", "Tomas Weber", UserRole.EMPLOYEE,
     "Process Engineer", {"employee_id": "FRV-0304", "department": "Process Development", "phone": "+91 98765 43204"}),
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
        retired, _ = Batch.objects.filter(batch_code__in=RETIRED_DEMO_CODES, is_golden=False).delete()
        for stale in Batch.objects.filter(batch_code__in=NO_DATA_DEMO_CODES):
            stale.online_readings.all().delete()
            stale.samples.all().delete()
            Alert.objects.filter(batch=stale).delete()
        if retired:
            self.stdout.write(self.style.WARNING(f"Removed {retired} rows belonging to the retired demo batches {', '.join(RETIRED_DEMO_CODES)}."))
        created_batches = 0
        updated_batches = 0

        for item in SAMPLE_BATCHES:
            data = dict(item)
            hours_ago = data.pop("hours_ago")
            started_at = now - timedelta(hours=hours_ago)
            ended_at = (
                started_at + timedelta(hours=24)
                if data["status"] in (BatchStatus.COMPLETED, BatchStatus.ABORTED, BatchStatus.DOWNSTREAM, BatchStatus.RELEASED)
                else None
            )
            if data["status"] in (BatchStatus.PLANNED, BatchStatus.PREPARED):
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

        # The live test suite signs in as the demo accounts. Its batches are removed when it ends; the log lines about them are removed here,
        # so a demo account's Recent activity only shows real work. (Only lines that NAME a test / reference batch: see core/test_data.py.)
        from core.models import ActivityLog
        from core.test_data import activity_about_tests

        cleaned, _ = ActivityLog.objects.filter(activity_about_tests()).delete()
        if cleaned:
            self.stdout.write(self.style.WARNING(f"Removed {cleaned} activity-log lines about test batches."))

        self._seed_time_series(operator_user, now)
        self._seed_upstream(operator_user, now)
        self._seed_downstream(operator_user, seeded_users["qc"], now)

        # Alerts come from the real AFIE Layer 1 engine (hysteresis and one open alert per variable per batch), run over the seeded
        # readings: no hand-written alert rows. Reference runs and batches without readings get none. Only the seeded batches are reset.
        from django.db.models import Q

        from intelligence.afie_l1 import evaluate_new_readings

        seeded = Batch.objects.filter(Q(is_golden=True, batch_code__startswith="GOLD-") | Q(batch_code__in=[i["batch_code"] for i in SAMPLE_BATCHES]))
        Alert.objects.filter(batch__in=seeded).delete()
        seeded.update(afie_last_reading_id=0)
        opened = 0
        for code in seed_series.SCENARIOS:
            batch = Batch.objects.filter(batch_code=code).first()
            if batch is not None:
                opened += evaluate_new_readings(batch)["opened"]
        self.stdout.write(self.style.SUCCESS(f"Seeded AFIE alerts: {opened} opened by the Layer 1 rules."))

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
                        s0_g_l=round(prof["P"] / prof["Yps"] + prof["S_res"], 1), x0_g_l=0.3,   # what seed_series.generate starts from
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

    # Realistic upstream records per organism: (medium, [(component, g/L, lot prefix)], cell bank prefix, seed OD600, sterilisation C / min)
    UPSTREAM = {
        "saccharomyces cerevisiae": ("YPD", [("Glucose", 20, "GLC"), ("Yeast extract", 10, "YE"), ("Peptone", 20, "PEP")], "MCB-SC", 4.5, (121, 20)),
        "escherichia coli": ("LB + glucose", [("Tryptone", 10, "TRY"), ("Yeast extract", 5, "YE"), ("NaCl", 10, "NACL"), ("Glucose", 10, "GLC")], "MCB-EC", 3.2, (121, 30)),
        "aspergillus niger": ("Czapek-Dox", [("Sucrose", 30, "SUC"), ("NaNO3", 3, "NANO3"), ("K2HPO4", 1, "KHP"), ("MgSO4", 0.5, "MGS")], "MCB-AN", 2.1, (121, 25)),
        "lactobacillus plantarum": ("MRS", [("Peptone", 10, "PEP"), ("Meat extract", 10, "ME"), ("Yeast extract", 5, "YE"), ("Glucose", 20, "GLC")], "MCB-LP", 3.8, (121, 20)),
        "pichia pastoris": ("BMGY", [("Yeast extract", 10, "YE"), ("Peptone", 20, "PEP"), ("Glycerol", 10, "GLY")], "MCB-PP", 5.0, (121, 20)),
    }

    def _seed_upstream(self, operator_user, now):
        """Upstream records for the demo batches: complete for every batch that has started (history), and a PARTIAL checklist for the
        planned batch, so the checklist and the Start gate can be shown. Deterministic and safe to run on every deploy."""
        from batches.upstream import (MediaComponent, MediaRecord, ProbeCalibration, SeedTrain, SterilisationRecord, StrainReference,
                                      calculated_f0)

        golden = {b.organism.lower(): b for b in Batch.objects.filter(is_golden=True).order_by("id")}
        done = 0
        # ONLY the demo batches: this runs on every deploy, and batches people created (and the records an operator typed in) must never be
        # touched or overwritten with demo values.
        demo_codes = {d["batch_code"] for d in SAMPLE_BATCHES}
        for n, batch in enumerate(Batch.objects.order_by("id")):
            spec = self.UPSTREAM.get((batch.organism or "").lower())
            if spec is None or not (batch.is_golden or batch.batch_code in demo_codes):
                continue
            medium, comps, bank, od, (temp, hold) = spec
            started = batch.started_at or now
            planned_only = batch.status == BatchStatus.PLANNED
            media, _ = MediaRecord.objects.update_or_create(batch=batch, defaults={
                "medium_name": medium, "recorded_by": operator_user, "recorded_at": started - timedelta(hours=30)})
            media.components.all().delete()
            for i, (name, qty, prefix) in enumerate(comps):
                MediaComponent.objects.create(media=media, name=name, quantity=qty, unit="g/L", lot_number=f"LOT-{prefix}-2026-{(n * 7 + i * 3) % 90 + 10:02d}")
            StrainReference.objects.update_or_create(batch=batch, defaults={
                "cell_bank_id": f"{bank}-{2400 + n:04d}", "passage_number": 3 + n % 3, "recorded_by": operator_user, "recorded_at": started - timedelta(hours=26)})
            done += 1
            if planned_only:
                continue          # the planned batch keeps sterilisation, seed train and calibration open on purpose
            SterilisationRecord.objects.update_or_create(batch=batch, defaults={
                "temperature_c": temp, "hold_minutes": hold, "f0_value": calculated_f0(temp, hold), "f0_source": "calculated",
                "sterilised_at": started - timedelta(hours=20), "recorded_by": operator_user, "recorded_at": started - timedelta(hours=19)})
            parent = golden.get((batch.organism or "").lower())
            SeedTrain.objects.update_or_create(batch=batch, defaults={
                "parent_batch": parent if parent and parent.pk != batch.pk and not batch.is_golden else None,
                "seed_id": "" if parent and parent.pk != batch.pk and not batch.is_golden else f"SEED-{bank[4:]}-{n + 1:03d}",
                "inoculum_volume_ml": round(batch.volume_liters * 1000 * 0.05, 1), "od600": od, "age_hours": 14 + n % 5,
                "recorded_by": operator_user, "recorded_at": started - timedelta(hours=12)})
            for probe, lo, hi in (("ph", 4.01, 7.0), ("do", 0.0, 100.0)):
                ProbeCalibration.objects.update_or_create(batch=batch, probe=probe, defaults={
                    "buffer_low": lo, "buffer_high": hi, "calibrated_on": (started - timedelta(hours=8)).date(),
                    "recorded_by": operator_user, "recorded_at": started - timedelta(hours=8)})
        self.stdout.write(self.style.SUCCESS(f"Seeded upstream records for {done} batches."))

    # step -> (share of the previous quantity that goes in, share that comes out): typical recoveries, kept deterministic
    DOWNSTREAM = [("harvest", 0.985, 0.97), ("separation", 0.99, 0.90), ("purification", 0.99, 0.72), ("formulation", 0.995, 0.96)]

    def _seed_downstream(self, operator_user, qc_user, now):
        """FERM-2026-009 sits in Downstream with two of four steps recorded and nothing QC-decided yet (so the next step and the Release
        gate can be shown). FERM-2026-010 is complete: every step, every sample QC verified, final product QC, released by QC."""
        from batches import downstream

        for code, steps, finished in (("FERM-2026-009", 2, False), ("FERM-2026-010", 4, True)):
            batch = Batch.objects.filter(batch_code=code).first()
            if batch is None or batch.started_at is None:
                continue
            ended = batch.ended_at or now
            qty = downstream.fermentation_quantity(batch)["quantity_g"]
            if not qty:
                continue
            downstream.DownstreamStep.objects.filter(batch=batch).delete()
            downstream.ProductQC.objects.filter(batch=batch).delete()
            held = qty
            for i, (kind, take, keep) in enumerate(self.DOWNSTREAM[:steps]):
                taken = round(held * take, 1)
                out = round(taken * keep, 1)
                downstream.DownstreamStep.objects.create(
                    batch=batch, kind=kind, input_g=taken, output_g=out, recorded_by=operator_user,
                    recorded_by_name=operator_user.full_name or operator_user.email, recorded_at=ended + timedelta(hours=3 + 4 * i))
                held = out
            when = ended + timedelta(hours=3 + 4 * steps)
            if finished:
                for s in batch.samples.all():
                    Sample.objects.filter(pk=s.pk).update(qc_verified_by=qc_user, qc_verified_by_name=qc_user.full_name or qc_user.email,
                                                          qc_verified_at=ended + timedelta(hours=1))
                downstream.ProductQC.objects.create(
                    batch=batch, purity_pct=99.2, potency_value=96.5, potency_unit="% w/w", notes="Within specification.",
                    recorded_by=qc_user, recorded_by_name=qc_user.full_name or qc_user.email, recorded_at=when)
                Batch.objects.filter(pk=batch.pk).update(released_by=qc_user, released_by_name=qc_user.full_name or qc_user.email, released_at=when + timedelta(hours=1))
            else:
                Batch.objects.filter(pk=batch.pk).update(released_by=None, released_by_name="", released_at=None)
        self.stdout.write(self.style.SUCCESS("Seeded downstream records for the Downstream and Released demo batches."))

    @staticmethod
    def _replace_series(batch, rows):
        Reading.objects.filter(batch=batch).delete()
        Sample.objects.filter(batch=batch).delete()
        readings, samples = seed_series.build_series(batch, rows)
        Reading.objects.bulk_create(readings)
        Sample.objects.bulk_create(samples)
        Batch.objects.filter(pk=batch.pk).update(kpi_snapshot=None, kpi_frozen_at=None)   # re-freeze from the regenerated samples
        batch.refresh_from_db()
        if batch.status in LOCKED_STATUSES:        # completed, downstream and released batches keep frozen KPIs
            batch.freeze_kpis()

    @staticmethod
    def _sync_current(batch, rows):
        last = rows[-1]
        Batch.objects.filter(pk=batch.pk).update(
            current_temperature=last["temperature"], current_ph=last["ph"], dissolved_oxygen=last["dissolved_oxygen"],
            substrate_concentration=last["glucose_g_l"], product_yield=last["product_g_l"],
            biomass_concentration=round((last["od600"] or 0) * 0.4, 2) if last["od600"] is not None else batch.biomass_concentration,
        )
