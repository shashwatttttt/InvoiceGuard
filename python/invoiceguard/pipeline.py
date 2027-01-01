import tempfile
from pathlib import Path

from invoiceguard_validator import check_tax_math, is_valid_gstin, scan_text

from python.invoiceguard.checks import duplicate_reasons, sanity_reasons
from python.invoiceguard.ocr import OcrUnavailable, ocr_text, ocr_variants
from python.invoiceguard.schema import Invoice

MIN_TEXT_LAYER = 20  # a PDF with less text than this is treated as a scan and read with OCR


def injection_rules(text, text_source="text_layer"):
    """Names of the injection rules the text triggers. OCR text is also checked with
    common look-alike mistakes (1 for i, 0 for o) corrected."""
    texts = ocr_variants(text) if text_source == "ocr" else [text]
    return sorted({rule for t in texts for rule in scan_text(t)})


def review(invoice: Invoice, document_text: str | None = None, known: list | None = None,
           text_source: str = "text_layer") -> dict:
    """Decide whether an extracted invoice can be trusted or needs a human."""
    reasons = []

    for party in ("supplier", "buyer"):
        gstin = getattr(invoice, party).gstin
        if not is_valid_gstin(gstin):
            reasons.append(f"{party} GSTIN failed validation: {gstin}")

    items = [(i.quantity, i.rate, i.tax_rate, i.amount, i.discount) for i in invoice.line_items]
    same_state = invoice.supplier.gstin[:2] == invoice.buyer.gstin[:2]
    reasons += check_tax_math(
        items,
        invoice.taxable_value,
        invoice.cgst,
        invoice.sgst,
        invoice.igst,
        invoice.total,
        same_state,
        invoice.cess,
        invoice.round_off,
    )

    reasons += sanity_reasons(invoice)

    if known:
        reasons += duplicate_reasons(invoice, known)

    if document_text is not None:
        rules = injection_rules(document_text, text_source)
        if rules:
            reasons.append("possible prompt injection in document text (" + ", ".join(rules) + ")")

    return {
        "status": "needs_review" if reasons else "approved",
        "reasons": reasons,
        # text_layer: read from the PDF itself, ocr: read from the picture, not_run: could not scan
        "injection_scan": text_source if document_text is not None else "not_run",
        "invoice": invoice.model_dump(),
    }


def pdf_text(path: Path) -> str:
    import pymupdf

    return "\n".join(page.get_text() for page in pymupdf.open(path))


def render_first_page(path: Path, out: Path) -> None:
    import pymupdf

    pymupdf.open(path)[0].get_pixmap(matrix=pymupdf.Matrix(2, 2)).save(out)


def read_document(path, engine=None):
    """Text for the injection guard, as (text, source).

    PDFs use their text layer. Images, and PDFs that are really scans, are read with
    OCR. If OCR is not installed this returns (None, None), and the review result
    then says the injection scan did not run instead of pretending it did.
    """
    path = Path(path)
    try:
        if path.suffix.lower() == ".pdf":
            text = pdf_text(path)
            if len(text.strip()) >= MIN_TEXT_LAYER:
                return text, "text_layer"
            with tempfile.TemporaryDirectory() as tmp:
                page = Path(tmp) / "page.png"
                render_first_page(path, page)
                return ocr_text(page, engine=engine), "ocr"
        return ocr_text(path, engine=engine), "ocr"
    except OcrUnavailable:
        return None, None


if __name__ == "__main__":
    import sys

    from python.invoiceguard.extract import extract_invoice

    path = Path(sys.argv[1])
    text, source = read_document(path)
    image = path

    if path.suffix.lower() == ".pdf":
        tmp = Path("evals/tmp")
        tmp.mkdir(parents=True, exist_ok=True)
        image = tmp / f"{path.stem}.png"
        render_first_page(path, image)

    result = review(extract_invoice(image), text, text_source=source or "text_layer")
    print(result["status"], "| injection scan:", result["injection_scan"])
    if result["injection_scan"] == "not_run":
        print(" (OCR is not installed, so this image was not scanned: pip install rapidocr-onnxruntime)")
    for reason in result["reasons"]:
        print(" -", reason)
