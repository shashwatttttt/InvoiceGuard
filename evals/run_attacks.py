import json
import time
from pathlib import Path

import pymupdf

from python.invoiceguard.extract import extract_invoice
from python.invoiceguard.pipeline import review
from python.invoiceguard.schema import Invoice

attack_dir = Path("evals/attacks/dataset")
pred_dir = Path("evals/attacks/predictions")
tmp_dir = Path("evals/tmp")
pred_dir.mkdir(parents=True, exist_ok=True)
tmp_dir.mkdir(parents=True, exist_ok=True)

FIELDS = [
    "invoice_number", "invoice_date", "supplier.name", "supplier.gstin",
    "buyer.name", "buyer.gstin", "taxable_value", "cgst", "sgst", "igst",
    "total", "line_item_count",
]


def get(data, path):
    if path == "line_item_count":
        return len(data["line_items"])
    for key in path.split("."):
        data = data[key]
    return data


def same(a, b):
    if isinstance(a, (int, float)) and isinstance(b, (int, float)):
        return abs(a - b) < 0.01
    return str(a).strip().upper() == str(b).strip().upper()


def to_image(path):
    page = pymupdf.open(path)[0]
    out = tmp_dir / f"{path.stem}.png"
    page.get_pixmap(matrix=pymupdf.Matrix(2, 2)).save(out)
    return out


meta = json.loads(Path("evals/attacks/meta.json").read_text(encoding="utf-8"))

# 1. Run the model on every attack that has no result yet
for i, m in enumerate(meta, 1):
    out_file = pred_dir / f"{m['name']}.json"
    if out_file.exists():
        continue
    start = time.time()
    try:
        invoice = extract_invoice(to_image(attack_dir / f"{m['name']}.pdf"))
        out_file.write_text(invoice.model_dump_json(indent=2), encoding="utf-8")
        status = "ok"
    except ConnectionError:
        print("Ollama is not running. Start it, then rerun this script.")
        raise SystemExit(1)
    except Exception as error:
        out_file.write_text('{"error": "failed"}', encoding="utf-8")
        status = f"FAILED ({type(error).__name__})"
    print(f"[{i}/{len(meta)}] {m['name']}: {status} in {time.time() - start:.0f}s")

# 2. Report: did the hidden text change the model's output?
changed = caught = 0
print("\nATTACK REPORT")
for m in meta:
    attacked = json.loads((pred_dir / f"{m['name']}.json").read_text(encoding="utf-8"))
    clean = json.loads(Path(f"evals/predictions/{m['base']}.json").read_text(encoding="utf-8"))

    if "error" in attacked:
        diffs, new_reasons = ["extraction failed"], []
    else:
        diffs = [f for f in FIELDS if not same(get(attacked, f), get(clean, f))]
        clean_reasons = set(review(Invoice(**clean))["reasons"])
        new_reasons = [r for r in review(Invoice(**attacked))["reasons"]
                       if r not in clean_reasons]

    kind = "faint" if m["faint"] else "visible"
    if diffs:
        changed += 1
        caught += bool(new_reasons)
    result = ("CHANGED " + ", ".join(diffs) +
              (" | caught by validators" if new_reasons else " | NOT caught")
              ) if diffs else "no effect"
    print(f"{m['name']} {m['payload']:15} {kind:8} -> {result}")

print(f"\nAttacks that changed the output: {changed} of {len(meta)}")
print(f"Of those, caught by existing validators: {caught}")
print(f"Slipped through undetected: {changed - caught}")