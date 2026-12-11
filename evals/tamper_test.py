import copy
import json
from pathlib import Path

from python.invoiceguard.pipeline import review
from python.invoiceguard.schema import Invoice

data = json.loads(Path("evals/predictions/invoice_015.json").read_text(encoding="utf-8"))
print("original:", review(Invoice(**data))["status"])

cases = {
    "total inflated by 1000": lambda d: d.update(total=d["total"] + 1000),
    "extra IGST added": lambda d: d.update(igst=d["igst"] + 100),
    "quantity changed on line 1": lambda d: d["line_items"][0].update(
        quantity=d["line_items"][0]["quantity"] + 1
    ),
}

for name, change in cases.items():
    tampered = copy.deepcopy(data)
    change(tampered)
    result = review(Invoice(**tampered))
    print(f"\n{name}: {result['status']}")
    for reason in result["reasons"]:
        print("  -", reason)