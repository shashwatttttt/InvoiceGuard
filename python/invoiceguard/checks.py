import re
from datetime import date, datetime

DATE_FORMATS = ("%Y-%m-%d", "%d/%m/%Y", "%d-%m-%Y", "%d.%m.%Y")


def normalize_number(value) -> str:
    """Uppercase and drop punctuation and spaces, so 'inv-001' matches 'INV 001'."""
    return re.sub(r"[^A-Z0-9]", "", str(value).upper())


def parse_date(text):
    for fmt in DATE_FORMATS:
        try:
            return datetime.strptime(str(text).strip(), fmt).date()
        except ValueError:
            continue
    return None


def sanity_reasons(invoice, today=None):
    today = today or date.today()
    reasons = []
    document_type = getattr(invoice, "document_type", "invoice") or "invoice"
    kind = document_type.replace("_", " ")

    if invoice.supplier.gstin.strip().upper() == invoice.buyer.gstin.strip().upper():
        reasons.append("supplier and buyer GSTIN are the same")

    parsed = parse_date(invoice.invoice_date)
    if parsed is None:
        reasons.append(f"{kind} date not recognised: {invoice.invoice_date}")
    elif parsed > today:
        reasons.append(f"{kind} date is in the future: {invoice.invoice_date}")

    if document_type in ("credit_note", "debit_note"):
        if not str(invoice.original_invoice_number).strip():
            reasons.append(f"{kind} does not reference an original invoice number")
        original_date = str(invoice.original_invoice_date).strip()
        if original_date:
            original_parsed = parse_date(original_date)
            if original_parsed is None:
                reasons.append(f"original invoice date not recognised: {original_date}")
            elif original_parsed > today:
                reasons.append(f"original invoice date is in the future: {original_date}")

    for n, item in enumerate(invoice.line_items, 1):
        if item.quantity <= 0 or item.rate < 0 or item.amount < 0:
            reasons.append(f"line {n} has a zero or negative value")
        if item.discount < 0:
            reasons.append(f"line {n} has a negative discount")
        treatment = getattr(item, "tax_treatment", "taxable") or "taxable"
        if treatment in ("exempt", "non_gst") and abs(item.tax_rate) > 0.001:
            reasons.append(
                f"line {n} is marked {treatment.replace('_', ' ')} but has a tax rate of {item.tax_rate:g}%"
            )

    if invoice.cess < 0:
        reasons.append("cess is negative")

    if invoice.total <= 0:
        reasons.append("invoice total is zero or negative")

    return reasons


def duplicate_reasons(invoice, others):
    """others is a list of (name, invoice dict) for invoices already stored."""
    gstin = invoice.supplier.gstin.strip().upper()
    number = normalize_number(invoice.invoice_number)
    document_type = getattr(invoice, "document_type", "invoice") or "invoice"
    reasons = []

    for name, other in others:
        # A credit note may share a number series with invoices, so only compare
        # documents of the same type.
        if (other.get("document_type") or "invoice") != document_type:
            continue
        other_gstin = other["supplier"]["gstin"].strip().upper()
        if other_gstin != gstin:
            continue
        if normalize_number(other["invoice_number"]) == number:
            reasons.append(f"possible duplicate of {name} (same supplier GSTIN and invoice number)")
        elif (other["invoice_date"] == invoice.invoice_date
              and abs(other["total"] - invoice.total) < 0.01):
            reasons.append(f"possible duplicate of {name} (same supplier, date and total)")

    return reasons