"""Serializers for authentication, profile, and admin user management."""

from django.contrib.auth.password_validation import validate_password
from rest_framework import serializers
from rest_framework_simplejwt.serializers import TokenObtainPairSerializer

from .models import User, UserRole


class UserSerializer(serializers.ModelSerializer):
    """Read-only representation of a user account."""

    class Meta:
        model = User
        fields = [
            "id",
            "email",
            "full_name",
            "role",
            "organization",
            "bio",
            "is_active",
            "date_joined",
        ]
        read_only_fields = ["id", "email", "role", "is_active", "date_joined"]


class AdminUserSerializer(serializers.ModelSerializer):
    """Admin-only serializer allowing role and activation updates."""

    class Meta:
        model = User
        fields = [
            "id",
            "email",
            "full_name",
            "role",
            "organization",
            "bio",
            "is_active",
            "date_joined",
        ]
        read_only_fields = ["id", "email", "date_joined"]


class RegisterSerializer(serializers.ModelSerializer):
    """Self-registration serializer; always assigns Viewer role."""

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
        # Force Viewer role regardless of any extra payload fields
        return User.objects.create_user(
            email=validated_data["email"],
            password=password,
            full_name=validated_data.get("full_name", ""),
            organization=validated_data.get("organization", ""),
            role=UserRole.VIEWER,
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
        fields = ["full_name", "organization", "bio"]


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
