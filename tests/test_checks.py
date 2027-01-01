import copy
import json
from datetime import date
from pathlib import Path

from python.invoiceguard.checks import duplicate_reasons, normalize_number, sanity_reasons
from python.invoiceguard.schema import Invoice

CLEAN = json.loads(Path("evals/labels/invoice_015.json").read_text(encoding="utf-8"))
TODAY = date(2026, 12, 13)


def make(mutate=None):
    data = copy.deepcopy(CLEAN)
    if mutate:
        mutate(data)
    return Invoice(**data)


def test_normalize_number():
    assert normalize_number("inv-001 / a") == "INV001A"


def test_clean_invoice_has_no_sanity_problems():
    assert sanity_reasons(make(), today=TODAY) == []


def test_future_date_is_flagged():
    assert sanity_reasons(make(lambda d: d.update(invoice_date="2099-01-01")), today=TODAY)


def test_unreadable_date_is_flagged():
    reasons = sanity_reasons(make(lambda d: d.update(invoice_date="last tuesday")), today=TODAY)
    assert any("not recognised" in r for r in reasons)


def test_same_supplier_and_buyer_is_flagged():
    invoice = make(lambda d: d["buyer"].update(gstin=d["supplier"]["gstin"]))
    assert sanity_reasons(invoice, today=TODAY)


def test_negative_line_value_is_flagged():
    invoice = make(lambda d: d["line_items"][0].update(quantity=-1))
    assert sanity_reasons(invoice, today=TODAY)


def test_negative_discount_is_flagged():
    invoice = make(lambda d: d["line_items"][0].update(discount=-5))
    assert any("negative discount" in r for r in sanity_reasons(invoice, today=TODAY))


def test_negative_cess_is_flagged():
    invoice = make(lambda d: d.update(cess=-10))
    assert any("cess is negative" in r for r in sanity_reasons(invoice, today=TODAY))


def test_duplicate_with_same_number_is_found():
    assert duplicate_reasons(make(), [("old", CLEAN)])


def test_duplicate_ignores_number_formatting():
    other = copy.deepcopy(CLEAN)
    other["invoice_number"] = CLEAN["invoice_number"].lower().replace("-", " ")
    assert duplicate_reasons(make(), [("old", other)])


def test_different_invoice_is_not_a_duplicate():
    other = copy.deepcopy(CLEAN)
    other["supplier"]["gstin"] = "27AAPFU0939F1ZV"
    other["invoice_number"] = "INV-999"
    assert duplicate_reasons(make(), [("old", other)]) == []