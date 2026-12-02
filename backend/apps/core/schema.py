from django.conf import settings
from drf_spectacular.views import SpectacularAPIView
from rest_framework.permissions import AllowAny

from apps.core.permissions import IsStaffUser


class SchemaView(SpectacularAPIView):
    def get_permissions(self):
        if settings.DEBUG:
            return [AllowAny()]
        return [IsStaffUser()]
