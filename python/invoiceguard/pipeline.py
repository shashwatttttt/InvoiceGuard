from pathlib import Path

from invoiceguard_validator import check_tax_math, is_valid_gstin, scan_text

from python.invoiceguard.checks import duplicate_reasons, sanity_reasons
from python.invoiceguard.schema import Invoice


def review(invoice: Invoice, document_text: str | None = None, known: list | None = None) -> dict:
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

    reasons += sanity_reasons(invoice)

    if known:
        reasons += duplicate_reasons(invoice, known)

    if document_text is not None:
        rules = scan_text(document_text)
        if rules:
            reasons.append("possible prompt injection in document text (" + ", ".join(rules) + ")")

    return {
        "status": "needs_review" if reasons else "approved",
        "reasons": reasons,
        "injection_scan": "ran" if document_text is not None else "not_run",
        "invoice": invoice.model_dump(),
    }


def pdf_text(path: Path) -> str:
    import pymupdf

    return "\n".join(page.get_text() for page in pymupdf.open(path))


if __name__ == "__main__":
    import sys

    import pymupdf

    from python.invoiceguard.extract import extract_invoice

    path = Path(sys.argv[1])
    text = None
    image = path

    if path.suffix.lower() == ".pdf":
        text = pdf_text(path)
        tmp = Path("evals/tmp")
        tmp.mkdir(parents=True, exist_ok=True)
        image = tmp / f"{path.stem}.png"
        pymupdf.open(path)[0].get_pixmap(matrix=pymupdf.Matrix(2, 2)).save(image)

    result = review(extract_invoice(image), text)
    print(result["status"], "| injection scan:", result["injection_scan"])
    for reason in result["reasons"]:
        print(" -", reason)