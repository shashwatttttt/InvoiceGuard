import json
from collections import Counter
from pathlib import Path

from python.invoiceguard.pipeline import read_document, review
from python.invoiceguard.schema import Invoice
from python.invoiceguard.store import all_data, counts, init_db, list_invoices, save_result

init_db()
coverage = Counter()


def load(name, source, data, document):
    text, text_source = read_document(document) if document else (None, None)
    coverage[text_source or "not_run"] += 1
    result = review(Invoice(**data), text, known=all_data(exclude=name), text_source=text_source or "text_layer")
    save_result(name, source, result)
    print(f"loaded {name}: {result['status']} (injection scan: {result['injection_scan']})", flush=True)


# 30 benchmark invoices: PDFs use their text layer, scans and photos use OCR.
for pred_file in sorted(Path("evals/predictions").glob("invoice_*.json")):
    data = json.loads(pred_file.read_text(encoding="utf-8"))
    if "error" in data:
        continue
    name = pred_file.stem
    document = next(iter(sorted(Path("evals/dataset").glob(f"{name}.*"))), None)
    load(name, "benchmark", data, document)

# 12 attack invoices (PDFs)
for pred_file in sorted(Path("evals/attacks/predictions").glob("attack_*.json")):
    data = json.loads(pred_file.read_text(encoding="utf-8"))
    if "error" in data:
        continue
    name = pred_file.stem
    load(name, "attack", data, Path(f"evals/attacks/dataset/{name}.pdf"))

print(counts())
print("injection scan coverage:", dict(coverage))
dups = [i["name"] for i in list_invoices()
        if any("possible duplicate" in r for r in i["reasons"])]
print("flagged as possible duplicates:", len(dups), dups)
