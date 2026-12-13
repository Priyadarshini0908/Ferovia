"""JWT authentication with two extra rules: revoked sessions and the forced first password change."""

from rest_framework.exceptions import PermissionDenied
from rest_framework_simplejwt.authentication import JWTAuthentication
from rest_framework_simplejwt.exceptions import AuthenticationFailed

TOKEN_VERSION_CLAIM = "tv"
# all an account with a temporary password may call: read itself, set a new password, sign out / renew
_PASSWORD_CHANGE_ALLOWED = {
    ("GET", "/api/auth/profile/"),
    ("POST", "/api/auth/change-password/"),
    ("POST", "/api/auth/logout/"),
    ("POST", "/api/auth/refresh/"),
    ("POST", "/api/auth/login/"),
}


def token_is_current(token, user) -> bool:
    """False once an Admin has deactivated the account or reset its password after this token was issued."""
    return token.get(TOKEN_VERSION_CLAIM, 0) == user.token_version


class FeroviaJWTAuthentication(JWTAuthentication):
    def get_user(self, validated_token):
        user = super().get_user(validated_token)   # 401 for deactivated accounts
        if not token_is_current(validated_token, user):
            raise AuthenticationFailed("This session has ended. Please sign in again.", code="session_revoked")
        return user

    def authenticate(self, request):
        result = super().authenticate(request)
        if result and result[0].must_change_password and (request.method, request.path_info) not in _PASSWORD_CHANGE_ALLOWED \
                and request.method != "OPTIONS":
            raise PermissionDenied({"detail": "Set a new password before doing anything else.", "code": "password_change_required"})
        return result
