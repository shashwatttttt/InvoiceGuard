import csv
import io
import json
import re
import xml.etree.ElementTree as ET

from python.invoiceguard.checks import parse_date

# These must match ledger names that already exist in your Tally company.
LEDGERS = {
    "purchase": "Purchases", "cgst": "Input CGST", "sgst": "Input SGST",
    "igst": "Input IGST", "cess": "Input Cess", "round_off": "Round Off",
}

CSV_COLUMNS = [
    "name", "document_type", "invoice_number", "invoice_date",
    "original_invoice_number", "supplier", "supplier_gstin",
    "buyer", "buyer_gstin", "taxable_value", "cgst", "sgst", "igst", "cess",
    "round_off", "total", "decision",
]


def clean(text):
    """Drop control characters that are not allowed in XML."""
    return re.sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f]", "", str(text))


def safe_cell(value):
    """Stop spreadsheet formulas: untrusted text starting with = + - @ would run in Excel."""
    if isinstance(value, str) and value[:1] in ("=", "+", "-", "@", "\t", "\r"):
        return "'" + value
    return value


def to_csv(items):
    buffer = io.StringIO()
    writer = csv.writer(buffer)
    writer.writerow(CSV_COLUMNS)
    for it in items:
        d = it["data"]
        row = [
            it["name"], d.get("document_type", "invoice"), d["invoice_number"], d["invoice_date"],
            d.get("original_invoice_number", ""),
            d["supplier"]["name"], d["supplier"]["gstin"],
            d["buyer"]["name"], d["buyer"]["gstin"],
            d["taxable_value"], d["cgst"], d["sgst"], d["igst"],
            d.get("cess", 0.0), d.get("round_off", 0.0),
            d["total"], it["decision"],
        ]
        writer.writerow([safe_cell(v) for v in row])
    return buffer.getvalue()


def to_json(items):
    return json.dumps(
        [{"name": it["name"], "decision": it["decision"], "invoice": it["data"]} for it in items],
        indent=2,
    )


def _entry(voucher, ledger, deemed_positive, amount):
    entry = ET.SubElement(voucher, "ALLLEDGERENTRIES.LIST")
    ET.SubElement(entry, "LEDGERNAME").text = clean(ledger)
    ET.SubElement(entry, "ISDEEMEDPOSITIVE").text = deemed_positive
    ET.SubElement(entry, "AMOUNT").text = f"{amount:.2f}"


def to_tally_xml(items, company="Your Company", ledgers=LEDGERS):
    """Build a Tally voucher import file. Returns (xml text, skipped names).

    Invoices and supplier debit notes are Purchase vouchers. A supplier credit
    note reduces the purchase and payable, so it is written as a Tally
    "Debit Note" voucher (purchase return) with reversed entries.
    """
    envelope = ET.Element("ENVELOPE")
    ET.SubElement(ET.SubElement(envelope, "HEADER"), "TALLYREQUEST").text = "Import Data"
    importdata = ET.SubElement(ET.SubElement(envelope, "BODY"), "IMPORTDATA")
    desc = ET.SubElement(importdata, "REQUESTDESC")
    ET.SubElement(desc, "REPORTNAME").text = "Vouchers"
    ET.SubElement(ET.SubElement(desc, "STATICVARIABLES"), "SVCURRENTCOMPANY").text = clean(company)
    requestdata = ET.SubElement(importdata, "REQUESTDATA")

    skipped = []
    for it in items:
        d = it["data"]
        parsed = parse_date(d["invoice_date"])
        if parsed is None:
            skipped.append(it["name"])
            continue

        document_type = d.get("document_type") or "invoice"
        is_credit_note = document_type == "credit_note"
        voucher_type = "Debit Note" if is_credit_note else "Purchase"

        voucher = ET.SubElement(
            ET.SubElement(requestdata, "TALLYMESSAGE"),
            "VOUCHER", {"VCHTYPE": voucher_type, "ACTION": "Create"},
        )
        ET.SubElement(voucher, "DATE").text = parsed.strftime("%Y%m%d")
        ET.SubElement(voucher, "VOUCHERTYPENAME").text = voucher_type
        ET.SubElement(voucher, "REFERENCE").text = clean(d["invoice_number"])
        ET.SubElement(voucher, "PARTYLEDGERNAME").text = clean(d["supplier"]["name"])
        narration = f"Supplier GSTIN {d['supplier']['gstin']}"
        if document_type != "invoice":
            label = document_type.replace("_", " ")
            original = str(d.get("original_invoice_number") or "").strip()
            narration += f"; {label} against invoice {original}" if original else f"; {label}"
        ET.SubElement(voucher, "NARRATION").text = clean(narration)

        parts = [
            ("purchase", d["taxable_value"]), ("cgst", d["cgst"]),
            ("sgst", d["sgst"]), ("igst", d["igst"]),
            ("cess", d.get("cess", 0.0)), ("round_off", d.get("round_off", 0.0)),
        ]
        parts = [(key, round(amount, 2)) for key, amount in parts if abs(amount) >= 0.005]
        party_amount = round(sum(amount for _, amount in parts), 2)

        if is_credit_note:
            _entry(voucher, d["supplier"]["name"], "Yes", -party_amount)   # debit the supplier
            for key, amount in parts:
                _entry(voucher, ledgers[key], "No", amount)                 # credit purchases and taxes
        else:
            _entry(voucher, d["supplier"]["name"], "No", party_amount)      # credit the supplier
            for key, amount in parts:
                _entry(voucher, ledgers[key], "Yes", -amount)               # debit purchases and taxes

    ET.indent(envelope)
    return ET.tostring(envelope, encoding="unicode"), skipped
