from string import Template

from django.core.cache import cache

from apps.notifications.models import NotificationTemplate

TEMPLATE_CACHE_SECONDS = 300


def render(text: str, context: dict) -> str:
    return Template(text).safe_substitute({key: str(value) for key, value in context.items()})


def load_template(key: str) -> NotificationTemplate:
    template = cache.get(f"notification_template:{key}")
    if template is None:
        template = NotificationTemplate.objects.get(key=key, is_active=True)
        cache.set(f"notification_template:{key}", template, TEMPLATE_CACHE_SECONDS)
    return template


def forget_template(key: str) -> None:
    cache.delete(f"notification_template:{key}")
