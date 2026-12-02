from decimal import Decimal

from django.conf import settings
from django.db import transaction
from django.db.models import Sum
from django.utils import timezone

from apps.billing.gst import financial_year, money, split_gst
from apps.billing.models import BillingProfile, CreditNote, DocumentSequence, Invoice, Payment
from apps.billing.pdf_tasks import render_document_pdf
from apps.core.audit import append_audit
from apps.core.exceptions import RuleBroken


def allocate_number(kind: str) -> tuple[str, str, int]:
    year = financial_year(timezone.localdate())
    sequence, _ = DocumentSequence.objects.select_for_update().get_or_create(kind=kind, financial_year=year)
    sequence.last_number += 1
    sequence.save(update_fields=["last_number"])
    return f"{kind}/{year}/{sequence.last_number:06d}", year, sequence.last_number


def describe(payment: Payment) -> str:
    if payment.subscription_id:
        plan = payment.subscription.plan
        return f"{plan.display_name} plan, {plan.duration_months} month(s)"
    purchase = payment.purchase
    if purchase.quantity > 1:
        return f"{purchase.get_kind_display()} x {purchase.quantity}"
    return f"{purchase.get_kind_display()} service"


def issue_invoice(payment: Payment) -> Invoice:

    billing = BillingProfile.objects.filter(profile=payment.profile).first()
    if billing is None:
        raise RuleBroken("Add your billing details first.")
    same_state = billing.state_code == settings.COMPANY_STATE_CODE
    split = split_gst(payment.amount, settings.GST_RATE_PERCENT, settings.PRICES_INCLUDE_GST, same_state)
    number, year, sequence = allocate_number("INV")
    invoice = Invoice.objects.create(
        number=number,
        financial_year=year,
        sequence=sequence,
        payment=payment,
        profile=payment.profile,
        buyer_legal_name=billing.legal_name,
        buyer_address=f"{billing.address_line}, {billing.city} {billing.pincode}",
        buyer_state_code=billing.state_code,
        buyer_gstin=billing.gstin,
        supply_type=Invoice.SupplyType.B2B if billing.gstin else Invoice.SupplyType.B2C,
        place_of_supply=billing.state_code,
        lines=[
            {
                "description": describe(payment),
                "sac": settings.SAC_CODE,
                "quantity": 1,
                "taxable_value": str(split.taxable_value),
            }
        ],
        taxable_value=split.taxable_value,
        cgst=split.cgst,
        sgst=split.sgst,
        igst=split.igst,
        total=split.total,
        issued_at=timezone.now(),
    )
    append_audit("billing", None, "invoice.issued", invoice, {"number": number, "total": str(split.total)})
    transaction.on_commit(lambda: render_document_pdf.delay("invoice", invoice.pk))
    return invoice


def credited_so_far(invoice: Invoice) -> Decimal:
    return invoice.credit_notes.aggregate(total=Sum("total"))["total"] or Decimal("0.00")


def issue_credit_note(invoice: Invoice, amount, reason: str, refund=None, staff=None) -> CreditNote:

    invoice = Invoice.objects.select_for_update().get(pk=invoice.pk)
    amount = money(amount)
    if amount <= 0 or credited_so_far(invoice) + amount > invoice.total:
        raise RuleBroken("Credit notes cannot exceed the invoice total.")
    same_state = invoice.buyer_state_code == settings.COMPANY_STATE_CODE
    split = split_gst(amount, settings.GST_RATE_PERCENT, True, same_state)
    number, year, sequence = allocate_number("CN")
    note = CreditNote.objects.create(
        number=number,
        financial_year=year,
        sequence=sequence,
        invoice=invoice,
        reason=reason,
        refund=refund,
        taxable_value=split.taxable_value,
        cgst=split.cgst,
        sgst=split.sgst,
        igst=split.igst,
        total=split.total,
        issued_by=staff,
        issued_at=timezone.now(),
    )
    append_audit("billing", staff, "credit_note.issued", note, {"number": number, "total": str(split.total)})
    transaction.on_commit(lambda: render_document_pdf.delay("credit_note", note.pk))
    return note
