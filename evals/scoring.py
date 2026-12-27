"""Shared scoring helpers: compare model predictions with the ground-truth labels."""
import json
from pathlib import Path

LABELS_DIR = Path("evals/labels")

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


def score_dir(pred_dir, labels_dir=LABELS_DIR):
    """Score a folder of predictions. A failed or missing field counts as wrong."""
    pred_dir, labels_dir = Path(pred_dir), Path(labels_dir)
    fields = {f: [0, 0] for f in FIELDS}  # field -> [correct, total]
    groups = {}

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
                fields[field][1] += 1
                try:
                    if same(get(pred, field), get(label, field)):
                        correct += 1
                        fields[field][0] += 1
                except (KeyError, TypeError):
                    pass  # a missing field counts as wrong
        groups[group] = {"correct": correct, "total": total, "failed": failed, "missing": missing}

    return {"groups": groups, "fields": fields}
