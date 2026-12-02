import threading
from datetime import timedelta
from decimal import Decimal
from unittest import mock

import pytest
from django.db import connection
from django.utils import timezone
from freezegun import freeze_time

from apps.billing.models import (
    Coupon,
    CreditNote,
    DocumentSequence,
    Invoice,
    LedgerEntry,
    Payment,
    Refund,
    Subscription,
)
from apps.billing.selectors import insured_coverage_on
from apps.billing.services import lifecycle, payments, refunds
from apps.billing.services.documents import allocate_number, issue_credit_note
from apps.billing.services.ledger import reserve_balance
from apps.billing.services.subscriptions import start_purchase, start_subscription
from apps.billing.tests.factories import give_billing_profile, plan_for
from apps.billing.tests.helpers import pay, post_event, refund_processed
from apps.core.exceptions import RuleBroken
from apps.notifications.models import Notification
from apps.trust.models import Flag
from apps.users.tests.factories import make_profile


@pytest.fixture
def buyer(db):
    profile = make_profile(kyc_status="VERIFIED", kyc_verified_at=timezone.now() - timedelta(days=30))
    give_billing_profile(profile)
    return profile


def buy(profile, tier="STANDARD", months=1, coupon_code="", event="evt"):
    subscription, checkout = start_subscription(profile, plan_for(tier, months), coupon_code)
    pay(checkout["order_id"], f"{event}_{subscription.pk}")
    subscription.refresh_from_db()
    return subscription


def payment_of(subscription):
    return Payment.objects.filter(subscription=subscription).order_by("id").first()


@pytest.mark.django_db
def test_capture_books_ledger_invoice_and_pdf(buyer, django_capture_on_commit_callbacks):
    with django_capture_on_commit_callbacks(execute=True):
        subscription = buy(buyer)

    payment = payment_of(subscription)
    invoice = Invoice.objects.get(payment=payment)
    assert payment.status == "CAPTURED"
    assert LedgerEntry.objects.get(kind="PAYMENT").amount == payment.amount
    assert invoice.number.startswith("INV/") and invoice.total == payment.amount
    assert (invoice.supply_type, invoice.cgst > 0, invoice.igst) == ("B2C", True, Decimal("0.00"))
    assert invoice.pdf.read(5) == b"%PDF-"


@pytest.mark.django_db
def test_inter_state_b2b_invoice(db):
    profile = make_profile()
    give_billing_profile(profile, state_code="27", gstin="27AAPFU0939F1ZV")

    subscription = buy(profile)

    invoice = Invoice.objects.get(payment__subscription=subscription)
    assert (invoice.supply_type, invoice.cgst, invoice.igst > 0) == ("B2B", Decimal("0.00"), True)


@pytest.mark.django_db
def test_insured_payment_reserves_share(buyer):
    subscription = buy(buyer, "INSURED")

    reserve = LedgerEntry.objects.get(kind="RESERVE")
    assert reserve.amount == (payment_of(subscription).amount * Decimal("0.15")).quantize(Decimal("0.01"))
    assert reserve_balance() == reserve.amount


@pytest.mark.django_db
def test_billing_profile_required(db):
    with pytest.raises(RuleBroken, match="billing details"):
        start_subscription(make_profile(), plan_for())


@pytest.mark.django_db
def test_abandoned_checkout_expires_after_a_day(buyer):
    subscription, _ = start_subscription(buyer, plan_for())

    with freeze_time(timezone.now() + timedelta(hours=25)):
        lifecycle.expire_abandoned_checkouts()

    subscription.refresh_from_db()
    assert subscription.status == "FAILED"
    assert payment_of(subscription).status == "FAILED"


@pytest.mark.django_db
def test_reconciliation_applies_late_payment_once(buyer):
    subscription, checkout = start_subscription(buyer, plan_for())
    status = {"id": "pay_late", "status": "captured", "fingerprint": ""}

    with freeze_time(timezone.now() + timedelta(minutes=20)):
        with mock.patch("apps.billing.gateways.DummyGateway.payment_status", return_value=status):
            assert payments.reconcile_pending_payments() == 1
            assert payments.reconcile_pending_payments() == 0
    pay(checkout["order_id"], "evt_after", payment_id="pay_late")

    subscription.refresh_from_db()
    assert subscription.status == "ACTIVE"
    assert Payment.objects.filter(subscription=subscription).count() == 1
    assert LedgerEntry.objects.filter(kind="PAYMENT").count() == 1


@pytest.mark.django_db
def test_duplicate_payment_is_refunded_with_credit_note(buyer):
    subscription, checkout = start_subscription(buyer, plan_for())
    pay(checkout["order_id"], "evt_first", payment_id="pay_one")

    pay(checkout["order_id"], "evt_second", payment_id="pay_two")
    duplicate = Payment.objects.get(gateway_payment_id="pay_two")
    refund = Refund.objects.get(payment=duplicate)
    refund_processed(refund.gateway_refund_id, "evt_refund")

    refund.refresh_from_db()
    duplicate.refresh_from_db()
    assert refund.status == "PROCESSED" and refund.amount == duplicate.amount
    assert duplicate.status == "REFUNDED"
    assert CreditNote.objects.get(refund=refund).total == duplicate.amount
    assert Notification.objects.filter(template_key="billing.duplicate_refund").exists()
    subscription.refresh_from_db()
    assert subscription.status == "ACTIVE"


@pytest.mark.django_db
def test_upgrade_starts_now_with_credit_and_cancels_old(buyer):
    old = buy(buyer, "STANDARD", 6, event="old")
    with freeze_time(timezone.now() + timedelta(days=30)):
        new, checkout = start_subscription(buyer, plan_for("INSURED_PLUS", 6))
        pay(checkout["order_id"], "evt_upgrade")

    old.refresh_from_db()
    new.refresh_from_db()
    assert new.upgrade_credit > 0
    assert payment_of(new).amount == plan_for("INSURED_PLUS", 6).price - new.upgrade_credit
    assert (old.status, old.cancel_reason) == ("CANCELLED", "UPGRADED")
    assert new.starts_at < old.ends_at
    note = CreditNote.objects.get(invoice__payment__subscription=old)
    assert note.total == new.upgrade_credit


@pytest.mark.django_db
def test_downgrade_starts_when_current_ends(buyer):
    current = buy(buyer, "INSURED", 1, event="cur")

    lower = buy(buyer, "STANDARD", 1, event="low")

    assert lower.starts_at == current.ends_at


@pytest.mark.django_db
def test_cancel_records_intent_and_stops_reminders(buyer):
    subscription = buy(buyer)
    lifecycle.cancel_subscription(subscription, buyer)

    with freeze_time(subscription.ends_at - timedelta(days=3)):
        assert lifecycle.send_renewal_reminders() == 0

    subscription.refresh_from_db()
    assert subscription.status == "ACTIVE"
    assert subscription.cancel_requested_at is not None


@pytest.mark.django_db
def test_renewal_reminders_once_per_milestone(buyer):
    subscription = buy(buyer)

    with freeze_time(timezone.localtime(subscription.ends_at) - timedelta(days=7)):
        assert lifecycle.send_renewal_reminders() == 1
        assert lifecycle.send_renewal_reminders() == 0


@pytest.mark.django_db
def test_cooling_off_refund_full_when_unused(buyer, client_for):
    subscription = buy(buyer)
    payment = payment_of(subscription)

    response = client_for(buyer).post("/api/billing/refunds/", {"payment_id": payment.pk}, format="json")
    refund = Refund.objects.get()
    refunds.approve_refund(refund, None)
    refund.refresh_from_db()
    refund_processed(refund.gateway_refund_id, "evt_cool")

    subscription.refresh_from_db()
    assert response.status_code == 201
    assert refund.amount == payment.amount
    assert (subscription.status, subscription.cancel_reason) == ("CANCELLED", "REFUNDED")
    assert LedgerEntry.objects.get(kind="REFUND").amount == -payment.amount


@pytest.mark.django_db
def test_cooling_off_refused_after_marketplace_use(buyer):
    from apps.market.tests.factories import make_project

    subscription = buy(buyer)
    make_project(buyer)

    with pytest.raises(RuleBroken, match="cooling-off"):
        refunds.request_cooling_off_refund(buyer, payment_of(subscription))


@pytest.mark.django_db
def test_refund_after_cooling_off_rules(buyer):
    monthly = buy(buyer, "STANDARD", 1, event="m")
    half_year = buy(buyer, "INSURED", 6, event="h")

    with freeze_time(timezone.now() + timedelta(days=10)):
        assert refunds.allowed_refund(payment_of(monthly)) == 0
        allowed = refunds.allowed_refund(payment_of(half_year))
        with pytest.raises(RuleBroken):
            refunds.finance_refund(payment_of(monthly), Decimal("100"), "asked nicely", None)
        override = refunds.finance_refund(
            payment_of(monthly), Decimal("100"), "Service outage goodwill", None, True
        )

    per_month = payment_of(half_year).amount / 6
    assert 0 < allowed <= per_month * 6 * Decimal("0.9")
    assert override.amount == Decimal("100")


@pytest.mark.django_db
def test_credit_notes_never_exceed_invoice(buyer):
    invoice = Invoice.objects.get(payment__subscription=buy(buyer))
    issue_credit_note(invoice, invoice.total - Decimal("10"), "GOODWILL")

    with pytest.raises(RuleBroken, match="cannot exceed"):
        issue_credit_note(invoice, Decimal("10.01"), "GOODWILL")


@pytest.mark.django_db(transaction=True)
def test_invoice_numbers_are_unique_under_concurrency():
    from django.db import transaction

    numbers = []
    errors = []

    def allocate():
        try:
            with transaction.atomic():
                numbers.append(allocate_number("INV")[2])
        except Exception as error:
            errors.append(error)
        finally:
            connection.close()

    threads = [threading.Thread(target=allocate) for _ in range(8)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()

    assert not errors
    assert sorted(numbers) == list(range(1, 9))
    assert DocumentSequence.objects.get(kind="INV").last_number == 8


@pytest.mark.django_db
def test_grace_period_is_read_only(buyer, client_for):
    subscription = buy(buyer)

    with freeze_time(subscription.ends_at + timedelta(days=1)):
        client = client_for(buyer)
        reading = client.get("/api/projects/")
        posting = client.post("/api/projects/", {}, format="json")
    with freeze_time(subscription.ends_at + timedelta(days=4)):
        after_grace = client_for(buyer).get("/api/projects/")

    assert reading.status_code == 200
    assert posting.status_code == 403
    assert after_grace.status_code == 403


@pytest.mark.django_db
def test_insured_coverage_window_and_kyc(buyer):
    subscription = buy(buyer, "INSURED")
    inside = timezone.localdate()

    assert insured_coverage_on(buyer, inside)
    assert not insured_coverage_on(buyer, (subscription.ends_at + timedelta(days=2)).date())
    buyer.kyc_status = "FAILED"
    buyer.save()
    assert not insured_coverage_on(buyer, inside)


@pytest.mark.django_db
def test_chargeback_and_reversal(buyer, django_capture_on_commit_callbacks):
    subscription = buy(buyer)
    payment = payment_of(subscription)

    with django_capture_on_commit_callbacks(execute=True):
        post_event(
            {"event_id": "cb1", "event": "payment.dispute.lost", "payment_id": payment.gateway_payment_id}
        )
    subscription.refresh_from_db()
    assert (subscription.status, Payment.objects.get(pk=payment.pk).status) == ("CANCELLED", "CHARGEBACK")
    assert Flag.objects.filter(profile=buyer, kind="CHARGEBACK").exists()

    post_event({"event_id": "cb2", "event": "payment.dispute.won", "payment_id": payment.gateway_payment_id})
    subscription.refresh_from_db()
    assert subscription.status == "ACTIVE"
    assert LedgerEntry.objects.filter(kind__in=["CHARGEBACK", "CHARGEBACK_REVERSAL"]).count() == 2


@pytest.mark.django_db
def test_ban_cancels_subscription(buyer, django_capture_on_commit_callbacks):
    from apps.core.signals import profile_banned

    subscription = buy(buyer)
    with django_capture_on_commit_callbacks(execute=True):
        profile_banned.send(sender=None, profile=buyer)

    subscription.refresh_from_db()
    assert (subscription.status, subscription.cancel_reason) == ("CANCELLED", "BANNED")


@pytest.mark.django_db
def test_price_change_does_not_touch_open_checkout(buyer):
    plan = plan_for()
    subscription, checkout = start_subscription(buyer, plan)
    plan.price = Decimal("999.00")
    plan.save()

    pay(checkout["order_id"], "evt_price")

    assert payment_of(subscription).amount == Decimal("499.00")


@pytest.mark.django_db
def test_goodwill_extension_is_capped(buyer):
    subscription = buy(buyer)
    old_end = subscription.ends_at

    lifecycle.extend_plan(subscription, 10, "Outage compensation", None)
    with pytest.raises(RuleBroken):
        lifecycle.extend_plan(subscription, 31, "Too long", None)

    subscription.refresh_from_db()
    assert subscription.ends_at == old_end + timedelta(days=10)


@pytest.mark.django_db
def test_inconclusive_verification_refunds_half(buyer, django_capture_on_commit_callbacks):
    from apps.verification.models import Credential, VerificationCase
    from apps.verification.services.cases import decide_case

    credential = Credential.objects.create(
        profile=buyer, kind="DEGREE", title="B.E.", issuer="GTU", year=2018, reference_contact="r@x.in"
    )
    case = VerificationCase.objects.create(
        credential=credential, method="MANUAL", status="AWAITING_PAYMENT", funding="PURCHASE"
    )
    purchase, checkout = start_purchase(buyer, "VERIFICATION", Decimal("999.00"), case.pk)
    case.purchase = purchase
    case.save()
    with django_capture_on_commit_callbacks(execute=True):
        pay(checkout["order_id"], "evt_ver")
    case.refresh_from_db()

    decide_case(case, "INCONCLUSIVE", "Issuer did not respond", None)
    refund = Refund.objects.get()
    refund_processed(refund.gateway_refund_id, "evt_ver_refund")

    assert refund.amount == Decimal("499.50")
    assert CreditNote.objects.get().total == Decimal("499.50")


@pytest.mark.django_db
def test_coupon_checks_and_redemption_on_capture(buyer, client_for):
    now = timezone.now()
    Coupon.objects.create(
        code="DIWALI20",
        kind="PERCENT",
        value=20,
        max_discount=200,
        valid_from=now - timedelta(days=1),
        valid_until=now + timedelta(days=1),
        max_redemptions=10,
    )
    client = client_for(buyer)

    preview = client.post(
        "/api/billing/coupons/check/", {"code": "diwali20", "plan_id": plan_for().pk}, format="json"
    )
    subscription, checkout = start_subscription(buyer, plan_for(), "DIWALI20")
    assert Coupon.objects.get().redeemed_count == 0
    pay(checkout["order_id"], "evt_coupon")

    assert preview.json()["discount"] == "99.80"
    assert payment_of(subscription).amount == Decimal("399.20")
    assert Coupon.objects.get().redeemed_count == 1
    with pytest.raises(RuleBroken, match="already used"):
        start_subscription(buyer, plan_for(), "DIWALI20")


@pytest.mark.django_db
def test_gst_report_zip(buyer):
    import io
    import zipfile

    from apps.billing.reports import gst_report_zip

    buy(buyer)
    archive = zipfile.ZipFile(io.BytesIO(gst_report_zip(timezone.localdate().replace(day=1))))

    assert sorted(archive.namelist()) == ["b2b.csv", "b2c.csv"]
    assert "INV/" in archive.read("b2c.csv").decode()


@pytest.mark.django_db
def test_invoice_pdf_download_is_owner_only(buyer, client_for, django_capture_on_commit_callbacks):
    with django_capture_on_commit_callbacks(execute=True):
        invoice = Invoice.objects.get(payment__subscription=buy(buyer))

    own = client_for(buyer).get(f"/api/billing/invoices/{invoice.pk}/pdf/")
    other = client_for(make_profile()).get(f"/api/billing/invoices/{invoice.pk}/pdf/")

    assert own.status_code == 200
    assert other.status_code == 404


@pytest.mark.django_db
def test_checkout_verify_signature(signed_in, settings):
    import hashlib
    import hmac

    good = hmac.new(settings.SANDBOX_KEY_SECRET.encode(), b"order_1|pay_1", hashlib.sha256).hexdigest()

    ok = signed_in.post(
        "/api/billing/checkout/verify/",
        {"razorpay_order_id": "order_1", "razorpay_payment_id": "pay_1", "razorpay_signature": good},
        format="json",
    )
    bad = signed_in.post(
        "/api/billing/checkout/verify/",
        {"razorpay_order_id": "order_1", "razorpay_payment_id": "pay_1", "razorpay_signature": "x"},
        format="json",
    )

    assert ok.json() == {"status": "processing"}
    assert bad.status_code == 400
    assert not Subscription.objects.exists()
