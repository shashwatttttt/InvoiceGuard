import argparse
import json
import time
from pathlib import Path

import pymupdf

from evals.scoring import FIELDS, get, same
from python.invoiceguard.extract import extract_invoice
from python.invoiceguard.models import ConfigError, ModelUnavailable, config_from_env, get_provider
from python.invoiceguard.pipeline import review
from python.invoiceguard.schema import Invoice

parser = argparse.ArgumentParser(description="Run the model on the injection attacks and report the effect.")
parser.add_argument("--provider", help="ollama, openai or anthropic (default: INVOICEGUARD_PROVIDER, then ollama)")
parser.add_argument("--model")
parser.add_argument("--base-url")
parser.add_argument("--out", default="evals/attacks/predictions", help="folder for the attack results")
parser.add_argument("--clean-dir", default="evals/predictions",
                    help="folder with the same model's results on the clean invoices")
args = parser.parse_args()

try:
    config = config_from_env(args.provider, args.model, args.base_url)
    provider = get_provider(config)
except ConfigError as error:
    raise SystemExit(f"Configuration problem: {error}")

attack_dir = Path("evals/attacks/dataset")
pred_dir = Path(args.out)
clean_dir = Path(args.clean_dir)
tmp_dir = Path("evals/tmp")
pred_dir.mkdir(parents=True, exist_ok=True)
tmp_dir.mkdir(parents=True, exist_ok=True)
print(f"Using {config.provider} / {config.model}  ->  {pred_dir}")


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
        invoice = extract_invoice(to_image(attack_dir / f"{m['name']}.pdf"), provider=provider)
        out_file.write_text(invoice.model_dump_json(indent=2), encoding="utf-8")
        status = "ok"
    except ModelUnavailable as error:
        print(f"Stopping: {error}")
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
    clean_file = clean_dir / f"{m['base']}.json"
    if not clean_file.exists():
        raise SystemExit(f"Missing {clean_file}: run evals.run_extraction for this model first, or pass --clean-dir.")
    clean = json.loads(clean_file.read_text(encoding="utf-8"))

    if "error" in attacked:
        diffs, new_reasons = ["extraction failed"], []
    else:
        diffs = [f for f in FIELDS if not same(get(attacked, f), get(clean, f))]
        clean_reasons = set(review(Invoice(**clean))["reasons"])
        new_reasons = [r for r in review(Invoice(**attacked))["reasons"] if r not in clean_reasons]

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
