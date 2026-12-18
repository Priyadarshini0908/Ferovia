"""URL routes for Digital Twin, AFIE, AI, and Alerts."""

from django.urls import path

from .ml_views import MlPredictView
from .views import (
    AfieEvaluateBatchView,
    AfieEvaluateView,
    AfieRulesView,
    AiRecommendView,
    AlertListView,
    AlertMarkReadView,
    AlertUnreadCountView,
    DigitalTwinSimulateView,
    TwinV2PresetsView,
    TwinV2SimulateView,
    TwinV2WhatIfView,
)

urlpatterns = [
    path("digital-twin/v2/presets/", TwinV2PresetsView.as_view(), name="digital-twin-v2-presets"),
    path("digital-twin/v2/simulate/", TwinV2SimulateView.as_view(), name="digital-twin-v2-simulate"),
    path("digital-twin/v2/whatif/", TwinV2WhatIfView.as_view(), name="digital-twin-v2-whatif"),
    path("digital-twin/simulate/", DigitalTwinSimulateView.as_view(), name="digital-twin-simulate"),
    path("afie/rules/", AfieRulesView.as_view(), name="afie-rules"),
    path("afie/evaluate-batch/<int:pk>/", AfieEvaluateBatchView.as_view(), name="afie-evaluate-batch"),
    path("afie/evaluate/", AfieEvaluateView.as_view(), name="afie-evaluate"),
    path("ml/predict/", MlPredictView.as_view(), name="ml-predict"),
    path("ai/recommend/", AiRecommendView.as_view(), name="ai-recommend"),
    path("alerts/", AlertListView.as_view(), name="alert-list"),
    path("alerts/unread-count/", AlertUnreadCountView.as_view(), name="alert-unread-count"),
    path("alerts/<int:pk>/mark-read/", AlertMarkReadView.as_view(), name="alert-mark-read"),
]
