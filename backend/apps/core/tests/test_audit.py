import pytest
from django.core.management import call_command
from django.core.management.base import CommandError

from apps.core.audit import GENESIS_HASH, append_audit, verify_chain
from apps.core.models import AuditChainHead, AuditEntry
from apps.users.models import Account


@pytest.fixture
def account(db):
    return Account.objects.create_user(email="actor@example.com")


@pytest.mark.django_db
def test_entries_are_chained(account):
    first = append_audit("billing", account, "subscription.activated", account, {"amount": "499.00"})
    second = append_audit("billing", None, "purchase.paid", None, {"id": 7})

    assert first.sequence == 1
    assert first.prev_hash == GENESIS_HASH
    assert second.sequence == 2
    assert second.prev_hash == first.hash
    assert first.target_type == "users.account"
    assert AuditChainHead.objects.get(stream="billing").last_hash == second.hash
    assert verify_chain("billing") is None


@pytest.mark.django_db
def test_streams_are_independent(account):
    append_audit("billing", account, "a")
    entry = append_audit("trust", account, "b")

    assert entry.sequence == 1


@pytest.mark.django_db
def test_decimal_data_is_stored_as_text(account):
    from decimal import Decimal

    entry = append_audit("billing", account, "paid", None, {"amount": Decimal("10.50")})
    entry.refresh_from_db()

    assert entry.data == {"amount": "10.50"}
    assert verify_chain("billing") is None


@pytest.mark.django_db
def test_tampered_data_is_detected(account):
    append_audit("trust", account, "strike.issued", None, {"level": "WARNING"})
    append_audit("trust", account, "strike.issued", None, {"level": "BAN"})
    AuditEntry.objects.filter(stream="trust", sequence=1).update(data={"level": "NONE"})

    assert verify_chain("trust") == 1


@pytest.mark.django_db
def test_deleted_entry_is_detected(account):
    for index in range(3):
        append_audit("trust", account, f"action-{index}")
    AuditEntry.objects.filter(stream="trust", sequence=2).delete()

    assert verify_chain("trust") == 3


@pytest.mark.django_db
def test_deleted_last_entry_is_detected(account):
    append_audit("trust", account, "one")
    append_audit("trust", account, "two")
    AuditEntry.objects.filter(stream="trust", sequence=2).delete()

    assert verify_chain("trust") == 2


@pytest.mark.django_db
def test_verify_command_reports_broken_chain(account):
    append_audit("billing", account, "ok")
    append_audit("trust", account, "x")
    AuditEntry.objects.filter(stream="trust").update(action="y")

    with pytest.raises(CommandError, match="trust"):
        call_command("verify_audit_chain")


@pytest.mark.django_db
def test_verify_command_passes_for_clean_chain(account, capsys):
    append_audit("billing", account, "ok")

    call_command("verify_audit_chain", "--stream", "billing")

    assert "billing: ok" in capsys.readouterr().out
