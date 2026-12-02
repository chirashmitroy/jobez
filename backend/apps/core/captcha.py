HONEYPOT_FIELD = "website"
SANDBOX_CAPTCHA_ANSWER = "sandbox-pass"


class CaptchaVerifier:
    def verify(self, token, ip_address):
        raise NotImplementedError


class DummyCaptchaVerifier(CaptchaVerifier):
    def verify(self, token, ip_address):
        return token == SANDBOX_CAPTCHA_ANSWER


def honeypot_is_filled(data, field_name=HONEYPOT_FIELD):
    return bool(data.get(field_name))
