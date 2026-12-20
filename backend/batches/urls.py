"""URL routes for batches and dashboard."""

from django.urls import include, path
from rest_framework.routers import SimpleRouter

from core.profile_extras import SampleSignatureView

from .views import (
    BatchCsvImportView,
    BatchKpiView,
    BatchLifecycleView,
    BatchReportView,
    BatchPhotoUploadView,
    BatchGoldenCompareView,
    BatchReadingsCsvImportView,
    BatchReadingsView,
    BatchSamplesCsvImportView,
    BatchSamplesView,
    BatchSampleDetailView, BatchSampleVerifyView,
    OrganismViewSet,
    BatchViewSet,
    DashboardAnalyticsView,
    DashboardSummaryView,
    GlossaryView,
)

router = SimpleRouter()
router.register("batches", BatchViewSet, basename="batch")
router.register("organisms", OrganismViewSet, basename="organism")

urlpatterns = [
    path("dashboard/summary/", DashboardSummaryView.as_view(), name="dashboard-summary"),
    path("dashboard/analytics/", DashboardAnalyticsView.as_view(), name="dashboard-analytics"),
    path("glossary/", GlossaryView.as_view(), name="glossary"),
    path("batches/<int:pk>/readings/", BatchReadingsView.as_view(), name="batch-readings"),
    path("batches/<int:pk>/readings/import-csv/", BatchReadingsCsvImportView.as_view(), name="batch-readings-import"),
    path("batches/<int:pk>/samples/", BatchSamplesView.as_view(), name="batch-samples"),
    path("batches/<int:pk>/samples/<int:sid>/", BatchSampleDetailView.as_view(), name="batch-sample-detail"),
    path("batches/<int:pk>/samples/<int:sid>/verify/", BatchSampleVerifyView.as_view(), name="batch-sample-verify"),
    path("batches/<int:pk>/samples/<int:sid>/signature/", SampleSignatureView.as_view(), name="batch-sample-signature"),
    path("batches/<int:pk>/samples/import-csv/", BatchSamplesCsvImportView.as_view(), name="batch-samples-import"),
    path("batches/<int:pk>/golden-compare/", BatchGoldenCompareView.as_view(), name="batch-golden-compare"),
    path("batches/<int:pk>/report.pdf", BatchReportView.as_view(), name="batch-report"),
    path("batches/<int:pk>/kpis/", BatchKpiView.as_view(), name="batch-kpis"),
    path("batches/<int:pk>/lifecycle/", BatchLifecycleView.as_view(), name="batch-lifecycle"),
    path("batches/import-csv/", BatchCsvImportView.as_view(), name="batch-import-csv"),
    path("batches/<int:pk>/upload-photo/", BatchPhotoUploadView.as_view(), name="batch-upload-photo"),
    path("", include(router.urls)),
]
