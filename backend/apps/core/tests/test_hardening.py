import os
import subprocess
import sys
from pathlib import Path

import pytest

from apps.core.audit import append_audit
from apps.core.models import AuditEntry
from apps.core.tests.test_settings import PROD_ENV

PROJECT_DIR = Path(__file__).resolve().parents[3]
RESOLVE_SCRIPT = """
import django
django.setup()
from django.urls import Resolver404, resolve
for path in ("/api/auth/dev-login/", "/sandbox/", "/sandbox/checkout/order_1/"):
    try:
        resolve(path)
        print("FOUND", path)
    except Resolver404:
        print("MISSING", path)
"""


def resolve_under_prod():
    environment = {
        "PATH": os.environ.get("PATH", ""),
        **PROD_ENV,
        "DJANGO_SETTINGS_MODULE": "config.settings.prod",
    }
    result = subprocess.run(
        [sys.executable, "-c", RESOLVE_SCRIPT],
        cwd=PROJECT_DIR,
        env=environment,
        capture_output=True,
        text=True,
        check=False,
    )
    return result.stdout


def test_dev_and_sandbox_urls_are_not_registered_in_prod():
    output = resolve_under_prod()

    assert "FOUND" not in output
    assert output.count("MISSING") == 3


@pytest.mark.django_db
def test_schema_is_staff_only_outside_debug(signed_in):
    assert signed_in.get("/api/schema/").status_code == 403


@pytest.mark.django_db
def test_schema_for_staff(client_for, profile):
    profile.account.is_staff = True
    profile.account.save()

    response = client_for(profile).get("/api/schema/")

    assert response.status_code == 200


@pytest.mark.django_db
def test_audit_admin_is_read_only(rf):
    from django.contrib import admin

    from apps.users.models import Account

    entry = append_audit("trust", None, "x")
    request = rf.get("/")
    request.user = Account.objects.create_superuser(email="root@example.com", password="a-long-secret-pass")
    model_admin = admin.site._registry[AuditEntry]

    assert not model_admin.has_add_permission(request)
    assert not model_admin.has_change_permission(request, entry)
    assert not model_admin.has_delete_permission(request, entry)
