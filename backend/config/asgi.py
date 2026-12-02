import os

from django.core.asgi import get_asgi_application

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings.prod")
django_application = get_asgi_application()

from channels.routing import ProtocolTypeRouter, URLRouter
from channels.security.websocket import OriginValidator
from django.conf import settings

from apps.core.channels_auth import CookieJWTAuthMiddleware
from config.routing import websocket_urlpatterns

application = ProtocolTypeRouter(
    {
        "http": django_application,
        "websocket": OriginValidator(
            CookieJWTAuthMiddleware(URLRouter(websocket_urlpatterns)),
            [*settings.ALLOWED_HOSTS, settings.FRONTEND_ORIGIN],
        ),
    }
)
