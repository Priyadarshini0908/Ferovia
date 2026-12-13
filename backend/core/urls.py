"""URL routes for authentication, profile, and user management."""

from django.urls import include, path
from rest_framework.routers import SimpleRouter

from .views import (
    AdminUserViewSet,
    ChangePasswordView,
    DesignationViewSet,
    PermissionListView,
    LoginView,
    LogoutView,
    ProfileView,
    RefreshView,
    RegisterView,
)

router = SimpleRouter()
router.register("users", AdminUserViewSet, basename="admin-users")
router.register("designations", DesignationViewSet, basename="designations")

urlpatterns = [
    path("register/", RegisterView.as_view(), name="auth-register"),
    path("login/", LoginView.as_view(), name="auth-login"),
    path("refresh/", RefreshView.as_view(), name="auth-refresh"),
    path("logout/", LogoutView.as_view(), name="auth-logout"),
    path("profile/", ProfileView.as_view(), name="auth-profile"),
    path("change-password/", ChangePasswordView.as_view(), name="auth-change-password"),
    path("permissions/", PermissionListView.as_view(), name="permission-list"),
    path("", include(router.urls)),
]
