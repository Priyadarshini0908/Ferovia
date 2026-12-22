"""Serializers for authentication, profile, and admin user management."""

from django.contrib.auth.password_validation import validate_password
from rest_framework import serializers
from rest_framework_simplejwt.exceptions import InvalidToken, TokenError
from rest_framework_simplejwt.serializers import TokenObtainPairSerializer, TokenRefreshSerializer
from rest_framework_simplejwt.tokens import RefreshToken

from .authentication import TOKEN_VERSION_CLAIM, token_is_current

from .models import Designation, User
from .permission_codes import PERMISSIONS, ordered


class UserSerializer(serializers.ModelSerializer):
    """Representation of a user account; privileged fields (role, designation, employee_id, ...) are read-only here."""

    designation = serializers.CharField(source="designation_name", read_only=True)
    designation_id = serializers.IntegerField(read_only=True, allow_null=True)
    permissions = serializers.ListField(source="permission_codes", child=serializers.CharField(), read_only=True)
    capabilities = serializers.SerializerMethodField()
    batches_created = serializers.SerializerMethodField()

    class Meta:
        model = User
        fields = [
            "id",
            "email",
            "employee_id",
            "full_name",
            "designation",
            "designation_id",
            "department",
            "phone",
            "role",
            "organization",
            "bio",
            "is_active",
            "must_change_password",
            "date_joined",
            "last_login",
            "permissions",
            "capabilities",
            "batches_created",
        ]
        read_only_fields = [
            "id", "email", "employee_id", "role", "is_active", "must_change_password", "date_joined", "last_login", "capabilities",
            "batches_created",
        ]

    def get_capabilities(self, obj) -> list[str]:
        """The user's permissions in plain words ("What you can do")."""
        return [PERMISSIONS[c] for c in obj.permission_codes] + ["Edit your own name, phone and department"]

    def get_batches_created(self, obj) -> int:
        # Only counts that exist in the data are shown; test rows and the seeded reference runs are not anyone's work (core/test_data.py).
        from .test_data import own_batches

        return own_batches(obj).count() if hasattr(obj, "batches") else 0


class AdminUserSerializer(serializers.ModelSerializer):
    """User management: account type, designation, activation and profile details."""

    designation = serializers.CharField(source="designation_name", read_only=True)
    designation_id = serializers.PrimaryKeyRelatedField(
        source="designation", queryset=Designation.objects.all(), allow_null=True, required=False)

    class Meta:
        model = User
        fields = [
            "id",
            "email",
            "employee_id",
            "full_name",
            "designation",
            "designation_id",
            "department",
            "phone",
            "role",
            "organization",
            "bio",
            "is_active",
            "must_change_password",
            "date_joined",
            "last_login",
        ]
        read_only_fields = ["id", "email", "must_change_password", "date_joined", "last_login"]

    def validate_employee_id(self, value: str) -> str:
        if self.instance and value.strip() == self.instance.employee_id:
            return value.strip()
        return _unused_employee_id(value, self.instance)


class DesignationSerializer(serializers.ModelSerializer):
    permissions = serializers.ListField(child=serializers.ChoiceField(choices=list(PERMISSIONS)), required=False, allow_empty=True)
    users_count = serializers.IntegerField(source="users.count", read_only=True)

    class Meta:
        model = Designation
        fields = ["id", "name", "permissions", "users_count"]

    def validate_name(self, value: str) -> str:
        value = value.strip()
        clash = Designation.objects.filter(name__iexact=value).exclude(pk=getattr(self.instance, "pk", None))
        if clash.exists():
            raise serializers.ValidationError("A designation with this name already exists.")
        return value

    def validate_permissions(self, value):
        return ordered(value)


class EmployeeCreateSerializer(serializers.ModelSerializer):
    """Admin-created account: always an Employee with a temporary password that must be changed at first sign-in."""

    full_name = serializers.CharField(max_length=150, allow_blank=False, trim_whitespace=True)
    email = serializers.EmailField()
    designation_id = serializers.PrimaryKeyRelatedField(
        source="designation", queryset=Designation.objects.all(), allow_null=True, required=False)

    class Meta:
        model = User
        fields = ["full_name", "email", "phone", "employee_id", "designation_id"]

    def validate_email(self, value: str) -> str:
        normalized = value.strip().lower()
        if User.objects.filter(email__iexact=normalized).exists():
            raise serializers.ValidationError("A user with this email already exists.")
        return normalized

    def validate_employee_id(self, value: str) -> str:
        return _unused_employee_id(value, None)


def _unused_employee_id(value: str, user) -> str:
    value = value.strip()
    if value and User.objects.filter(employee_id__iexact=value).exclude(pk=getattr(user, "pk", None)).exists():
        raise serializers.ValidationError("This employee ID is already in use.")
    return value


class FeroviaTokenObtainPairSerializer(TokenObtainPairSerializer):
    """Include user role and profile summary in JWT claims and login payload."""

    @classmethod
    def get_token(cls, user):
        token = super().get_token(user)
        token["email"] = user.email
        token["role"] = user.role
        token["full_name"] = user.full_name
        token[TOKEN_VERSION_CLAIM] = user.token_version
        return token

    def validate(self, attrs):
        if "email" in attrs and isinstance(attrs["email"], str):
            attrs["email"] = attrs["email"].strip().lower()
        data = super().validate(attrs)
        data["user"] = UserSerializer(self.user).data
        return data


class FeroviaTokenRefreshSerializer(TokenRefreshSerializer):
    """A refresh token from before a deactivation or password reset must not renew the session."""

    def validate(self, attrs):
        try:
            token = RefreshToken(attrs["refresh"])
        except TokenError as e:
            raise InvalidToken(e.args[0]) from e
        user = User.objects.filter(pk=token.get("user_id")).first()
        if user is None or not user.is_active or not token_is_current(token, user):
            raise InvalidToken("This session has ended. Please sign in again.")
        return super().validate(attrs)


class ProfileUpdateSerializer(serializers.ModelSerializer):
    """Profile update serializer restricted to non-privileged fields."""

    full_name = serializers.CharField(max_length=150, allow_blank=False, trim_whitespace=True)

    class Meta:
        model = User
        fields = ["full_name", "organization", "bio", "phone", "department"]   # designation is Admin-assigned


class ChangePasswordSerializer(serializers.Serializer):
    """Validate old password and enforce password strength on change."""

    old_password = serializers.CharField(write_only=True)
    new_password = serializers.CharField(write_only=True, min_length=8)
    new_password_confirm = serializers.CharField(write_only=True, min_length=8)

    def validate_old_password(self, value: str) -> str:
        user = self.context["request"].user
        if not user.check_password(value):
            raise serializers.ValidationError("Current password is incorrect.")
        return value

    def validate(self, attrs):
        if attrs["new_password"] != attrs["new_password_confirm"]:
            raise serializers.ValidationError({"new_password_confirm": "New passwords do not match."})
        if attrs["new_password"] == attrs["old_password"]:
            raise serializers.ValidationError({"new_password": "Choose a password different from the current one."})
        validate_password(attrs["new_password"], self.context["request"].user)
        return attrs


class LogoutSerializer(serializers.Serializer):
    """Refresh token payload for logout blacklisting."""

    refresh = serializers.CharField()
