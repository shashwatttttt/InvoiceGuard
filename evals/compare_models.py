"""Compare several prediction folders side by side as a Markdown table.

Usage:
  python -m evals.compare_models evals\\predictions evals\\predictions_claude
  python -m evals.compare_models "Qwen2.5-VL 7B (local)=evals\\predictions" "Claude Haiku=evals\\predictions_claude"
"""
import json
import statistics
import sys
from pathlib import Path

from evals.scoring import score_dir


def summarise(arg):
    label, _, folder = arg.rpartition("=")
    pred_dir = Path(folder)
    result = score_dir(pred_dir)

    correct = sum(g["correct"] for g in result["groups"].values())
    total = sum(g["total"] for g in result["groups"].values())
    failed = sum(g["failed"] for g in result["groups"].values())
    gstin = [result["fields"][f] for f in ("supplier.gstin", "buyer.gstin")]
    gstin_correct, gstin_total = sum(c for c, _ in gstin), sum(t for _, t in gstin)

    run = {}
    run_file = pred_dir / "_run.json"
    if run_file.exists():
        run = json.loads(run_file.read_text(encoding="utf-8"))
    seconds = list(run.get("seconds", {}).values())

    if not label:
        label = f"{run['provider']} / {run['model']}" if run.get("model") else pred_dir.name
    return {
        "label": label,
        "accuracy": f"{correct / total:.1%} ({correct}/{total})" if total else "n/a",
        "gstin": f"{gstin_correct / gstin_total:.1%}" if gstin_total else "n/a",
        "failed": failed,
        "seconds": f"{statistics.median(seconds):.0f}" if seconds else "n/a",
    }


if len(sys.argv) < 2:
    raise SystemExit(__doc__)

rows = [summarise(arg) for arg in sys.argv[1:]]
print("| Model | Field accuracy | GSTIN accuracy | Failed | Median seconds per invoice |")
print("| --- | --- | --- | --- | --- |")
for r in rows:
    print(f"| {r['label']} | {r['accuracy']} | {r['gstin']} | {r['failed']} | {r['seconds']} |")
