import json
from pathlib import Path

from python.invoiceguard.pipeline import pdf_text, review
from python.invoiceguard.schema import Invoice
from python.invoiceguard.store import counts, init_db, save_result

init_db()

# 30 benchmark invoices. PDFs get the injection scan; scans and photos cannot yet.
for pred_file in sorted(Path("evals/predictions").glob("invoice_*.json")):
    data = json.loads(pred_file.read_text(encoding="utf-8"))
    if "error" in data:
        continue
    name = pred_file.stem
    pdf = Path(f"evals/dataset/{name}.pdf")
    text = pdf_text(pdf) if pdf.exists() else None
    save_result(name, "benchmark", review(Invoice(**data), text))

# 12 attack invoices
for pred_file in sorted(Path("evals/attacks/predictions").glob("attack_*.json")):
    data = json.loads(pred_file.read_text(encoding="utf-8"))
    if "error" in data:
        continue
    name = pred_file.stem
    text = pdf_text(Path(f"evals/attacks/dataset/{name}.pdf"))
    save_result(name, "attack", review(Invoice(**data), text))

print(counts())