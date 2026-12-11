from invoiceguard_validator import check_tax_math, is_valid_gstin

from python.invoiceguard.schema import Invoice


def review(invoice: Invoice) -> dict:
    """Decide whether an extracted invoice can be trusted or needs a human."""
    reasons = []

    for party in ("supplier", "buyer"):
        gstin = getattr(invoice, party).gstin
        if not is_valid_gstin(gstin):
            reasons.append(f"{party} GSTIN failed validation: {gstin}")

    items = [(i.quantity, i.rate, i.tax_rate, i.amount) for i in invoice.line_items]
    same_state = invoice.supplier.gstin[:2] == invoice.buyer.gstin[:2]
    reasons += check_tax_math(
        items,
        invoice.taxable_value,
        invoice.cgst,
        invoice.sgst,
        invoice.igst,
        invoice.total,
        same_state,
    )

    return {
        "status": "needs_review" if reasons else "approved",
        "reasons": reasons,
        "invoice": invoice.model_dump(),
    }

if __name__ == "__main__":
    import sys
    from pathlib import Path

    from python.invoiceguard.extract import extract_invoice

    result = review(extract_invoice(Path(sys.argv[1])))
    print(result["status"], result["reasons"])