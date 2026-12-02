import time
from datetime import timedelta

import pytest
from axes.models import AccessAttempt
from django.conf import settings
from django.contrib.auth.models import Group
from django.test import Client
from django.urls import reverse
from django.utils import timezone
from django_otp import DEVICE_ID_SESSION_KEY
from django_otp.oath import totp
from django_otp.plugins.otp_totp.models import TOTPDevice

from apps.cases.models import CaseAccess, CybercellAgency
from apps.cases.services import cybercell
from apps.cases.tests.factories import engagement
from apps.cases.tests.test_disputes import open_dispute
from apps.console.middleware import LAST_SEEN, STARTED
from apps.console.roles import ALL_ROLES
from apps.privacy.models import PersonalDataAccess
from apps.users.models import Account
from conftest import make_member

AGENCY_NETWORK = "127.0.0.0/8"


def staff_account(role, email=None):
    account = Account.objects.create_user(
        email=email or f"{role.lower()}@staff.example.com", password="pw-123456789"
    )
    account.is_staff = True
    account.save()
    account.groups.add(Group.objects.get_or_create(name=role)[0])
    return account


def verified_client(account):
    client = Client()
    client.force_login(account)
    device = TOTPDevice.objects.create(user=account, name="console", confirmed=True)
    session = client.session
    session[DEVICE_ID_SESSION_KEY] = device.persistent_id
    session.save()
    return client


@pytest.fixture
def world(client_for, django_capture_on_commit_callbacks):
    client, neha, application = engagement()
    case = open_dispute(client_for, neha, application, django_capture_on_commit_callbacks)
    agency = CybercellAgency.objects.create(
        name="Gujarat Cyber",
        state="Gujarat",
        contact_email="c@example.gov.in",
        allowed_networks=[AGENCY_NETWORK],
    )
    investigator = staff_account("INVESTIGATOR", "lead-investigator@staff.example.com")
    with django_capture_on_commit_callbacks(execute=True):
        cybercell.refer_case(case, agency, investigator)
    return {"case": case, "profile": client, "agency": agency}


def account_for(role, world):
    if role != "CYBERCELL":
        return staff_account(role)
    account = make_member(first_name="Officer").account
    cybercell.add_officer(account, world["agency"], timezone.now() + timedelta(days=30), None)
    return account


PAGES = [
    ("console_dashboard", [], "dashboard"),
    ("console_profiles", [], "profiles"),
    ("console_profile_360", ["profile"], "profile_360"),
    ("console_profile_summary", ["profile"], "profile_summary"),
    ("console_restrict", ["profile"], "restrict"),
    ("console_extend_plan", ["profile"], "extend_plan"),
    ("console_moderation", [], "moderation"),
    ("console_verification", [], "verification"),
    ("console_cases", [], "cases"),
    ("console_case", ["case"], "cases"),
    ("console_case_decide", ["case"], "decide"),
    ("console_case_approve", ["case"], "approve"),
    ("console_case_note", ["case"], "note"),
    ("console_billing", ["payments"], "billing"),
    ("console_notifications", [], "notifications"),
    ("console_broadcasts", [], "notifications"),
    ("console_privacy", ["requests"], "privacy"),
    ("console_privacy", ["access"], "privacy"),
    ("console_config", [], "config"),
    ("console_audit", [], "audit"),
]
ALLOWED = {
    "dashboard": {
        "MODERATOR",
        "VERIFIER",
        "FINANCE",
        "INVESTIGATOR",
        "CLAIMS_APPROVER",
        "PRIVACY_OFFICER",
        "SUPPORT",
    },
    "profiles": {"MODERATOR", "SUPPORT", "INVESTIGATOR"},
    "profile_360": {"MODERATOR", "INVESTIGATOR", "PRIVACY_OFFICER"},
    "profile_summary": {"SUPPORT"},
    "restrict": {"MODERATOR"},
    "extend_plan": {"FINANCE"},
    "moderation": {"MODERATOR"},
    "verification": {"VERIFIER"},
    "cases": {"INVESTIGATOR", "CLAIMS_APPROVER", "CYBERCELL"},
    "decide": {"INVESTIGATOR"},
    "approve": {"CLAIMS_APPROVER"},
    "note": {"INVESTIGATOR", "CYBERCELL"},
    "billing": {"FINANCE"},
    "notifications": {"SUPPORT"},
    "privacy": {"PRIVACY_OFFICER"},
    "config": set(),
    "audit": {"PRIVACY_OFFICER"},
}


def resolve_args(args, world):
    return [world[arg].pk if arg in world else arg for arg in args]


@pytest.mark.django_db
@pytest.mark.parametrize("role", ALL_ROLES)
def test_role_by_url_matrix(role, world):
    client = verified_client(account_for(role, world))
    for name, args, key in PAGES:
        response = client.get(reverse(f"admin:{name}", args=resolve_args(args, world)))
        allowed = role in ALLOWED[key] or (role == "SUPERADMIN")
        if role == "CYBERCELL" and key == "dashboard":
            assert response.status_code == 302, name
            continue
        assert response.status_code == (200 if allowed else 403), (name, args, response.status_code)


@pytest.mark.django_db
def test_two_factor_enrolment_is_forced():
    account = staff_account("SUPPORT")
    client = Client()
    client.force_login(account)
    dashboard = reverse("admin:console_dashboard")
    response = client.get(dashboard, follow=True)
    assert response.redirect_chain[-1][0].endswith("console/2fa/")
    device = TOTPDevice.objects.get(user=account, confirmed=False)
    assert client.post(reverse("admin:console_two_factor"), {"token": "000000"}).status_code == 200
    device.refresh_from_db()
    assert device.throttling_failure_count == 1
    assert AccessAttempt.objects.filter(username=account.email, failures_since_start=1).exists()
    device.throttle_reset()
    token = f"{totp(device.bin_key, step=device.step, t0=device.t0, digits=device.digits):06d}"
    assert client.post(reverse("admin:console_two_factor"), {"token": token}).status_code == 302
    assert client.get(dashboard).status_code == 200


@pytest.mark.django_db
@pytest.mark.parametrize(("started_ago", "seen_ago"), [(60, 31 * 60), (9 * 3600, 60)])
def test_idle_and_absolute_timeouts(started_ago, seen_ago):
    client = verified_client(staff_account("SUPPORT"))
    dashboard = reverse("admin:console_dashboard")
    assert client.get(dashboard).status_code == 200
    session = client.session
    session[STARTED] = time.time() - started_ago
    session[LAST_SEEN] = time.time() - seen_ago
    session.save()
    response = client.get(dashboard)
    assert response.status_code == 302 and response.url.endswith("login/")
    assert "_auth_user_id" not in client.session


@pytest.mark.django_db
def test_profile_360_needs_reason_outside_case_and_logs_access(world):
    client = verified_client(staff_account("MODERATOR"))
    profile = world["profile"]
    url = reverse("admin:console_profile_360", args=[profile.pk])
    assert b"reason_code" in client.get(url).content
    assert not PersonalDataAccess.objects.exists()
    response = client.post(url, {"reason_code": "SUPPORT_TICKET", "reason_text": "Ticket 4411"})
    assert response.status_code == 200 and profile.account.email.encode() in response.content
    access = PersonalDataAccess.objects.get()
    assert (access.reason_code, access.case, access.page) == ("SUPPORT_TICKET", None, "profile_360")

    investigator = verified_client(Account.objects.get(email="lead-investigator@staff.example.com"))
    case = world["case"]
    assert investigator.get(f"{url}?case={case.pk}").status_code == 200
    assert PersonalDataAccess.objects.filter(case=case, page="profile_360").exists()


@pytest.mark.django_db
def test_every_case_view_writes_case_access(world):
    case = world["case"]
    client = verified_client(Account.objects.get(email="lead-investigator@staff.example.com"))
    assert client.get(reverse("admin:console_case", args=[case.pk])).status_code == 200
    pack = client.get(reverse("admin:console_case_pack", args=[case.pk]))
    assert pack.status_code == 200
    actions = list(CaseAccess.objects.filter(case=case).values_list("action", flat=True))
    assert actions == ["VIEW", "EXPORT"]


@pytest.mark.django_db
def test_officer_scope_and_network(world, client_for, django_capture_on_commit_callbacks):
    officer = account_for("CYBERCELL", world)
    client = verified_client(officer)
    client_b, neha_b, application_b = engagement()
    other = open_dispute(client_for, neha_b, application_b, django_capture_on_commit_callbacks)
    assert client.get(reverse("admin:console_case", args=[world["case"].pk])).status_code == 200
    assert client.get(reverse("admin:console_case", args=[other.pk])).status_code == 404
    assert client.get(reverse("admin:console_case_decide", args=[world["case"].pk])).status_code == 403

    CybercellAgency.objects.filter(pk=world["agency"].pk).update(allowed_networks=["10.9.0.0/16"])
    response = client.get(reverse("admin:console_cases"))
    assert response.status_code == 302 and response.url.endswith("login/")


@pytest.mark.django_db
def test_console_action_calls_service_with_confirmation(world, django_capture_on_commit_callbacks):
    case = world["case"]
    client = verified_client(Account.objects.get(email="lead-investigator@staff.example.com"))
    url = reverse("admin:console_case_decide", args=[case.pk])
    assert b"Record the decision" in client.get(url).content
    with django_capture_on_commit_callbacks(execute=True):
        response = client.post(
            url, {"outcome": "FAVOUR_COMPLAINANT", "reason": "Work delivered, payment owed."}
        )
    assert response.status_code == 302
    case.refresh_from_db()
    assert (case.status, case.decided_by.email) == ("DECIDED", "lead-investigator@staff.example.com")
    refused = client.post(url, {"outcome": "FAVOUR_COMPLAINANT", "reason": "Again"})
    assert b"already decided" in refused.content


@pytest.mark.django_db
def test_unverified_staff_cannot_reach_console_pages():
    account = staff_account("SUPERADMIN")
    client = Client()
    client.force_login(account)
    for name in ("admin:console_config", "admin:console_audit"):
        response = client.get(reverse(name))
        assert response.status_code == 302 and settings.ADMIN_URL in response.url
