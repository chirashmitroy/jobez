from dataclasses import asdict, dataclass
from datetime import timedelta

from django.db.models import Count
from django.utils import timezone

from apps.billing.models import Payment
from apps.notifications.models import Notification
from apps.trust.models import DeviceSighting

IP_WINDOW_DAYS = 30


@dataclass
class LinkedAccount:
    profile_id: int
    linked_to: int
    reason: str
    count: int

    def as_dict(self) -> dict:
        return asdict(self)


def shared(model_rows, field: str, party_id: int, reason: str) -> list:
    values = model_rows.filter(profile_id=party_id).exclude(**{field: ""}).values_list(field, flat=True)
    matches = (
        model_rows.filter(**{f"{field}__in": list(values)})
        .exclude(profile_id=party_id)
        .values("profile_id")
        .annotate(total=Count("pk"))
    )
    return [LinkedAccount(row["profile_id"], party_id, reason, row["total"]) for row in matches]


def phone_attempts(party_id: int) -> list:
    otp = Notification.objects.filter(template_key="security.otp")
    phones = otp.filter(recipient_id=party_id).values_list("data__phone", flat=True)
    matches = (
        otp.filter(data__phone__in=[phone for phone in phones if phone])
        .exclude(recipient_id=party_id)
        .values("recipient_id")
        .annotate(total=Count("pk"))
    )
    return [
        LinkedAccount(row["recipient_id"], party_id, "Same phone number tried", row["total"])
        for row in matches
    ]


def linked_accounts(parties) -> list:
    since = timezone.now() - timedelta(days=IP_WINDOW_DAYS)
    links = []
    for party in parties:
        links += shared(DeviceSighting.objects.all(), "device_hash", party.pk, "Shared device")
        links += shared(
            DeviceSighting.objects.filter(last_seen__gte=since), "ip_hash", party.pk, "Shared IP (30 days)"
        )
        links += shared(Payment.objects.all(), "payment_fingerprint", party.pk, "Shared payment method")
        links += phone_attempts(party.pk)
    return links


def are_linked(first, second) -> bool:
    return any(link.profile_id == second.pk for link in linked_accounts([first]))
