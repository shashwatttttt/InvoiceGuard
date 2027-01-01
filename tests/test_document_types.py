import copy
import json
import xml.etree.ElementTree as ET
from datetime import date
from pathlib import Path

import pytest
from pydantic import ValidationError

from python.invoiceguard.checks import duplicate_reasons, sanity_reasons
from python.invoiceguard.export import to_csv, to_tally_xml
from python.invoiceguard.merge import merge_pages
from python.invoiceguard.models import build_prompt
from python.invoiceguard.pipeline import review
from python.invoiceguard.schema import Invoice

CLEAN = json.loads(Path("evals/labels/invoice_015.json").read_text(encoding="utf-8"))
TODAY = date(2026, 12, 13)

GSTIN_MH = "27AABCS1429B1ZU"
GSTIN_KA = "29AABCS1429B1ZQ"

MIXED = {
    "invoice_number": "INV-300",
    "invoice_date": "2026-03-04",
    "supplier": {"name": "Acme Traders", "address": "1 Road", "state": "Maharashtra", "gstin": GSTIN_MH},
    "buyer": {"name": "Beta Retail", "address": "2 Lane", "state": "Karnataka", "gstin": GSTIN_KA},
    "line_items": [
        {"description": "Widget", "quantity": 1, "rate": 100.0, "tax_rate": 18, "amount": 100.0},
        {"description": "Book", "quantity": 1, "rate": 50.0, "tax_rate": 0, "amount": 50.0, "tax_treatment": "exempt"},
    ],
    "taxable_value": 150.0,
    "cgst": 0.0,
    "sgst": 0.0,
    "igst": 18.0,
    "total": 168.0,
}


def clean(**changes):
    data = copy.deepcopy(CLEAN)
    data.update(changes)
    return data


def credit_note(**changes):
    data = clean(
        document_type="credit_note",
        original_invoice_number="INV-001",
        original_invoice_date="2026-08-01",
    )
    data.update(changes)
    return data


# ---- schema ----

def test_document_fields_default_for_older_data():
    invoice = Invoice(**CLEAN)
    assert invoice.document_type == "invoice"
    assert invoice.original_invoice_number == "" and invoice.original_invoice_date == ""
    assert all(item.tax_treatment == "taxable" for item in invoice.line_items)


def test_document_type_and_treatment_aliases_are_normalised():
    assert Invoice(**clean(document_type="Tax Invoice")).document_type == "invoice"
    assert Invoice(**clean(document_type="Credit Note")).document_type == "credit_note"
    assert Invoice(**clean(document_type="debit-note")).document_type == "debit_note"
    data = copy.deepcopy(MIXED)
    data["line_items"][1]["tax_treatment"] = "Non-GST"
    assert Invoice(**data).line_items[1].tax_treatment == "non_gst"
    data["line_items"][1]["tax_treatment"] = "Nil Rated"
    assert Invoice(**data).line_items[1].tax_treatment == "nil_rated"
    data["line_items"][1]["tax_treatment"] = ""
    assert Invoice(**data).line_items[1].tax_treatment == "taxable"


def test_unknown_document_type_or_treatment_is_rejected():
    with pytest.raises(ValidationError):
        Invoice(**clean(document_type="proforma"))
    data = copy.deepcopy(MIXED)
    data["line_items"][1]["tax_treatment"] = "special"
    with pytest.raises(ValidationError):
        Invoice(**data)


def test_schema_exposes_new_fields_to_the_model_prompt():
    schema = json.dumps(Invoice.model_json_schema())
    assert "credit_note" in schema and "tax_treatment" in schema and "non_gst" in schema
    prompt = build_prompt(Invoice.model_json_schema(), False)
    assert "credit_note" in prompt and "tax_treatment" in prompt and "original invoice" in prompt


# ---- sanity checks ----

def test_credit_note_without_original_reference_is_flagged():
    note = Invoice(**credit_note(original_invoice_number=""))
    reasons = sanity_reasons(note, today=TODAY)
    assert any("credit note does not reference an original invoice number" in r for r in reasons)
    assert any("invoice" in r for r in reasons)
    good = Invoice(**credit_note())
    assert sanity_reasons(good, today=TODAY) == []


def test_credit_note_with_bad_original_date_is_flagged():
    note = Invoice(**credit_note(original_invoice_date="last tuesday"))
    assert any("original invoice date not recognised" in r for r in sanity_reasons(note, today=TODAY))
    future = Invoice(**credit_note(original_invoice_date="2099-01-01"))
    assert any("original invoice date is in the future" in r for r in sanity_reasons(future, today=TODAY))


def test_a_debit_note_without_reference_is_flagged_as_a_debit_note():
    note = Invoice(**clean(document_type="debit_note"))
    reasons = sanity_reasons(note, today=TODAY)
    assert any("debit note does not reference" in r for r in reasons)


def test_exempt_and_non_gst_lines_with_zero_tax_are_happy():
    assert sanity_reasons(Invoice(**MIXED), today=TODAY) == []
    data = copy.deepcopy(MIXED)
    data["line_items"][1]["tax_treatment"] = "non_gst"
    assert sanity_reasons(Invoice(**data), today=TODAY) == []
    data["line_items"][1]["tax_treatment"] = "nil_rated"
    assert sanity_reasons(Invoice(**data), today=TODAY) == []


def test_exempt_or_non_gst_line_with_tax_is_flagged():
    for treatment in ("exempt", "non_gst"):
        data = copy.deepcopy(MIXED)
        data["line_items"][1].update(tax_treatment=treatment, tax_rate=12)
        reasons = sanity_reasons(Invoice(**data), today=TODAY)
        assert any(f"marked {treatment.replace('_', ' ')}" in r for r in reasons)


# ---- full review ----

def test_credit_note_with_reference_is_approved():
    result = review(Invoice(**credit_note()))
    assert result["status"] == "approved", result["reasons"]
    assert result["invoice"]["document_type"] == "credit_note"
    assert result["invoice"]["original_invoice_number"] == "INV-001"


def test_credit_note_without_reference_needs_review():
    result = review(Invoice(**credit_note(original_invoice_number="")))
    assert result["status"] == "needs_review"


def test_invoice_with_exempt_line_is_approved():
    result = review(Invoice(**MIXED))
    assert result["status"] == "approved", result["reasons"]
    assert result["invoice"]["line_items"][1]["tax_treatment"] == "exempt"


def test_exempt_line_with_tax_or_wrong_total_needs_review():
    data = copy.deepcopy(MIXED)
    data["line_items"][1]["tax_rate"] = 12
    assert review(Invoice(**data))["status"] == "needs_review"

    data = copy.deepcopy(MIXED)
    data["igst"] = 0.0  # tax omitted while the taxable line implies it
    assert review(Invoice(**data))["status"] == "needs_review"


# ---- duplicate detection ----

def test_credit_note_is_not_a_duplicate_of_an_invoice_with_the_same_number():
    previous = clean()  # old stored rows have no document_type and count as invoices
    assert duplicate_reasons(Invoice(**credit_note(invoice_number="INV-015")), [("inv", previous)]) == []
    other_note = clean(document_type="credit_note", invoice_number="INV-015")
    reasons = duplicate_reasons(Invoice(**credit_note(invoice_number="INV-015")), [("note", other_note)])
    assert any("possible duplicate of note" in r for r in reasons)


def test_credit_notes_are_deduplicated_by_date_and_total_too():
    other = clean(document_type="credit_note", invoice_number="INV-999")
    reasons = duplicate_reasons(Invoice(**credit_note(invoice_number="INV-001")), [("note", other)])
    assert any("same supplier, date and total" in r for r in reasons)


# ---- exports ----

def export_item(data, decision="approved"):
    return {"name": "doc-1", "decision": decision, "data": data}


def test_csv_includes_document_type_and_original_reference():
    out = to_csv([export_item(credit_note())])
    lines = out.strip().splitlines()
    header = lines[0].split(",")
    row = lines[1].split(",")
    assert "document_type" in header and "original_invoice_number" in header
    assert row[header.index("document_type")] == "credit_note"
    assert row[header.index("original_invoice_number")] == "INV-001"


def test_tally_credit_note_is_a_debit_note_voucher_and_balances():
    xml, skipped = to_tally_xml([export_item(credit_note())])
    root = ET.fromstring(xml)
    voucher = root.find(".//VOUCHER")
    assert voucher.attrib["VCHTYPE"] == "Debit Note"
    assert voucher.findtext("VOUCHERTYPENAME") == "Debit Note"
    assert "credit note against invoice INV-001" in voucher.findtext("NARRATION")
    amounts = [float(a.text) for a in root.iter("AMOUNT")]
    assert abs(sum(amounts)) < 0.005
    entries = {e.findtext("LEDGERNAME"): e for e in root.iter("ALLLEDGERENTRIES.LIST")}
    assert entries[CLEAN["supplier"]["name"]].findtext("ISDEEMEDPOSITIVE") == "Yes"
    assert entries["Purchases"].findtext("ISDEEMEDPOSITIVE") == "No"
    assert skipped == []


def test_tally_debit_note_is_a_purchase_voucher_and_balances():
    data = clean(document_type="debit_note", original_invoice_number="INV-001")
    xml, skipped = to_tally_xml([export_item(data)])
    root = ET.fromstring(xml)
    voucher = root.find(".//VOUCHER")
    assert voucher.attrib["VCHTYPE"] == "Purchase"
    assert "debit note against invoice INV-001" in voucher.findtext("NARRATION")
    amounts = [float(a.text) for a in root.iter("AMOUNT")]
    assert abs(sum(amounts)) < 0.005
    assert skipped == []


# ---- multi-page merge ----

BLANK_PARTY = {"name": "", "address": "", "state": "", "gstin": ""}


def test_original_invoice_reference_is_filled_from_a_later_page():
    page1 = Invoice(**credit_note(
        original_invoice_number="", original_invoice_date="",
        line_items=[{"description": "Widget", "quantity": 1, "rate": 100, "tax_rate": 18, "amount": 100}],
        taxable_value=0, cgst=0, sgst=0, igst=0, total=0,
    ))
    page2 = Invoice(**{
        "invoice_number": "", "invoice_date": "", "supplier": BLANK_PARTY, "buyer": BLANK_PARTY,
        "document_type": "credit_note",
        "original_invoice_number": "INV-001", "original_invoice_date": "2026-08-01",
        "line_items": [], "taxable_value": 0, "cgst": 0, "sgst": 0, "igst": 0, "total": 0,
    })
    merged = merge_pages([page1, page2])
    assert merged.original_invoice_number == "INV-001"
    assert merged.original_invoice_date == "2026-08-01"
    assert merged.document_type == "credit_note"
