"""URL routes for batches and dashboard."""

from django.urls import include, path
from rest_framework.routers import SimpleRouter

from .views import BatchCsvImportView, BatchPhotoUploadView, BatchViewSet, DashboardSummaryView

router = SimpleRouter()
router.register("batches", BatchViewSet, basename="batch")

urlpatterns = [
    path("dashboard/summary/", DashboardSummaryView.as_view(), name="dashboard-summary"),
    path("batches/import-csv/", BatchCsvImportView.as_view(), name="batch-import-csv"),
    path("batches/<int:pk>/upload-photo/", BatchPhotoUploadView.as_view(), name="batch-upload-photo"),
    path("", include(router.urls)),
]
