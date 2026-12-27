import argparse
import json
import time
from pathlib import Path

import pymupdf

from python.invoiceguard.extract import extract_invoice
from python.invoiceguard.models import ConfigError, ModelUnavailable, config_from_env, get_provider

parser = argparse.ArgumentParser(description="Run the model over the benchmark dataset.")
parser.add_argument("--provider", help="ollama, openai or anthropic (default: INVOICEGUARD_PROVIDER, then ollama)")
parser.add_argument("--model", help="model name (default depends on the provider)")
parser.add_argument("--base-url", help="service address (default depends on the provider)")
parser.add_argument("--dataset", default="evals/dataset", help="folder of invoice files")
parser.add_argument("--out", default="evals/predictions", help="folder for the results")
args = parser.parse_args()

try:
    config = config_from_env(args.provider, args.model, args.base_url)
    provider = get_provider(config)
except ConfigError as error:
    raise SystemExit(f"Configuration problem: {error}")

dataset_dir = Path(args.dataset)
pred_dir = Path(args.out)
tmp_dir = Path("evals/tmp")
pred_dir.mkdir(parents=True, exist_ok=True)
tmp_dir.mkdir(parents=True, exist_ok=True)

# Remember which model produced these results, and how long each invoice took.
run_file = pred_dir / "_run.json"
run = json.loads(run_file.read_text(encoding="utf-8")) if run_file.exists() else {}
if run.get("model") and (run["provider"], run["model"]) != (config.provider, config.model):
    raise SystemExit(
        f"{pred_dir} already holds results from {run['provider']} / {run['model']}. "
        "Use a different --out folder so results are not mixed."
    )
run.update(provider=config.provider, model=config.model)
run.setdefault("seconds", {})
print(f"Using {config.provider} / {config.model}  ->  {pred_dir}")


def to_image(path):
    """Models read images, so turn a PDF's first page into a PNG."""
    if path.suffix.lower() != ".pdf":
        return path
    page = pymupdf.open(path)[0]
    pix = page.get_pixmap(matrix=pymupdf.Matrix(2, 2))
    out = tmp_dir / f"{path.stem}.png"
    pix.save(out)
    return out


files = sorted(p for p in dataset_dir.iterdir() if p.is_file())
for i, path in enumerate(files, 1):
    out_file = pred_dir / f"{path.stem}.json"
    if out_file.exists():
        print(f"[{i}/{len(files)}] {path.name}: already done, skipping")
        continue

    start = time.time()
    try:
        invoice = extract_invoice(to_image(path), provider=provider)
        out_file.write_text(invoice.model_dump_json(indent=2), encoding="utf-8")
        status = "ok"
    except ModelUnavailable as error:
        # Nothing is saved for this invoice, so it is retried on the next run.
        print(f"Stopping: {error}")
        break
    except Exception as error:
        out_file.write_text('{"error": "failed"}', encoding="utf-8")
        status = f"FAILED ({type(error).__name__})"
    elapsed = time.time() - start
    if status == "ok":
        run["seconds"][path.stem] = round(elapsed, 1)
    run_file.write_text(json.dumps(run, indent=2), encoding="utf-8")
    print(f"[{i}/{len(files)}] {path.name}: {status} in {elapsed:.0f}s")
