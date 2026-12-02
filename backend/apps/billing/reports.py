import csv
import io
import zipfile
from datetime import date

from apps.billing.models import CreditNote, Invoice

HEADER = [
    "number",
    "date",
    "buyer_gstin",
    "place_of_supply",
    "taxable_value",
    "cgst",
    "sgst",
    "igst",
    "total",
]


def document_row(document, invoice) -> list:
    return [
        document.number,
        f"{document.issued_at:%Y-%m-%d}",
        invoice.buyer_gstin,
        invoice.place_of_supply,
        document.taxable_value,
        document.cgst,
        document.sgst,
        document.igst,
        document.total,
    ]


def month_rows(year: int, month: int, supply_type: str) -> list:
    invoices = Invoice.objects.filter(issued_at__year=year, issued_at__month=month, supply_type=supply_type)
    notes = CreditNote.objects.filter(
        issued_at__year=year, issued_at__month=month, invoice__supply_type=supply_type
    ).select_related("invoice")
    rows = [document_row(invoice, invoice) for invoice in invoices.order_by("sequence")]
    rows += [document_row(note, note.invoice) for note in notes.order_by("sequence")]
    return rows


def csv_text(rows: list) -> str:
    buffer = io.StringIO()
    writer = csv.writer(buffer)
    writer.writerow(HEADER)
    writer.writerows(rows)
    return buffer.getvalue()


def gst_report_zip(month: date) -> bytes:
    output = io.BytesIO()
    with zipfile.ZipFile(output, "w", zipfile.ZIP_DEFLATED) as archive:
        for supply_type in ("B2B", "B2C"):
            archive.writestr(
                f"{supply_type.lower()}.csv", csv_text(month_rows(month.year, month.month, supply_type))
            )
    return output.getvalue()
