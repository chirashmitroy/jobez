import io

import pytest
from django.core.management import call_command
from rest_framework_simplejwt.token_blacklist.models import BlacklistedToken

from apps.core.audit import append_audit
from apps.core.models import AuditEntry
from apps.core.tasks import ping, verify_audit_chain_task
from apps.users.services.tokens import issue_tokens
from apps.users.tests.factories import make_profile


@pytest.mark.django_db
def test_revoke_all_sessions_for_one_profile_and_everyone():
    first = make_profile()
    second = make_profile()
    for profile in (first, second, first):
        issue_tokens(profile.account)
    out = io.StringIO()
    call_command("revoke_all_sessions", "--profile", str(first.pk), stdout=out)
    assert "Revoked 2" in out.getvalue()
    call_command("revoke_all_sessions", stdout=io.StringIO())
    assert BlacklistedToken.objects.count() == 3


@pytest.mark.django_db
def test_verify_audit_chain_task_reports_broken_streams():
    append_audit("ops-test", None, "one", None, {})
    append_audit("ops-test", None, "two", None, {})
    assert verify_audit_chain_task() == {}
    AuditEntry.objects.filter(stream="ops-test", sequence=1).update(action="edited")
    assert verify_audit_chain_task() == {"ops-test": 1}


def test_ping_task_answers():
    assert ping.apply().get() == "pong"
