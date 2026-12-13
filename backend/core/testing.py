"""Test helpers: account kinds used across the test suites."""

from core.models import Designation, UserRole
from core.permission_codes import SEED_DESIGNATIONS


def designation(name: str) -> Designation:
    return Designation.objects.get_or_create(name=name, defaults={"permissions": SEED_DESIGNATIONS.get(name, [])})[0]


def account(kind: str) -> dict:
    """kwargs for create_user. kind: admin | engineer | operator | qc | plain (employee without designation)."""
    if kind == "admin":
        return {"role": UserRole.ADMIN}
    name = {"engineer": "Process Engineer", "operator": "Process Operator", "qc": "QC Analyst"}.get(kind)
    return {"role": UserRole.EMPLOYEE, "designation": designation(name) if name else None}
