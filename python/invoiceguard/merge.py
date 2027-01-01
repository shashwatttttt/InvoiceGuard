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
