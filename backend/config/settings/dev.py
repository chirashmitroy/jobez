from pathlib import Path

import environ

LOCAL_ENV_FILE = Path(__file__).resolve().parent.parent.parent / ".env"
if LOCAL_ENV_FILE.exists():
    environ.Env.read_env(LOCAL_ENV_FILE)

from config.jwt_keys import local_key_pair

from .base import *

DEBUG = env.bool("DEBUG", default=True)
SECRET_KEY = env.str("SECRET_KEY", default="dev-only-insecure-key-change-me-0123456789abcdef")
if not JWT_PRIVATE_KEY:
    JWT_PRIVATE_KEY, JWT_PUBLIC_KEY = local_key_pair(BASE_DIR / ".jwt-keys")
ALLOWED_HOSTS = env.list("ALLOWED_HOSTS", default=["localhost", "127.0.0.1", "web"])

COOKIE_SECURE = env.bool("COOKIE_SECURE", default=False)
SESSION_COOKIE_SECURE = COOKIE_SECURE
CSRF_COOKIE_SECURE = COOKIE_SECURE
SECURE_SSL_REDIRECT = False
SECURE_HSTS_SECONDS = 0

FILE_SCANNER_CLASS = env.str("FILE_SCANNER_CLASS", default="apps.core.scanning.DummyFileScanner")
