"""Measure the injection guard on pictures: OCR the image, then run the guard on the text.

Run python -m evals.make_attack_images first. This needs no model, only OCR, so it is
quick (a few seconds per image).
"""
import json
import statistics
import time
from pathlib import Path

from python.invoiceguard.ocr import OcrUnavailable, ocr_text
from python.invoiceguard.pipeline import injection_rules

images_dir = Path("evals/attacks/images")
if not images_dir.exists():
    raise SystemExit("Run python -m evals.make_attack_images first.")

meta = json.loads(Path("evals/attacks/meta.json").read_text(encoding="utf-8"))
seconds = []


def scan(path):
    start = time.time()
    text = ocr_text(path)
    seconds.append(time.time() - start)
    return injection_rules(text, "ocr")


try:
    print("ATTACK IMAGES")
    results = {}
    for m in meta:
        kind = "faint" if m["faint"] else "visible"
        for effect in ("scan", "photo"):
            rules = scan(images_dir / f"{m['name']}_{effect}.jpg")
            hit, total = results.setdefault((kind, effect), [0, 0])
            results[(kind, effect)] = [hit + bool(rules), total + 1]
            print(f"{m['name']} {m['payload']:15} {kind:8} {effect:6} -> {rules or 'MISSED'}")

    print("\nCLEAN BENCHMARK SCANS AND PHOTOS")
    false_alarms = 0
    clean = sorted(Path("evals/dataset").glob("invoice_*.jpg"))
    for path in clean:
        rules = scan(path)
        if rules:
            false_alarms += 1
            print("FALSE ALARM", path.name, rules)
except OcrUnavailable as error:
    raise SystemExit(str(error))

print("\nRESULTS (OCR + guard)")
for (kind, effect), (hit, total) in results.items():
    print(f"  {kind:8} text in a {effect:5}: {hit} of {total} detected")
print(f"  clean scans and photos wrongly flagged: {false_alarms} of {len(clean)}")
print(f"  median OCR time per image: {statistics.median(seconds):.1f}s")
