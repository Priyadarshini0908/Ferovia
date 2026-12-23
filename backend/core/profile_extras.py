"""Profile extras: training / certifications, the activity log and the profile stat cards.

Additive endpoints only; the existing permission codes are used as they are:
 - an employee reads their own certifications / activity; reading someone else's needs `user.manage`;
 - adding, editing and deleting certifications needs `user.manage` (an Admin keeps the training records);
"""

from django.db.models import Count
from django.shortcuts import get_object_or_404
from rest_framework import serializers, status
from rest_framework.exceptions import PermissionDenied, ValidationError
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from .models import ActivityLog, Certification, User
from .permissions import has_code, requires
from .test_data import activity_about_tests, exclude_test_batches, own_batches



class CertificationSerializer(serializers.ModelSerializer):
    days_left = serializers.IntegerField(read_only=True)
    expired = serializers.BooleanField(read_only=True)
    state = serializers.SerializerMethodField()

    class Meta:
        model = Certification
        fields = ["id", "user", "kind", "name", "issuer", "issued_on", "valid_until", "days_left", "expired", "state", "created_at"]
        read_only_fields = ["id", "created_at"]

    def get_state(self, obj) -> str:
        d = obj.days_left
        if d is None:
            return "no_expiry"
        if d < 0:
            return "expired"
        return "expiring" if d <= 30 else "valid"

    def validate(self, attrs):
        issued, until = attrs.get("issued_on"), attrs.get("valid_until")
        if issued and until and until < issued:
            raise ValidationError({"valid_until": "Valid until cannot be before the issue date."})
        return attrs


def _target_user(request) -> User:
    """Own record by default; another user's only with user.manage."""
    raw = request.query_params.get("user", "").strip()
    if not raw or raw == str(request.user.pk):
        return request.user
    if not has_code(request.user, "user.manage"):
        raise PermissionDenied("You can only see your own records.")
    if not raw.isdigit():
        raise ValidationError({"user": "Must be a user id."})
    return get_object_or_404(User, pk=int(raw))


class CertificationListView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        user = _target_user(request)
        data = CertificationSerializer(user.certifications.all(), many=True).data
        return Response({"count": len(data), "results": data})

    def post(self, request):
        if not has_code(request.user, "user.manage"):
            raise PermissionDenied("You do not have permission: user.manage.")
        ser = CertificationSerializer(data=request.data)
        ser.is_valid(raise_exception=True)
        if "user" not in ser.validated_data:
            raise ValidationError({"user": "Choose the employee."})
        ser.save()
        return Response(ser.data, status=status.HTTP_201_CREATED)


class CertificationDetailView(APIView):
    permission_classes = [IsAuthenticated, requires(write="user.manage")]

    def patch(self, request, pk: int):
        obj = get_object_or_404(Certification, pk=pk)
        ser = CertificationSerializer(obj, data=request.data, partial=True)
        ser.is_valid(raise_exception=True)
        ser.save()
        return Response(ser.data)

    def delete(self, request, pk: int):
        get_object_or_404(Certification, pk=pk).delete()
        return Response(status=status.HTTP_204_NO_CONTENT)


class ActivityView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        user = _target_user(request)
        try:
            limit = max(1, min(int(request.query_params.get("limit", 20)), 50))
        except ValueError:
            raise ValidationError({"limit": "Must be a number."})
        rows = ActivityLog.objects.filter(user=user).exclude(activity_about_tests())[:limit]
        return Response({"count": len(rows), "results": [{"id": r.id, "action": r.action, "text": r.text, "at": r.created_at} for r in rows]})


class StatsView(APIView):
    """The four stat cards of the profile. Batches and verified samples come from the data itself; the rest are
    counted from the activity log, which starts when this feature was installed (`since`)."""

    permission_classes = [IsAuthenticated]

    def get(self, request):
        from batches.models import Batch, Sample

        user = _target_user(request)
        mine = ActivityLog.objects.filter(user=user).exclude(activity_about_tests())    # what the person did, not what the test suite did
        counts = dict(mine.values_list("action").annotate(n=Count("id")))
        first = mine.order_by("created_at").values_list("created_at", flat=True).first()
        return Response({
            "batches": own_batches(user).count(),
            "samples": counts.get("sample_added", 0) + counts.get("samples_imported", 0),
            "samples_verified": exclude_test_batches(Sample.objects.filter(qc_verified_by=user)).count(),
            "alerts_handled": counts.get("alert_acknowledged", 0),
            "reports": counts.get("report_generated", 0),
            "since": first,
        })
