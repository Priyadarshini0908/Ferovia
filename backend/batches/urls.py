"""URL routes for batches and dashboard."""

from django.urls import include, path
from rest_framework.routers import SimpleRouter

from core.profile_extras import SampleSignatureView

from .downstream_api import DownstreamStepView, DownstreamView, ProductQCView, SampleRejectView, TraceView
from .upstream_api import CalibrationView, MediaView, SeedTrainView, SterilisationView, StrainView, UpstreamView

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
    path("batches/<int:pk>/downstream/", DownstreamView.as_view(), name="batch-downstream"),
    path("batches/<int:pk>/downstream/<str:kind>/", DownstreamStepView.as_view(), name="batch-downstream-step"),
    path("batches/<int:pk>/product-qc/", ProductQCView.as_view(), name="batch-product-qc"),
    path("batches/<int:pk>/samples/<int:sid>/reject/", SampleRejectView.as_view(), name="batch-sample-reject"),
    path("batches/<int:pk>/trace/", TraceView.as_view(), name="batch-trace"),
    path("batches/<int:pk>/upstream/", UpstreamView.as_view(), name="batch-upstream"),
    path("batches/<int:pk>/upstream/media/", MediaView.as_view(), name="batch-upstream-media"),
    path("batches/<int:pk>/upstream/sterilisation/", SterilisationView.as_view(), name="batch-upstream-sterilisation"),
    path("batches/<int:pk>/upstream/seed-train/", SeedTrainView.as_view(), name="batch-upstream-seed-train"),
    path("batches/<int:pk>/upstream/calibration/", CalibrationView.as_view(), name="batch-upstream-calibration"),
    path("batches/<int:pk>/upstream/strain/", StrainView.as_view(), name="batch-upstream-strain"),
    path("batches/import-csv/", BatchCsvImportView.as_view(), name="batch-import-csv"),
    path("batches/<int:pk>/upload-photo/", BatchPhotoUploadView.as_view(), name="batch-upload-photo"),
    path("", include(router.urls)),
]
