import pytest

from python.invoiceguard.merge import merge_pages
from python.invoiceguard.pipeline import review
from python.invoiceguard.schema import Invoice

SUPPLIER = {"name": "Acme Traders", "address": "1 Road", "state": "Maharashtra", "gstin": "27AABCS1429B1ZU"}
BUYER = {"name": "Beta Retail", "address": "2 Lane", "state": "Karnataka", "gstin": "29AABCS1429B1ZQ"}
BLANK = {"name": "", "address": "", "state": "", "gstin": ""}


def page1():
    return Invoice(
        invoice_number="INV-260", invoice_date="2026-03-04",
        supplier=SUPPLIER, buyer=BUYER,
        line_items=[{"description": "Widget", "quantity": 1, "rate": 100, "tax_rate": 18, "amount": 100}],
        taxable_value=0, cgst=0, sgst=0, igst=0, total=0,
    )


def page2():
    return Invoice(
        invoice_number="", invoice_date="", supplier=BLANK, buyer=BLANK,
        line_items=[{"description": "Gadget", "quantity": 1, "rate": 50, "tax_rate": 18, "amount": 50}],
        taxable_value=150, cgst=0, sgst=0, igst=27, total=177,
    )


def test_a_single_page_is_returned_unchanged():
    only = page1()
    assert merge_pages([only]) is only


def test_no_pages_is_an_error():
    with pytest.raises(ValueError):
        merge_pages([])


def test_items_from_both_pages_are_kept_and_totals_come_from_the_last_page():
    merged = merge_pages([page1(), page2()])
    assert [i.description for i in merged.line_items] == ["Widget", "Gadget"]
    assert merged.invoice_number == "INV-260"
    assert merged.supplier.name == "Acme Traders"
    assert (merged.taxable_value, merged.igst, merged.total) == (150, 27, 177)
    assert review(merged)["status"] == "approved"


def test_placeholder_rows_are_dropped():
    second = page2()
    second.line_items.append(
        second.line_items[0].model_copy(update={"description": "", "quantity": 0, "rate": 0, "amount": 0, "tax_rate": 0})
    )
    merged = merge_pages([page1(), second])
    assert [i.description for i in merged.line_items] == ["Widget", "Gadget"]


def test_totals_that_do_not_match_the_merged_items_go_to_review():
    second = page2()
    second.taxable_value = 10
    second.igst = 1.8
    second.total = 11.8
    merged = merge_pages([page1(), second])
    result = review(merged)
    assert result["status"] == "needs_review"
