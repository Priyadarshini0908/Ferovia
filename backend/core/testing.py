"""Test helpers: account kinds used across the test suites."""

from core.models import Designation, UserRole
from core.permission_codes import ALL_CODES, SEED_DESIGNATIONS

# For tests of a feature rather than of who may use it: plans, runs and records (no batch delete or user/organism/device admin).
ALLROUND = [c for c in ALL_CODES if c not in ("batch.delete", "device.manage", "organism.manage", "user.manage")]


def designation(name: str) -> Designation:
    return Designation.objects.get_or_create(name=name, defaults={"permissions": SEED_DESIGNATIONS.get(name, [])})[0]


def account(kind: str) -> dict:
    """kwargs for create_user. kind: admin | engineer | operator | qc | plain (employee without designation) | allround."""
    if kind == "admin":
        return {"role": UserRole.ADMIN}
    if kind == "allround":
        return {"role": UserRole.EMPLOYEE, "designation": Designation.objects.get_or_create(name="Test All-round", defaults={"permissions": ALLROUND})[0]}
    name = {"engineer": "Process Engineer", "operator": "Process Operator", "qc": "QC Analyst"}.get(kind)
    return {"role": UserRole.EMPLOYEE, "designation": designation(name) if name else None}


def record_upstream(batch, user=None) -> None:
    """Fill the whole upstream checklist for `batch` (tests that need a batch that may be started)."""
    from django.utils import timezone

    from batches.upstream import (MediaComponent, MediaRecord, ProbeCalibration, SeedTrain, SterilisationRecord, StrainReference,
                                  calculated_f0)

    media = MediaRecord.objects.create(batch=batch, medium_name="YPD", recorded_by=user)
    MediaComponent.objects.create(media=media, name="Glucose", quantity=20, unit="g/L", lot_number="LOT-G-001")
    MediaComponent.objects.create(media=media, name="Yeast extract", quantity=10, unit="g/L", lot_number="LOT-Y-014")
    SterilisationRecord.objects.create(batch=batch, temperature_c=121, hold_minutes=20, f0_value=calculated_f0(121, 20),
                                       f0_source="calculated", sterilised_at=timezone.now(), recorded_by=user)
    SeedTrain.objects.create(batch=batch, seed_id="SEED-0001", inoculum_volume_ml=50, od600=4.2, age_hours=16, recorded_by=user)
    StrainReference.objects.create(batch=batch, cell_bank_id="MCB-2024-07", passage_number=4, recorded_by=user)
    ProbeCalibration.objects.create(batch=batch, probe="ph", buffer_low=4.01, buffer_high=7.0, recorded_by=user)
    ProbeCalibration.objects.create(batch=batch, probe="do", buffer_low=0, buffer_high=100, recorded_by=user)
