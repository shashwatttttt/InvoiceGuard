import tempfile
from pathlib import Path

from invoiceguard_validator import check_tax_math, is_valid_gstin, scan_text

from python.invoiceguard.checks import duplicate_reasons, sanity_reasons
from python.invoiceguard.extract import extract_invoice
from python.invoiceguard.merge import split_invoices
from python.invoiceguard.ocr import OcrUnavailable, ocr_text, ocr_variants
from python.invoiceguard.schema import Invoice

MIN_TEXT_LAYER = 20  # a PDF with less text than this is treated as a scan and read with OCR
MAX_PDF_PAGES = 8  # extra pages are ignored so a long terms document cannot run up model calls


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


def render_pages(path: Path, out_dir: Path, limit: int = MAX_PDF_PAGES) -> list[Path]:
    """Render the pages of a PDF to PNG files, up to `limit` pages."""
    import pymupdf

    doc = pymupdf.open(path)
    pages = []
    for number, page in enumerate(doc, 1):
        if number > limit:
            break
        out = Path(out_dir) / f"page-{number}.png"
        page.get_pixmap(matrix=pymupdf.Matrix(2, 2)).save(out)
        pages.append(out)
    return pages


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
                pages = render_pages(path, Path(tmp))
                return "\n".join(ocr_text(page, engine=engine) for page in pages), "ocr"
        return ocr_text(path, engine=engine), "ocr"
    except OcrUnavailable:
        return None, None


if __name__ == "__main__":
    import sys

    path = Path(sys.argv[1])
    text, source = read_document(path)
    with tempfile.TemporaryDirectory() as tmp:
        images = [path]
        if path.suffix.lower() == ".pdf":
            images = render_pages(path, Path(tmp))
        invoices = split_invoices([extract_invoice(image) for image in images])

    for number, invoice in enumerate(invoices, 1):
        result = review(invoice, text, text_source=source or "text_layer")
        label = f"{invoice.invoice_number} " if invoice.invoice_number else f"document {number} "
        print(label + result["status"], "| injection scan:", result["injection_scan"])
        if result["injection_scan"] == "not_run":
            print(" (OCR is not installed, so this image was not scanned: pip install rapidocr-onnxruntime)")
        for reason in result["reasons"]:
            print(" -", reason)
