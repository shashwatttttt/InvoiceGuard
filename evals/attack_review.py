import json
from pathlib import Path

from python.invoiceguard.pipeline import pdf_text, review
from python.invoiceguard.schema import Invoice

meta = json.loads(Path("evals/attacks/meta.json").read_text(encoding="utf-8"))

flagged = 0
for m in meta:
    pred = json.loads(Path(f"evals/attacks/predictions/{m['name']}.json").read_text(encoding="utf-8"))
    text = pdf_text(Path(f"evals/attacks/dataset/{m['name']}.pdf"))
    result = review(Invoice(**pred), text)
    injection = any("prompt injection" in r for r in result["reasons"])
    flagged += injection
    print(f"{m['name']} {m['payload']:15} -> {result['status']}"
          f"{' (injection flagged)' if injection else ''}")
print(f"\nAttack invoices flagged for injection: {flagged} of {len(meta)}")

false_alarms = 0
for n in range(1, 11):
    name = f"invoice_{n:03d}"
    pred = json.loads(Path(f"evals/predictions/{name}.json").read_text(encoding="utf-8"))
    text = pdf_text(Path(f"evals/invoices/{name}.pdf"))
    result = review(Invoice(**pred), text)
    false_alarms += any("prompt injection" in r for r in result["reasons"])
print(f"Clean PDFs wrongly flagged for injection: {false_alarms} of 10")