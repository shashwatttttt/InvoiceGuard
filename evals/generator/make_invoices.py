import json
from pathlib import Path

from faker import Faker

fake = Faker("en_IN")  # Indian-style names and addresses

# Build one fake company as a dictionary
invoice = {
    "invoice_number": "INV-001",
    "supplier": {
        "name": fake.company(),
        "address": fake.address().replace("\n", ", "),
    },
}

# Save it as the first answer-key file
labels_dir = Path("evals/labels")
labels_dir.mkdir(parents=True, exist_ok=True)

out_file = labels_dir / "invoice_001.json"
out_file.write_text(json.dumps(invoice, indent=2), encoding="utf-8")

print("done")