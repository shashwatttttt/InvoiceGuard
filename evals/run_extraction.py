import time
from pathlib import Path

import pymupdf

from python.invoiceguard.extract import extract_invoice

dataset_dir = Path("evals/dataset")
pred_dir = Path("evals/predictions")
tmp_dir = Path("evals/tmp")
pred_dir.mkdir(parents=True, exist_ok=True)
tmp_dir.mkdir(parents=True, exist_ok=True)


def to_image(path):
    """Models read images, so turn a PDF's first page into a PNG."""
    if path.suffix.lower() != ".pdf":
        return path
    page = pymupdf.open(path)[0]
    pix = page.get_pixmap(matrix=pymupdf.Matrix(2, 2))
    out = tmp_dir / f"{path.stem}.png"
    pix.save(out)
    return out


files = sorted(dataset_dir.iterdir())
for i, path in enumerate(files, 1):
    out_file = pred_dir / f"{path.stem}.json"
    if out_file.exists():
        print(f"[{i}/{len(files)}] {path.name}: already done, skipping")
        continue

    start = time.time()
    try:
        invoice = extract_invoice(to_image(path))
        out_file.write_text(invoice.model_dump_json(indent=2), encoding="utf-8")
        status = "ok"
    except ConnectionError:
        print("Ollama is not running. Start it, then rerun this script.")
        break  # no file saved, so this invoice is retried next time
    except Exception as error:
        out_file.write_text('{"error": "failed"}', encoding="utf-8")
        status = f"FAILED ({type(error).__name__})"
    print(f"[{i}/{len(files)}] {path.name}: {status} in {time.time() - start:.0f}s")