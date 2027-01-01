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

    if invoice.supplier.gstin.strip().upper() == invoice.buyer.gstin.strip().upper():
        reasons.append("supplier and buyer GSTIN are the same")

    parsed = parse_date(invoice.invoice_date)
    if parsed is None:
        reasons.append(f"invoice date not recognised: {invoice.invoice_date}")
    elif parsed > today:
        reasons.append(f"invoice date is in the future: {invoice.invoice_date}")

    for n, item in enumerate(invoice.line_items, 1):
        if item.quantity <= 0 or item.rate < 0 or item.amount < 0:
            reasons.append(f"line {n} has a zero or negative value")
        if item.discount < 0:
            reasons.append(f"line {n} has a negative discount")

    if invoice.cess < 0:
        reasons.append("cess is negative")

    if invoice.total <= 0:
        reasons.append("invoice total is zero or negative")

    return reasons


def duplicate_reasons(invoice, others):
    """others is a list of (name, invoice dict) for invoices already stored."""
    gstin = invoice.supplier.gstin.strip().upper()
    number = normalize_number(invoice.invoice_number)
    reasons = []

    for name, other in others:
        other_gstin = other["supplier"]["gstin"].strip().upper()
        if other_gstin != gstin:
            continue
        if normalize_number(other["invoice_number"]) == number:
            reasons.append(f"possible duplicate of {name} (same supplier GSTIN and invoice number)")
        elif (other["invoice_date"] == invoice.invoice_date
              and abs(other["total"] - invoice.total) < 0.01):
            reasons.append(f"possible duplicate of {name} (same supplier, date and total)")

    return reasons