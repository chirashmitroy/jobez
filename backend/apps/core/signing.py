import hashlib
import hmac


def signature_for(raw_body: bytes, secret: str) -> str:
    return hmac.new(secret.encode(), raw_body, hashlib.sha256).hexdigest()


def signature_matches(raw_body: bytes, signature: str, secret: str) -> bool:
    return hmac.compare_digest(signature_for(raw_body, secret), signature or "")
