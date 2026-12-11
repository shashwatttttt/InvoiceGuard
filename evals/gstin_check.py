import json
from pathlib import Path

from invoiceguard_validator import is_valid_gstin

labels_dir = Path("evals/labels")
pred_dir = Path("evals/predictions")

checked = wrong = caught = false_alarms = 0

for pred_file in sorted(pred_dir.glob("invoice_*.json")):
    pred = json.loads(pred_file.read_text(encoding="utf-8"))
    if "error" in pred:
        continue
    label = json.loads((labels_dir / pred_file.name).read_text(encoding="utf-8"))

    for party in ("supplier", "buyer"):
        checked += 1
        extracted = pred[party]["gstin"]
        truth = label[party]["gstin"]

        is_wrong = extracted.strip().upper() != truth
        flagged = not is_valid_gstin(extracted)

        if is_wrong:
            wrong += 1
            if flagged:
                caught += 1
            print(f"{pred_file.stem} {party}: model said {extracted}, "
                  f"truth {truth} -> {'CAUGHT' if flagged else 'MISSED'}")
        elif flagged:
            false_alarms += 1

print(f"\nGSTINs checked:                {checked}")
print(f"Wrong GSTINs from the model:   {wrong}")
print(f"Caught by the Rust validator:  {caught}")
print(f"False alarms on correct ones:  {false_alarms}")