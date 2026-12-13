"""Serializers for authentication, profile, and admin user management."""

from django.contrib.auth.password_validation import validate_password
from rest_framework import serializers
from rest_framework_simplejwt.serializers import TokenObtainPairSerializer

from .models import Designation, User, UserRole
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
            "date_joined",
            "last_login",
            "permissions",
            "capabilities",
            "batches_created",
        ]
        read_only_fields = [
            "id", "email", "employee_id", "role", "is_active", "date_joined", "last_login", "capabilities", "batches_created",
        ]

    def get_capabilities(self, obj) -> list[str]:
        """The user's permissions in plain words ("What you can do")."""
        return [PERMISSIONS[c] for c in obj.permission_codes] + ["Edit your own name, phone and department"]

    def get_batches_created(self, obj) -> int:
        # Only counts that exist in the data are shown. Samples/alerts carry no author, so they are NOT counted (needs the AuditLog).
        return obj.batches.count() if hasattr(obj, "batches") else 0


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
            "date_joined",
            "last_login",
        ]
        read_only_fields = ["id", "email", "date_joined", "last_login"]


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


class RegisterSerializer(serializers.ModelSerializer):
    """Self-registration: always an Employee with no designation (view only) until an Admin assigns one."""

    password = serializers.CharField(write_only=True, min_length=8)
    password_confirm = serializers.CharField(write_only=True, min_length=8)

    class Meta:
        model = User
        fields = ["email", "full_name", "organization", "password", "password_confirm"]

    def validate_email(self, value: str) -> str:
        normalized = value.strip().lower()
        if User.objects.filter(email=normalized).exists():
            raise serializers.ValidationError("A user with this email already exists.")
        return normalized

    def validate(self, attrs):
        if attrs["password"] != attrs["password_confirm"]:
            raise serializers.ValidationError({"password_confirm": "Passwords do not match."})
        validate_password(attrs["password"])
        return attrs

    def create(self, validated_data):
        validated_data.pop("password_confirm")
        password = validated_data.pop("password")
        # Force Employee without designation regardless of any extra payload fields
        return User.objects.create_user(
            email=validated_data["email"],
            password=password,
            full_name=validated_data.get("full_name", ""),
            organization=validated_data.get("organization", ""),
            role=UserRole.EMPLOYEE,
        )


class FeroviaTokenObtainPairSerializer(TokenObtainPairSerializer):
    """Include user role and profile summary in JWT claims and login payload."""

    @classmethod
    def get_token(cls, user):
        token = super().get_token(user)
        token["email"] = user.email
        token["role"] = user.role
        token["full_name"] = user.full_name
        return token

    def validate(self, attrs):
        if "email" in attrs and isinstance(attrs["email"], str):
            attrs["email"] = attrs["email"].strip().lower()
        data = super().validate(attrs)
        data["user"] = UserSerializer(self.user).data
        return data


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
        validate_password(attrs["new_password"], self.context["request"].user)
        return attrs


class LogoutSerializer(serializers.Serializer):
    """Refresh token payload for logout blacklisting."""

    refresh = serializers.CharField()
