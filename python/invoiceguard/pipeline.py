from invoiceguard_validator import is_valid_gstin

from python.invoiceguard.schema import Invoice


def review(invoice: Invoice) -> dict:
    """Decide whether an extracted invoice can be trusted or needs a human."""
    reasons = []

    for party in ("supplier", "buyer"):
        gstin = getattr(invoice, party).gstin
        if not is_valid_gstin(gstin):
            reasons.append(f"{party} GSTIN failed validation: {gstin}")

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