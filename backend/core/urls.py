"""URL routes for authentication, profile, and user management."""

from django.urls import include, path
from rest_framework.routers import SimpleRouter

from .profile_extras import ActivityView, CertificationDetailView, CertificationListView, SignatureView, StatsView
from .views import (
    AdminUserViewSet,
    ChangePasswordView,
    DesignationViewSet,
    PermissionListView,
    LoginView,
    LogoutView,
    ProfileView,
    RefreshView,
)

router = SimpleRouter()
router.register("users", AdminUserViewSet, basename="admin-users")
router.register("designations", DesignationViewSet, basename="designations")

urlpatterns = [
    path("login/", LoginView.as_view(), name="auth-login"),
    path("refresh/", RefreshView.as_view(), name="auth-refresh"),
    path("logout/", LogoutView.as_view(), name="auth-logout"),
    path("profile/", ProfileView.as_view(), name="auth-profile"),
    path("change-password/", ChangePasswordView.as_view(), name="auth-change-password"),
    path("permissions/", PermissionListView.as_view(), name="permission-list"),
    path("certifications/", CertificationListView.as_view(), name="certification-list"),
    path("certifications/<int:pk>/", CertificationDetailView.as_view(), name="certification-detail"),
    path("signature/", SignatureView.as_view(), name="signature"),
    path("activity/", ActivityView.as_view(), name="activity"),
    path("stats/", StatsView.as_view(), name="profile-stats"),
    path("", include(router.urls)),
]
