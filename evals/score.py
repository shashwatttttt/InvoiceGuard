import argparse

from evals.scoring import score_dir

parser = argparse.ArgumentParser(description="Per-field accuracy of a folder of predictions.")
parser.add_argument("--pred-dir", default="evals/predictions")
args = parser.parse_args()

result = score_dir(args.pred_dir)

for group, g in result["groups"].items():
    if g["total"]:
        print(f"{group:12} {g['correct'] / g['total']:6.1%}  ({g['correct']}/{g['total']} fields, "
              f"{g['failed']} failed, {g['missing']} not run)")
    else:
        print(f"{group:12} no predictions yet")

print("\nPer field (all groups):")
for field, (correct, total) in result["fields"].items():
    if total:
        print(f"  {field:16} {correct / total:6.1%}")
