from django.conf import settings
from django.contrib import admin
from django.urls import include, path

urlpatterns = [
    path("api/", include("apps.core.urls")),
    path("api/", include("apps.users.urls")),
    path("api/", include("apps.notifications.urls")),
    path("api/", include("apps.billing.urls")),
    path("api/", include("apps.trust.urls")),
    path("api/", include("apps.market.urls")),
    path("api/", include("apps.verification.urls")),
    path("api/", include("apps.interactions.urls")),
    path("api/", include("apps.ranking.urls")),
    path("api/", include("apps.chat.urls")),
    path("api/", include("apps.cases.urls")),
    path("api/", include("apps.privacy.urls")),
    path("internal/workez/", include("apps.workez_bridge.urls")),
    path(settings.ADMIN_URL, admin.site.urls),
]

if settings.ENABLE_SANDBOX:
    urlpatterns.append(path("sandbox/", include("apps.sandbox.urls")))
