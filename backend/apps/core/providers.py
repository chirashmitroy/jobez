from django.conf import settings
from django.core.exceptions import ImproperlyConfigured
from django.utils.module_loading import import_string

TEST_ONLY_PREFIXES = ("Dummy", "Sandbox")


def test_only_providers_allowed():
    return settings.DEBUG or settings.ENABLE_SANDBOX


def get_provider(setting_name):
    class_path = getattr(settings, setting_name)
    provider_class = import_string(class_path)
    if provider_class.__name__.startswith(TEST_ONLY_PREFIXES) and not test_only_providers_allowed():
        raise ImproperlyConfigured(f"{setting_name} points to a test-only provider.")
    return provider_class()
