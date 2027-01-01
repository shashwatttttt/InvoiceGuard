import pytest

from python.invoiceguard.merge import merge_pages, split_invoices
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


# ---- several invoices in one file ----

def second_invoice():
    return Invoice(
        invoice_number="INV-261", invoice_date="2026-03-05",
        supplier=SUPPLIER, buyer=BUYER,
        line_items=[{"description": "Sprocket", "quantity": 1, "rate": 200, "tax_rate": 18, "amount": 200}],
        taxable_value=200, cgst=0, sgst=0, igst=36, total=236,
    )


def test_split_of_no_pages_is_empty():
    assert split_invoices([]) == []


def test_split_of_a_single_page_returns_it_unchanged():
    only = page1()
    assert split_invoices([only]) == [only]


def test_a_continuation_page_stays_in_the_same_invoice():
    result = split_invoices([page1(), page2()])
    assert len(result) == 1
    assert result[0].invoice_number == "INV-260"
    assert [i.description for i in result[0].line_items] == ["Widget", "Gadget"]


def test_a_blank_page_follows_the_invoice_before_it():
    blank = Invoice(
        invoice_number="", invoice_date="", supplier=BLANK, buyer=BLANK,
        line_items=[{"description": "Washer", "quantity": 1, "rate": 25, "tax_rate": 18, "amount": 25}],
        taxable_value=0, cgst=0, sgst=0, igst=0, total=0,
    )
    result = split_invoices([page1(), blank, page2()])
    assert len(result) == 1
    assert [i.description for i in result[0].line_items] == ["Widget", "Washer", "Gadget"]


def test_a_different_invoice_number_starts_a_new_invoice():
    result = split_invoices([page1(), page2(), second_invoice()])
    assert [invoice.invoice_number for invoice in result] == ["INV-260", "INV-261"]
    assert [i.description for i in result[0].line_items] == ["Widget", "Gadget"]
    assert [i.description for i in result[1].line_items] == ["Sprocket"]
    assert both_pass(result)


def both_pass(invoices):
    return all(review(invoice)["status"] == "approved" for invoice in invoices)


def test_a_different_supplier_starts_a_new_invoice_even_with_the_same_number():
    second = second_invoice()
    second.invoice_number = "INV-260"
    second.supplier.name = "Other Traders"
    second.supplier.gstin = "29AABCS1429B1ZQ"
    result = split_invoices([page1(), second])
    assert len(result) == 2
    assert [invoice.supplier.name for invoice in result] == ["Acme Traders", "Other Traders"]


def test_punctuation_and_case_in_the_number_do_not_split_an_invoice():
    follow_up = page2()
    follow_up.invoice_number = " inv 260 "
    follow_up.supplier = page1().supplier
    result = split_invoices([page1(), follow_up])
    assert len(result) == 1
    assert [i.description for i in result[0].line_items] == ["Widget", "Gadget"]
