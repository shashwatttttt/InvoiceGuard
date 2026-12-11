import json
from pathlib import Path

labels_dir = Path("evals/labels")
pred_dir = Path("evals/predictions")

FIELDS = [
    "invoice_number", "invoice_date", "supplier.name", "supplier.gstin",
    "buyer.name", "buyer.gstin", "taxable_value", "cgst", "sgst", "igst",
    "total", "line_item_count",
]
GROUPS = {
    "Clean PDFs": range(1, 11),
    "Scans": range(11, 21),
    "Photos": range(21, 31),
}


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


field_correct = {f: 0 for f in FIELDS}
field_total = {f: 0 for f in FIELDS}

for group, numbers in GROUPS.items():
    correct = total = failed = missing = 0
    for n in numbers:
        label = json.loads((labels_dir / f"invoice_{n:03d}.json").read_text(encoding="utf-8"))
        pred_file = pred_dir / f"invoice_{n:03d}.json"
        if not pred_file.exists():
            missing += 1
            continue
        pred = json.loads(pred_file.read_text(encoding="utf-8"))
        if "error" in pred:
            failed += 1
        for field in FIELDS:
            total += 1
            field_total[field] += 1
            try:
                if same(get(pred, field), get(label, field)):
                    correct += 1
                    field_correct[field] += 1
            except (KeyError, TypeError):
                pass  # missing field counts as wrong
    if total:
        print(f"{group:12} {correct / total:6.1%}  ({correct}/{total} fields, "
              f"{failed} failed, {missing} not run)")
    else:
        print(f"{group:12} no predictions yet")

print("\nPer field (all groups):")
for field in FIELDS:
    if field_total[field]:
        print(f"  {field:16} {field_correct[field] / field_total[field]:6.1%}")