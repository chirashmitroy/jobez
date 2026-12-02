from datetime import timedelta

from django.contrib.auth.models import Group
from django.utils import timezone

from apps.interactions.tests.factories import make_application
from apps.market.tests.factories import make_project
from conftest import make_member

SUMMARY = (
    "The client stopped replying after I delivered the showroom carpentry on time and has not paid the "
    "final 70 percent that was agreed in the project terms."
)


def engagement(status="ACCEPTED"):
    client = make_member(first_name="Kiran", last_name="Client")
    provider = make_member(first_name="Neha", last_name="Kapadia")
    project = make_project(client, payment_amount="250000")
    application = make_application(
        project, provider, status=status, decided_at=timezone.now() - timedelta(days=5)
    )
    return client, provider, application


def make_investigator(first_name="Ivy"):
    staff = make_member(first_name=first_name).account
    staff.is_staff = True
    staff.save()
    group, _ = Group.objects.get_or_create(name="INVESTIGATOR")
    staff.groups.add(group)
    return staff


def dispute_payload(application, **overrides):
    payload = {
        "kind": "DISPUTE",
        "category": "NON_PAYMENT",
        "incident_date": str(timezone.localdate() - timedelta(days=2)),
        "amount_involved": "175000.00",
        "summary": SUMMARY,
        "application_id": application.pk,
    }
    payload.update(overrides)
    return payload
