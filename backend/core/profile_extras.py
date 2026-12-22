"""Profile extras: training / certifications, the digital signature, the activity log and the profile stat cards.

Additive endpoints only; the existing permission codes are used as they are:
 - an employee reads their own certifications / activity; reading someone else's needs `user.manage`;
 - adding, editing and deleting certifications needs `user.manage` (an Admin keeps the training records);
 - the signature belongs to its owner (anyone signed in may read the signature of a QC verifier through the sample).
"""

import base64
import binascii
import struct

from django.db.models import Count
from django.shortcuts import get_object_or_404
from rest_framework import serializers, status
from rest_framework.exceptions import PermissionDenied, ValidationError
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from .models import ActivityLog, Certification, User, UserSignature
from .permissions import has_code, requires
from .test_data import activity_about_tests, exclude_test_batches, own_batches

MAX_SIGNATURE_BYTES = 200_000
MAX_SIGNATURE_PIXELS = (1200, 600)
PNG_MAGIC = b"\x89PNG\r\n\x1a\n"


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


def _png_size(raw: bytes):
    if len(raw) < 24 or not raw.startswith(PNG_MAGIC) or raw[12:16] != b"IHDR":
        return None
    return struct.unpack(">II", raw[16:24])


def decode_signature(value) -> bytes:
    """A PNG from a data URL or plain base64; raises ValidationError when it is not a small, real PNG."""
    if not isinstance(value, str) or not value.strip():
        raise ValidationError({"image": "The signature image is required."})
    b64 = value.split(",", 1)[1] if value.startswith("data:") else value
    try:
        raw = base64.b64decode(b64, validate=True)
    except (binascii.Error, ValueError):
        raise ValidationError({"image": "The signature is not valid base64."})
    if len(raw) > MAX_SIGNATURE_BYTES:
        raise ValidationError({"image": f"The signature image is too large (limit {MAX_SIGNATURE_BYTES // 1000} KB)."})
    size = _png_size(raw)
    if size is None:
        raise ValidationError({"image": "The signature must be a PNG image."})
    if size[0] > MAX_SIGNATURE_PIXELS[0] or size[1] > MAX_SIGNATURE_PIXELS[1] or size[0] < 10 or size[1] < 10:
        raise ValidationError({"image": "The signature image has an unusual size."})
    return raw


def signature_data_url(user) -> str | None:
    sig = getattr(user, "signature", None) if user is not None else None
    return f"data:image/png;base64,{sig.image_png_b64}" if sig else None


class SignatureView(APIView):
    """The signed-in user's own signature."""

    permission_classes = [IsAuthenticated]

    def get(self, request):
        sig = UserSignature.objects.filter(user=request.user).first()
        return Response({
            "has_signature": sig is not None,
            "image": f"data:image/png;base64,{sig.image_png_b64}" if sig else None,
            "updated_at": sig.updated_at if sig else None,
        })

    def put(self, request):
        raw = decode_signature(request.data.get("image"))
        sig, _ = UserSignature.objects.update_or_create(user=request.user, defaults={"image_png_b64": base64.b64encode(raw).decode()})
        return Response({"has_signature": True, "image": f"data:image/png;base64,{sig.image_png_b64}", "updated_at": sig.updated_at})

    def delete(self, request):
        UserSignature.objects.filter(user=request.user).delete()
        return Response(status=status.HTTP_204_NO_CONTENT)


class SampleSignatureView(APIView):
    """The QC verifier's signature for one verified sample (shown under 'QC verified')."""

    permission_classes = [IsAuthenticated, requires(read="batch.view")]

    def get(self, request, pk: int, sid: int):
        from batches.models import Sample

        sample = get_object_or_404(Sample, pk=sid, batch_id=pk)
        verifier = sample.qc_verified_by
        return Response({
            "verified": bool(sample.qc_verified_at),
            "signed_by": sample.qc_verified_by_name,
            "image": signature_data_url(verifier) if sample.qc_verified_at else None,
        })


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
