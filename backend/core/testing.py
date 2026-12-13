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
