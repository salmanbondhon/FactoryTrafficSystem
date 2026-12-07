
from django.urls import path, include
from rest_framework.routers import DefaultRouter

from .views import (
    JunctionViewSet,
    TelemetryEventCreateView,
    ControllerCommandViewSet,
    AuditLogViewSet,
)

router = DefaultRouter()

router.register(
    r"junctions",
    JunctionViewSet,
    basename="junction"
)

router.register(
    r"controller-commands",
    ControllerCommandViewSet,
    basename="controller-command"
)

router.register(
    r"audit-logs",
    AuditLogViewSet,
    basename="audit-log"
)

urlpatterns = [
    path("", include(router.urls)),
    path(
        "telemetry/",
        TelemetryEventCreateView.as_view(),
        name="telemetry-create"
    ),
]
