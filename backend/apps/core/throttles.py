from rest_framework.throttling import SimpleRateThrottle

PERIOD_SECONDS = {"s": 1, "m": 60, "h": 3600, "d": 86400, "w": 604800}


class ScopedThrottle(SimpleRateThrottle):
    scope = None

    def parse_rate(self, rate):
        if rate is None:
            return (None, None)
        count, period = rate.split("/")
        return (int(count), PERIOD_SECONDS[period[0]])

    def get_cache_key(self, request, view):
        if request.user and request.user.is_authenticated:
            ident = f"user:{request.user.pk}"
        else:
            ident = f"ip:{self.get_ident(request)}"
        return self.cache_format % {"scope": self.scope, "ident": ident}


class AuthThrottle(ScopedThrottle):
    scope = "auth"


class OtpSendThrottle(ScopedThrottle):
    scope = "otp_send"


class OtpVerifyThrottle(ScopedThrottle):
    scope = "otp_verify"


class ApplyThrottle(ScopedThrottle):
    scope = "apply"


class MessageThrottle(ScopedThrottle):
    scope = "message"


class UploadThrottle(ScopedThrottle):
    scope = "upload"


class ReportThrottle(ScopedThrottle):
    scope = "report"


class WebhookThrottle(ScopedThrottle):
    scope = "webhook"

    def get_cache_key(self, request, view):
        return self.cache_format % {"scope": self.scope, "ident": f"ip:{self.get_ident(request)}"}


class CaseOpenThrottle(ScopedThrottle):
    scope = "case_open"


class CaseEvidenceThrottle(ScopedThrottle):
    scope = "case_evidence"


class DataRequestThrottle(ScopedThrottle):
    scope = "data_request"
