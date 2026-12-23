"""Core user model and role definitions for Ferovia."""

from django.contrib.auth.base_user import BaseUserManager
from django.contrib.auth.models import AbstractUser
from django.db import models

from .permission_codes import ADMIN_CODES, NO_DESIGNATION_CODES, ordered


class UserRole(models.TextChoices):
    """Account type. What an Employee may do comes from their Designation."""

    ADMIN = "admin", "Admin"
    EMPLOYEE = "employee", "Employee"


class Designation(models.Model):
    """A job title with a set of permission codes, editable by Admins."""

    name = models.CharField(max_length=100, unique=True)
    permissions = models.JSONField(default=list, blank=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["id"]

    def __str__(self) -> str:
        return self.name


class UserManager(BaseUserManager):
    """Custom manager using email as the unique login identifier."""

    use_in_migrations = True

    def _create_user(self, email: str, password: str | None, **extra_fields):
        if not email:
            raise ValueError("The email address must be set.")
        email = self.normalize_email(email).lower()
        user = self.model(email=email, **extra_fields)
        user.set_password(password)
        user.save(using=self._db)
        return user

    def create_user(self, email: str, password: str | None = None, **extra_fields):
        extra_fields.setdefault("is_staff", False)
        extra_fields.setdefault("is_superuser", False)
        extra_fields.setdefault("role", UserRole.EMPLOYEE)
        return self._create_user(email, password, **extra_fields)

    def create_superuser(self, email: str, password: str | None = None, **extra_fields):
        extra_fields.setdefault("is_staff", True)
        extra_fields.setdefault("is_superuser", True)
        extra_fields.setdefault("role", UserRole.ADMIN)

        if extra_fields.get("is_staff") is not True:
            raise ValueError("Superuser must have is_staff=True.")
        if extra_fields.get("is_superuser") is not True:
            raise ValueError("Superuser must have is_superuser=True.")
        return self._create_user(email, password, **extra_fields)


class User(AbstractUser):
    """Custom user model with email login and role-based access control."""

    username = None
    email = models.EmailField("email address", unique=True)
    full_name = models.CharField(max_length=150, blank=True)
    role = models.CharField(
        max_length=20,
        choices=UserRole.choices,
        default=UserRole.EMPLOYEE,
    )
    organization = models.CharField(max_length=150, blank=True)
    employee_id = models.CharField(max_length=30, blank=True, help_text="Admin-assigned")
    designation = models.ForeignKey(Designation, null=True, blank=True, on_delete=models.SET_NULL, related_name="users")
    department = models.CharField(max_length=100, blank=True)
    phone = models.CharField(max_length=30, blank=True)
    bio = models.TextField(blank=True)
    must_change_password = models.BooleanField(default=False, help_text="Set while the password is a temporary one")
    token_version = models.PositiveIntegerField(default=0, help_text="Raised to end every existing session")
    updated_at = models.DateTimeField(auto_now=True, null=True, blank=True)

    USERNAME_FIELD = "email"
    REQUIRED_FIELDS = ["full_name"]

    objects = UserManager()

    class Meta:
        ordering = ["id"]

    def __str__(self) -> str:
        return f"{self.email} ({self.role})"

    @property
    def is_admin_role(self) -> bool:
        return self.role == UserRole.ADMIN

    @property
    def permission_codes(self) -> list[str]:
        if self.role == UserRole.ADMIN:
            return list(ADMIN_CODES)
        if self.designation_id is None:
            return list(NO_DESIGNATION_CODES)
        return ordered(self.designation.permissions)

    @property
    def designation_name(self) -> str:
        if self.designation_id is not None:
            return self.designation.name
        return "Admin" if self.role == UserRole.ADMIN else ""

    @property
    def title(self) -> str:
        """What the "Signed in as <name> · <title>" badge shows."""
        return self.designation_name or "No designation yet"


class Certification(models.Model):
    """A training course or certification held by an employee, with its validity. Managed by an Admin (user.manage)."""

    KINDS = [("training", "Training"), ("certification", "Certification")]

    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name="certifications")
    kind = models.CharField(max_length=14, choices=KINDS, default="certification")
    name = models.CharField(max_length=150)
    issuer = models.CharField(max_length=150, blank=True)
    issued_on = models.DateField(null=True, blank=True)
    valid_until = models.DateField(null=True, blank=True, help_text="Empty = does not expire")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["valid_until", "name", "id"]

    def __str__(self) -> str:
        return f"{self.name} ({self.user_id})"

    @property
    def days_left(self):
        from django.utils import timezone

        if self.valid_until is None:
            return None
        return (self.valid_until - timezone.localdate()).days

    @property
    def expired(self) -> bool:
        d = self.days_left
        return d is not None and d < 0


class UserSignature(models.Model):
    """NO LONGER USED: the drawn-signature feature was removed from both apps, the API and the PDF report. The table is kept on purpose:
    dropping it would delete the stored images for good and the live database has no backup. Remove it with a migration only when that is decided."""

    user = models.OneToOneField(User, on_delete=models.CASCADE, related_name="signature")
    image_png_b64 = models.TextField()
    updated_at = models.DateTimeField(auto_now=True)


class ActivityLog(models.Model):
    """Who did what, newest first (filled by core.activity.ActivityLogMiddleware; it never blocks a request)."""

    user = models.ForeignKey(User, null=True, on_delete=models.SET_NULL, related_name="activities")
    action = models.CharField(max_length=40)
    text = models.CharField(max_length=200)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at", "-id"]
        indexes = [models.Index(fields=["user", "-created_at"])]
