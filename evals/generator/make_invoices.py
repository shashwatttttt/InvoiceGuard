import json
import random
import string
from pathlib import Path

from faker import Faker

random.seed(42)      # same output every run, so results are reproducible
Faker.seed(42)
fake = Faker("en_IN")

CHARSET = "0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ"

STATES = {
    "Delhi": "07",
    "Haryana": "06",
    "Uttar Pradesh": "09",
    "Gujarat": "24",
    "Maharashtra": "27",
    "Karnataka": "29",
    "Tamil Nadu": "33",
    "Telangana": "36",
}


def gstin_checksum(first14):
    """Return the 15th character of a GSTIN, given the first 14."""
    total = 0
    for i, char in enumerate(first14):
        value = CHARSET.index(char)
        factor = 1 if i % 2 == 0 else 2
        product = value * factor
        total += product // 36 + product % 36
    return CHARSET[(36 - total % 36) % 36]


def make_gstin(state_code):
    letters = "".join(random.choices(string.ascii_uppercase, k=5))
    digits = "".join(random.choices(string.digits, k=4))
    last_letter = random.choice(string.ascii_uppercase)
    entity = random.choice("123456789")
    base = state_code + letters + digits + last_letter + entity + "Z"
    return base + gstin_checksum(base)


def make_party(state=None):
    state = state or random.choice(list(STATES))
    return {
        "name": fake.company(),
        "address": fake.address().replace("\n", ", "),
        "state": state,
        "gstin": make_gstin(STATES[state]),
    }


def make_line_items():
    items = []
    for _ in range(random.randint(2, 5)):
        quantity = random.randint(1, 20)
        rate = round(random.uniform(100, 5000), 2)
        items.append({
            "description": fake.catch_phrase(),
            "quantity": quantity,
            "rate": rate,
            "tax_rate": random.choice([5, 12, 18, 28]),
            "amount": round(quantity * rate, 2),
        })
    return items


def make_invoice(number):
    supplier = make_party()
    # half the invoices are within one state (CGST+SGST), half across states (IGST)
    same_state = random.random() < 0.5
    buyer = make_party(supplier["state"] if same_state else None)
    same_state = supplier["state"] == buyer["state"]

    items = make_line_items()
    taxable = round(sum(item["amount"] for item in items), 2)
    tax = sum(item["amount"] * item["tax_rate"] / 100 for item in items)

    if same_state:
        cgst = sgst = round(tax / 2, 2)
        igst = 0.0
    else:
        cgst = sgst = 0.0
        igst = round(tax, 2)

    return {
        "invoice_number": f"INV-{number:03d}",
        "invoice_date": fake.date_between("-1y", "today").isoformat(),
        "supplier": supplier,
        "buyer": buyer,
        "line_items": items,
        "taxable_value": taxable,
        "cgst": cgst,
        "sgst": sgst,
        "igst": igst,
        "total": round(taxable + cgst + sgst + igst, 2),
    }


# Self-test: a known real-format GSTIN must produce the checksum "V"
assert gstin_checksum("27AAPFU0939F1Z") == "V"

labels_dir = Path("evals/labels")
labels_dir.mkdir(parents=True, exist_ok=True)

for n in range(1, 31):
    invoice = make_invoice(n)
    out_file = labels_dir / f"invoice_{n:03d}.json"
    out_file.write_text(json.dumps(invoice, indent=2), encoding="utf-8")

print("done: 10 invoices written")