from django.conf import settings
from django.core.files.base import ContentFile
from django.template.loader import render_to_string
from weasyprint import HTML

from apps.billing.models import CreditNote, Invoice

DOCUMENT_MODELS = {"invoice": Invoice, "credit_note": CreditNote}


def company() -> dict:
    return {
        "name": settings.COMPANY_LEGAL_NAME,
        "gstin": settings.COMPANY_GSTIN,
        "state_code": settings.COMPANY_STATE_CODE,
        "address": settings.COMPANY_ADDRESS,
    }


def render_document(kind: str, document_id: int) -> None:
    document = DOCUMENT_MODELS[kind].objects.filter(pk=document_id).first()
    if document is None or document.pdf:
        return
    invoice = document if kind == "invoice" else document.invoice
    html = render_to_string(
        "billing/tax_document.html",
        {"document": document, "invoice": invoice, "kind": kind, "company": company()},
    )
    document.pdf.save(f"{kind}.pdf", ContentFile(HTML(string=html).write_pdf()), save=True)
