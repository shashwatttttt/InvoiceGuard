"""Combine per-page extractions of a multi-page invoice into one invoice.

Each page is read by the model on its own with the same schema. This module
assembles the result deterministically:

- header fields come from the first page that has them
- line items from every page are kept (placeholder empty rows are dropped)
- totals come from the page whose taxable value matches the merged line
  items; if none matches, the last page's totals are kept and the validator
  sends the mismatch to human review

The merge never invents numbers: if the chosen totals do not add up, the
normal review rules flag the invoice.
"""
from python.invoiceguard.checks import normalize_number
from python.invoiceguard.schema import Invoice

HEADER_FIELDS = (
    "invoice_number", "invoice_date", "original_invoice_number", "original_invoice_date",
)
PARTY_FIELDS = ("name", "address", "state", "gstin")
TOTAL_FIELDS = ("taxable_value", "cgst", "sgst", "igst", "cess", "round_off", "total")


def _present(value):
    return bool(str(value or "").strip())


def _is_empty_line(item):
    return not _present(item.description) and item.amount == 0 and item.quantity == 0 and item.rate == 0


def _first_present(pages, getter):
    for page in pages:
        value = str(getter(page) or "").strip()
        if value:
            return value
    return ""


def split_invoices(pages):
    """Turn per-page extractions into one Invoice per document in the file.

    Consecutive pages belong to the same document while their invoice number and
    supplier GSTIN agree (or are blank, as on continuation pages). A page with a
    different invoice number or supplier GSTIN starts a new document. Everything
    else is left to the normal validator, so an uncertain split goes to review
    instead of being auto-approved.
    """
    pages = list(pages)
    if not pages:
        return []
    groups = [[pages[0]]]
    for page in pages[1:]:
        current = groups[-1]
        current_number = _first_present(current, lambda p: p.invoice_number)
        current_gstin = _first_present(current, lambda p: p.supplier.gstin)
        page_number = str(page.invoice_number or "").strip()
        page_gstin = str(page.supplier.gstin or "").strip()
        new_document = False
        if page_number and current_number:
            if normalize_number(page_number) != normalize_number(current_number):
                new_document = True
        if not new_document and page_gstin and current_gstin:
            if page_gstin.upper() != current_gstin.upper():
                new_document = True
        if new_document:
            groups.append([page])
        else:
            current.append(page)
    return [merge_pages(group) for group in groups]


def merge_pages(pages):
    """Merge a non-empty list of page Invoices into a single Invoice."""
    pages = list(pages)
    if not pages:
        raise ValueError("no pages to merge")
    if len(pages) == 1:
        return pages[0]

    merged = pages[0].model_copy(deep=True)

    # Fill blank header fields from later pages.
    for page in pages[1:]:
        for field in HEADER_FIELDS:
            if not _present(getattr(merged, field)) and _present(getattr(page, field)):
                setattr(merged, field, getattr(page, field))
        for party in ("supplier", "buyer"):
            base_party = getattr(merged, party)
            for field in PARTY_FIELDS:
                if not _present(getattr(base_party, field)):
                    value = getattr(getattr(page, party), field)
                    if _present(value):
                        setattr(base_party, field, value)

    items = [
        item.model_copy()
        for page in pages
        for item in page.line_items
        if not _is_empty_line(item)
    ]
    merged.line_items = items

    line_total = sum(item.amount for item in items)
    matching = [page for page in pages if abs(page.taxable_value - line_total) <= 0.01]
    chosen = matching[-1] if matching else pages[-1]
    for field in TOTAL_FIELDS:
        setattr(merged, field, getattr(chosen, field))

    return merged
