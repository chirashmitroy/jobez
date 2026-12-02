from dataclasses import dataclass
from decimal import ROUND_HALF_UP, Decimal

CENT = Decimal("0.01")


@dataclass
class GstSplit:
    taxable_value: Decimal
    cgst: Decimal
    sgst: Decimal
    igst: Decimal
    total: Decimal


def money(value) -> Decimal:
    return Decimal(value).quantize(CENT, rounding=ROUND_HALF_UP)


def split_gst(amount, rate_percent, prices_include_gst: bool, same_state: bool) -> GstSplit:
    amount = money(amount)
    rate = Decimal(rate_percent) / 100
    if prices_include_gst:
        taxable = money(amount / (1 + rate))
        tax = amount - taxable
    else:
        taxable = amount
        tax = money(amount * rate)
    if same_state:
        cgst = money(tax / 2)
        return GstSplit(taxable, cgst, tax - cgst, Decimal("0.00"), taxable + tax)
    return GstSplit(taxable, Decimal("0.00"), Decimal("0.00"), tax, taxable + tax)


def financial_year(day) -> str:
    start = day.year if day.month >= 4 else day.year - 1
    return f"{start}-{str(start + 1)[2:]}"
