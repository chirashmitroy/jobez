from django.core.cache import cache

from apps.core.sandbox_client import sandbox_request

DUMMY_SMS_SECONDS = 3600


class SmsProvider:
    def send(self, phone, text):
        raise NotImplementedError


class DummySmsProvider(SmsProvider):
    def send(self, phone, text):
        cache.set(f"dummy_sms:{phone}", text, DUMMY_SMS_SECONDS)
        return f"dummy-{phone}"


def last_dummy_sms(phone):
    return cache.get(f"dummy_sms:{phone}")


class SandboxSmsProvider(SmsProvider):
    def send(self, phone, text):
        return sandbox_request("POST", "/sandbox/api/sms/", {"to": phone, "text": text})["message_id"]
