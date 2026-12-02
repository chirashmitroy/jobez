from decimal import Decimal

from django.db.models import Q, Sum

from apps.billing.models import LedgerEntry
from apps.core.audit import append_audit

RESERVE_TOPUP = "reserve_topup"


def record_ledger_entry(
    kind, amount, profile, reference_type, reference_id, note="", created_by=None
) -> LedgerEntry:
    entry = LedgerEntry.objects.create(
        kind=kind,
        amount=amount,
        profile=profile,
        reference_type=reference_type,
        reference_id=str(reference_id),
        note=note[:300],
        created_by=created_by,
    )
    append_audit(
        "billing",
        created_by,
        f"ledger.{kind.lower()}",
        entry,
        {"amount": str(amount), "reference": f"{reference_type}:{reference_id}"},
    )
    return entry


def reserve_balance() -> Decimal:
    reserve_kinds = Q(kind__in=["RESERVE", "PAYOUT", "PAYOUT_REVERSAL", "RECOVERY"])
    topups = Q(kind="ADJUSTMENT", reference_type=RESERVE_TOPUP)
    total = LedgerEntry.objects.filter(reserve_kinds | topups).aggregate(total=Sum("amount"))["total"]
    return total or Decimal("0.00")
