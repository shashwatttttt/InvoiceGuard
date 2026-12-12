import json
from pathlib import Path

from python.invoiceguard.pipeline import pdf_text, review
from python.invoiceguard.schema import Invoice
from python.invoiceguard.store import all_data, counts, init_db, list_invoices, save_result

init_db()


def load(name, source, data, text):
    result = review(Invoice(**data), text, known=all_data(exclude=name))
    save_result(name, source, result)


# 30 benchmark invoices. PDFs get the injection scan; scans and photos cannot yet.
for pred_file in sorted(Path("evals/predictions").glob("invoice_*.json")):
    data = json.loads(pred_file.read_text(encoding="utf-8"))
    if "error" in data:
        continue
    name = pred_file.stem
    pdf = Path(f"evals/dataset/{name}.pdf")
    load(name, "benchmark", data, pdf_text(pdf) if pdf.exists() else None)

# 12 attack invoices
for pred_file in sorted(Path("evals/attacks/predictions").glob("attack_*.json")):
    data = json.loads(pred_file.read_text(encoding="utf-8"))
    if "error" in data:
        continue
    name = pred_file.stem
    load(name, "attack", data, pdf_text(Path(f"evals/attacks/dataset/{name}.pdf")))

print(counts())
dups = [i["name"] for i in list_invoices()
        if any("possible duplicate" in r for r in i["reasons"])]
print("flagged as possible duplicates:", len(dups), dups)