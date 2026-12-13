"""Permission-code checks for the API. Admins hold every code; Employees hold their designation's codes."""

from rest_framework.exceptions import PermissionDenied
from rest_framework.permissions import SAFE_METHODS, BasePermission

from .permission_codes import PERMISSIONS


def has_code(user, code: str) -> bool:
    return bool(user and user.is_authenticated and code in user.permission_codes)


def check_code(user, code: str) -> None:
    if not has_code(user, code):
        raise PermissionDenied(f"You do not have permission: {PERMISSIONS[code]} ({code}).")


def requires(read: str | None = None, write: str | None = None, *, any_of: tuple = ()):
    """Permission class: `read` code for safe methods, `write` code (or any of `any_of`) for the rest."""

    class _HasPermissionCode(BasePermission):
        message = "You do not have permission to do this."

        def has_permission(self, request, view) -> bool:
            user = request.user
            if not (user and user.is_authenticated):
                return False
            if request.method in SAFE_METHODS:
                return read is None or has_code(user, read)
            codes = any_of or ((write,) if write else ())
            if not codes:
                return False
            ok = any(has_code(user, c) for c in codes)
            if not ok:
                self.message = f"You do not have permission: {' or '.join(codes)}."
            return ok

    return _HasPermissionCode


class IsAdminRole(BasePermission):
    """Admin account type only (used where a permission code must not be enough, e.g. editing permissions)."""

    message = "Admin account required."

    def has_permission(self, request, view) -> bool:
        return bool(request.user and request.user.is_authenticated and request.user.is_admin_role)
