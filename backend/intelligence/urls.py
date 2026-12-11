"""URL routes for Digital Twin, AFIE, AI, and Alerts."""

from django.urls import path

from .views import (
    AfieEvaluateView,
    AfieRulesView,
    AiRecommendView,
    AlertListView,
    AlertMarkReadView,
    AlertUnreadCountView,
    DigitalTwinSimulateView,
)

urlpatterns = [
    path("digital-twin/simulate/", DigitalTwinSimulateView.as_view(), name="digital-twin-simulate"),
    path("afie/rules/", AfieRulesView.as_view(), name="afie-rules"),
    path("afie/evaluate/", AfieEvaluateView.as_view(), name="afie-evaluate"),
    path("ai/recommend/", AiRecommendView.as_view(), name="ai-recommend"),
    path("alerts/", AlertListView.as_view(), name="alert-list"),
    path("alerts/unread-count/", AlertUnreadCountView.as_view(), name="alert-unread-count"),
    path("alerts/<int:pk>/mark-read/", AlertMarkReadView.as_view(), name="alert-mark-read"),
]
