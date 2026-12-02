import pytest
from django.core.exceptions import ImproperlyConfigured
from rest_framework.test import APIRequestFactory

from apps.core.captcha import DummyCaptchaVerifier, honeypot_is_filled
from apps.core.exceptions import LimitReached, NotAllowed, RuleBroken, api_exception_handler
from apps.core.pagination import page_number_from
from apps.core.providers import get_provider
from apps.core.text import mask_email
from apps.core.throttles import AuthThrottle


def test_rule_broken_maps_to_400():
    response = api_exception_handler(RuleBroken("Project is closed."), {})

    assert response.status_code == 400
    assert response.data == {"detail": "Project is closed."}


def test_not_allowed_maps_to_403():
    assert api_exception_handler(NotAllowed("No."), {}).status_code == 403


def test_limit_reached_maps_to_429():
    assert api_exception_handler(LimitReached("Slow down."), {}).status_code == 429


def test_dummy_provider_refused_outside_debug_and_sandbox(settings):
    settings.DEBUG = False
    settings.ENABLE_SANDBOX = False
    settings.CAPTCHA_VERIFIER_CLASS = "apps.core.captcha.DummyCaptchaVerifier"

    with pytest.raises(ImproperlyConfigured):
        get_provider("CAPTCHA_VERIFIER_CLASS")


def test_dummy_provider_allowed_in_sandbox(settings):
    settings.ENABLE_SANDBOX = True
    settings.CAPTCHA_VERIFIER_CLASS = "apps.core.captcha.DummyCaptchaVerifier"

    assert isinstance(get_provider("CAPTCHA_VERIFIER_CLASS"), DummyCaptchaVerifier)


def test_dummy_captcha_accepts_only_sandbox_token():
    verifier = DummyCaptchaVerifier()

    assert verifier.verify("sandbox-pass", "1.2.3.4")
    assert not verifier.verify("anything", "1.2.3.4")


def test_honeypot():
    assert honeypot_is_filled({"website": "http://spam"})
    assert not honeypot_is_filled({"website": ""})


def test_mask_email():
    assert mask_email("asha@example.com") == "a***@example.com"


@pytest.mark.parametrize("page", ["0", "501", "x"])
def test_page_number_out_of_range(page):
    from rest_framework.exceptions import NotFound
    from rest_framework.request import Request

    request = Request(APIRequestFactory().get("/", {"page": page}))
    with pytest.raises(NotFound):
        page_number_from(request)


def test_scoped_throttle_supports_weekly_rates():
    assert AuthThrottle().parse_rate("3/week") == (3, 604800)
