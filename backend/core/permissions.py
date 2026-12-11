"""Role-based permission classes for Ferovia API."""

from rest_framework.permissions import SAFE_METHODS, BasePermission

from .models import UserRole


class IsAdminRole(BasePermission):
    """Allow access only to authenticated Admin users."""

    message = "Admin role required."

    def has_permission(self, request, view) -> bool:
        return bool(
            request.user
            and request.user.is_authenticated
            and request.user.role == UserRole.ADMIN
        )


class IsOperatorOrAdmin(BasePermission):
    """Allow access only to authenticated Operator or Admin users."""

    message = "Operator or Admin role required."

    def has_permission(self, request, view) -> bool:
        return bool(
            request.user
            and request.user.is_authenticated
            and request.user.role in (UserRole.ADMIN, UserRole.OPERATOR)
        )


class IsOperatorOrAdminForWrite(BasePermission):
    """Allow read-only access to all authenticated users, writes to Operator/Admin only."""

    message = "Read-only viewers cannot modify resources."

    def has_permission(self, request, view) -> bool:
        if not (request.user and request.user.is_authenticated):
            return False
        if request.method in SAFE_METHODS:
            return True
        return request.user.role in (UserRole.ADMIN, UserRole.OPERATOR)
