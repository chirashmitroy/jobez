from django.conf import settings
from django.http import Http404
from django.shortcuts import get_object_or_404
from django.urls import reverse

from apps.billing.models import Coupon, CreditNote, Invoice, LedgerEntry, Payment, Refund, Subscription
from apps.billing.services.ledger import reserve_balance
from apps.billing.services.refunds import approve_refund
from apps.cases.models import Payout
from apps.console import forms
from apps.console.views.base import ROW_LIMIT, ActionView, TableView, cell_link


def refund_cells(refund):
    approve = reverse("admin:console_approve_refund", args=[refund.pk])
    link = cell_link("Approve", approve) if refund.status == Refund.Status.REQUESTED else ""
    return [refund.pk, refund.payment.profile, refund.amount, refund.status, refund.reason, link]


SECTIONS = {
    "subscriptions": (
        ["Profile", "Plan", "Status", "Starts", "Ends"],
        lambda: Subscription.objects.select_related("profile", "plan").order_by("-created_at"),
        lambda item: [item.profile, item.plan.display_name, item.status, item.starts_at, item.ends_at],
    ),
    "payments": (
        ["Profile", "Amount", "Status", "Method", "Captured"],
        lambda: Payment.objects.select_related("profile").order_by("-created_at"),
        lambda item: [item.profile, item.amount, item.status, item.method, item.captured_at],
    ),
    "invoices": (
        ["Number", "Profile", "Total", "Issued"],
        lambda: Invoice.objects.select_related("profile").order_by("-issued_at"),
        lambda item: [item.number, item.profile, item.total, item.issued_at],
    ),
    "credit-notes": (
        ["Number", "Invoice", "Total", "Issued"],
        lambda: CreditNote.objects.select_related("invoice").order_by("-issued_at"),
        lambda item: [item.number, item.invoice.number, item.total, item.issued_at],
    ),
    "refunds": (
        ["Refund", "Profile", "Amount", "Status", "Reason", "Action"],
        lambda: Refund.objects.select_related("payment__profile").order_by("-created_at"),
        refund_cells,
    ),
    "coupons": (
        ["Code", "Kind", "Value", "Used", "Valid until"],
        lambda: Coupon.objects.order_by("-valid_until"),
        lambda item: [item.code, item.kind, item.value, item.redeemed_count, item.valid_until],
    ),
    "payouts": (
        ["Case", "Profile", "Amount", "Status", "Paid"],
        lambda: Payout.objects.select_related("case", "profile").order_by("-created_at"),
        lambda item: [item.case.number, item.profile, item.amount, item.status, item.paid_at],
    ),
    "ledger": (
        ["Kind", "Amount", "Profile", "Reference", "When"],
        lambda: LedgerEntry.objects.select_related("profile").order_by("-created_at"),
        lambda item: [
            item.kind,
            item.amount,
            item.profile,
            f"{item.reference_type}:{item.reference_id}",
            item.created_at,
        ],
    ),
}


class BillingView(TableView):
    page = "billing"
    template_name = "console/billing.html"

    def get(self, request, section):
        if section not in SECTIONS:
            raise Http404
        self.section = section
        self.title = f"Billing: {section.replace('-', ' ')}"
        self.columns = SECTIONS[section][0]
        response = super().get(request)
        response.context_data.update(
            {
                "sections": list(SECTIONS),
                "payouts_paused": settings.PAYOUTS_PAUSED,
                "reserve": reserve_balance(),
            }
        )
        return response

    def rows(self):
        _, queryset, cells = SECTIONS[self.section]
        return [{"cells": cells(item)} for item in queryset()[:ROW_LIMIT]]


class ApproveRefundView(ActionView):
    page = "billing"
    action = "approve_refund"
    title = "Approve refund"
    form_class = forms.ConfirmForm

    def target(self):
        return get_object_or_404(Refund.objects.select_related("payment__profile"), pk=self.kwargs["pk"])

    def describe(self, refund):
        return f"Send a refund of ₹{refund.amount} to {refund.payment.profile} through the payment gateway."

    def perform(self, refund, data):
        approve_refund(refund, self.request.user)

    def done_url(self, refund):
        return reverse("admin:console_billing", args=["refunds"])
