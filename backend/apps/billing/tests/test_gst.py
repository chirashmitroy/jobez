from datetime import date
from decimal import Decimal

import pytest

from apps.billing.gst import financial_year, split_gst


def test_same_state_inclusive_split_adds_up():
    split = split_gst(Decimal("499.00"), 18, True, same_state=True)

    assert split.taxable_value == Decimal("422.88")
    assert (split.cgst, split.sgst, split.igst) == (Decimal("38.06"), Decimal("38.06"), Decimal("0.00"))
    assert split.taxable_value + split.cgst + split.sgst == Decimal("499.00")


def test_inter_state_inclusive_uses_igst():
    split = split_gst(Decimal("899.00"), 18, True, same_state=False)

    assert split.igst == Decimal("899.00") - split.taxable_value
    assert split.cgst == split.sgst == Decimal("0.00")


def test_odd_tax_cent_goes_to_sgst():
    split = split_gst(Decimal("1.00"), 18, True, same_state=True)

    assert split.cgst + split.sgst == Decimal("1.00") - split.taxable_value
    assert split.total == Decimal("1.00")


def test_exclusive_prices_add_tax_on_top():
    split = split_gst(Decimal("100.00"), 18, False, same_state=False)

    assert (split.taxable_value, split.igst, split.total) == (
        Decimal("100.00"),
        Decimal("18.00"),
        Decimal("118.00"),
    )


@pytest.mark.parametrize(
    ("day", "expected"),
    [(date(2026, 4, 1), "2026-27"), (date(2027, 3, 31), "2026-27"), (date(2026, 3, 31), "2025-26")],
)
def test_financial_year(day, expected):
    assert financial_year(day) == expected
