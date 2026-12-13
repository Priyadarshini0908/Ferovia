"""Views for health check, authentication, profile, and admin user management."""

import hashlib
import json

from django.contrib.auth import update_session_auth_hash
from django.db.models import Count, Max
from django.utils import timezone
from django.utils.dateparse import parse_datetime
from rest_framework import generics, status, viewsets
from rest_framework.exceptions import PermissionDenied, ValidationError
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView
from rest_framework_simplejwt.exceptions import TokenError
from rest_framework_simplejwt.tokens import RefreshToken
from rest_framework_simplejwt.views import TokenObtainPairView, TokenRefreshView

from .models import Designation, User
from .permission_codes import PERMISSIONS
from .permissions import IsAdminRole, has_code, requires
from .serializers import (
    AdminUserSerializer,
    ChangePasswordSerializer,
    DesignationSerializer,
    FeroviaTokenObtainPairSerializer,
    LogoutSerializer,
    ProfileUpdateSerializer,
    RegisterSerializer,
    UserSerializer,
)
from .throttles import LoginRateThrottle


class HealthCheckView(APIView):
    """Public liveness endpoint."""

    permission_classes = [AllowAny]
    authentication_classes = []

    def get(self, request):
        return Response({"status": "ok", "service": "ferovia-backend"}, status=status.HTTP_200_OK)


class RegisterView(generics.CreateAPIView):
    """Register a new Employee account (no designation yet) and issue initial JWT pair."""

    permission_classes = [AllowAny]
    serializer_class = RegisterSerializer

    def create(self, request, *args, **kwargs):
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        user = serializer.save()
        refresh = RefreshToken.for_user(user)
        refresh["email"] = user.email
        refresh["role"] = user.role
        refresh["full_name"] = user.full_name
        return Response(
            {
                "user": UserSerializer(user).data,
                "access": str(refresh.access_token),
                "refresh": str(refresh),
            },
            status=status.HTTP_201_CREATED,
        )


class LoginView(TokenObtainPairView):
    """Authenticate user with email + password and rate-limit attempts."""

    permission_classes = [AllowAny]
    throttle_classes = [LoginRateThrottle]
    serializer_class = FeroviaTokenObtainPairSerializer


class RefreshView(TokenRefreshView):
    """Exchange a valid refresh token for a rotated access/refresh pair."""

    permission_classes = [AllowAny]


class LogoutView(APIView):
    """Blacklist the provided refresh token on logout."""

    permission_classes = [IsAuthenticated]
    serializer_class = LogoutSerializer

    def post(self, request):
        serializer = LogoutSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        raw_token = serializer.validated_data["refresh"]
        try:
            token = RefreshToken(raw_token)
            token.blacklist()
        except TokenError:
            return Response(
                {"detail": "Invalid or expired refresh token."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        return Response({"detail": "Successfully logged out."}, status=status.HTTP_200_OK)


class ProfileView(generics.RetrieveUpdateAPIView):
    """Retrieve or update the authenticated user's profile."""

    permission_classes = [IsAuthenticated]

    def get_object(self):
        return self.request.user

    def get_serializer_class(self):
        if self.request.method in ("PUT", "PATCH"):
            return ProfileUpdateSerializer
        return UserSerializer

    def update(self, request, *args, **kwargs):
        # Only name/organization/bio/phone/designation/department are writable here; the reply is the full profile.
        super().update(request, *args, **kwargs)
        return Response(UserSerializer(request.user).data)


class ChangePasswordView(APIView):
    """Allow authenticated users to change their password."""

    permission_classes = [IsAuthenticated]
    serializer_class = ChangePasswordSerializer

    def post(self, request):
        serializer = ChangePasswordSerializer(data=request.data, context={"request": request})
        serializer.is_valid(raise_exception=True)
        user = request.user
        user.set_password(serializer.validated_data["new_password"])
        user.save(update_fields=["password"])
        update_session_auth_hash(request, user)
        return Response({"detail": "Password updated successfully."}, status=status.HTTP_200_OK)


class AdminUserViewSet(viewsets.ModelViewSet):
    """User management (permission user.manage). Only an Admin may touch Admin accounts or change account types."""

    queryset = User.objects.select_related("designation").order_by("id")
    serializer_class = AdminUserSerializer
    permission_classes = [IsAuthenticated, requires(read="user.manage", write="user.manage")]
    http_method_names = ["get", "patch", "put", "delete", "head", "options"]

    def _guard(self, target, data):
        me = self.request.user
        if me.is_admin_role:
            return
        if target.is_admin_role or target.pk == me.pk:
            raise PermissionDenied("Only an Admin can change this account.")
        if "role" in data and data["role"] != target.role:
            raise PermissionDenied("Only an Admin can change the account type.")

    def perform_update(self, serializer):
        self._guard(serializer.instance, serializer.validated_data)
        serializer.save()

    def perform_destroy(self, instance):
        self._guard(instance, {})
        instance.delete()


class PermissionListView(APIView):
    """All permission codes with their plain-words labels (the columns of the grid)."""

    permission_classes = [IsAuthenticated, requires(read="user.manage")]

    def get(self, request):
        return Response({"results": [{"code": c, "label": label} for c, label in PERMISSIONS.items()]})


class DesignationViewSet(viewsets.ModelViewSet):
    """Designations and their permissions. Read with user.manage; only Admins change them."""

    queryset = Designation.objects.all()
    serializer_class = DesignationSerializer
    pagination_class = None

    def get_permissions(self):
        if self.request.method in ("GET", "HEAD", "OPTIONS"):
            return [IsAuthenticated(), requires(read="user.manage")()]
        return [IsAuthenticated(), IsAdminRole()]

    def perform_destroy(self, instance):
        if instance.users.exists():
            raise ValidationError({"detail": "Reassign its users before deleting this designation."})
        instance.delete()


class SyncView(APIView):
    """Cheap change-detection endpoint for live sync between the phone and web clients.

    Returns a `token` that changes whenever any batch/alert/own-profile (or, for admins, any user) is created,
    edited or deleted. Clients poll this (every few seconds) and only refetch the heavy lists when the token
    differs from the last one they saw. Supports `If-None-Match` (ETag) -> 304 with an empty body, and an
    optional `?since=<ISO timestamp>` that adds per-resource `changed` flags (edits only; deletes are detected
    through the count in the token).
    """

    permission_classes = [IsAuthenticated]

    @staticmethod
    def _latest(*values):
        values = [v for v in values if v is not None]
        return max(values) if values else None

    def get(self, request):
        from batches.models import Batch
        from intelligence.models import Alert

        from batches.models import KineticFit, Organism, Reading, Sample

        b = Batch.objects.aggregate(n=Count("id"), last=Max("updated_at"))
        series = {
            "readings": Reading.objects.aggregate(n=Count("id"), last=Max("updated_at")),
            "samples": Sample.objects.aggregate(n=Count("id"), last=Max("updated_at")),
            "fits": KineticFit.objects.aggregate(n=Count("id"), last=Max("updated_at")),
            "organisms": Organism.objects.aggregate(n=Count("id"), last=Max("updated_at")),
        }
        a = Alert.objects.aggregate(n=Count("id"), last_u=Max("updated_at"), last_c=Max("created_at"))
        unread = Alert.objects.filter(is_read=False).count()
        alerts_last = self._latest(a["last_u"], a["last_c"])
        me = request.user
        see_users = has_code(me, "user.manage")
        resources = {
            "batches": {"count": b["n"], "last_updated": b["last"]},
            "alerts": {"count": a["n"], "unread": unread, "last_updated": alerts_last},
            **{k: {"count": v["n"], "last_updated": v["last"]} for k, v in series.items()},
            "profile": {"last_updated": me.updated_at, "role": me.role, "active": me.is_active,
                        "designation": me.designation_name, "permissions": ",".join(me.permission_codes)},
        }
        if see_users:
            u = User.objects.aggregate(n=Count("id"), last=Max("updated_at"))
            resources["users"] = {"count": u["n"], "last_updated": u["last"]}

        def iso(v):
            return v.isoformat() if v else None

        flat = {k: {kk: (iso(vv) if kk == "last_updated" else vv) for kk, vv in v.items()} for k, v in resources.items()}
        digest = hashlib.sha1(json.dumps(flat, sort_keys=True).encode()).hexdigest()[:16]
        etag = f'"{digest}"'
        # Proxies (e.g. Render's edge) may weaken the ETag to W/"..." and clients may send a list, so compare tolerantly.
        sent = {t.strip().removeprefix("W/") for t in request.headers.get("If-None-Match", "").split(",")}
        if etag in sent or "*" in sent:
            resp = Response(status=status.HTTP_304_NOT_MODIFIED)
            resp["ETag"] = etag
            return resp

        since = request.query_params.get("since", "").strip()
        since_dt = parse_datetime(since) if since else None
        if since and since_dt is None:
            return Response({"since": "Use an ISO-8601 timestamp."}, status=status.HTTP_400_BAD_REQUEST)
        body = {"token": digest, "server_time": timezone.now().isoformat(), "resources": flat}
        if since_dt is not None:
            if timezone.is_naive(since_dt):
                since_dt = timezone.make_aware(since_dt)
            body["changed"] = {
                k: bool(v["last_updated"] and parse_datetime(v["last_updated"]) > since_dt) for k, v in flat.items()
            }
        resp = Response(body, status=status.HTTP_200_OK)
        resp["ETag"] = etag
        resp["Cache-Control"] = "no-cache"
        return resp
