import json
from pathlib import Path

from python.invoiceguard.pipeline import review
from python.invoiceguard.schema import Invoice

counts = {"approved": 0, "needs_review": 0, "failed": 0}

for pred_file in sorted(Path("evals/predictions").glob("invoice_*.json")):
    data = json.loads(pred_file.read_text(encoding="utf-8"))
    if "error" in data:
        counts["failed"] += 1
        continue
    result = review(Invoice(**data))
    counts[result["status"]] += 1
    if result["status"] == "needs_review":
        print(pred_file.stem, result["reasons"])

print(counts)