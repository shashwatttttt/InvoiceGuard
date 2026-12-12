from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse
from pydantic import BaseModel, ValidationError

from python.invoiceguard import store
from python.invoiceguard.pipeline import review
from python.invoiceguard.schema import Invoice

app = FastAPI(title="InvoiceGuard")
WEB = Path(__file__).parent / "web"
ALLOWED = {"pending", "auto_approved", "approved", "rejected"}
store.init_db()


class DecisionBody(BaseModel):
    decision: str
    data: dict | None = None


class RecheckBody(BaseModel):
    data: dict


def combined_reasons(item, data):
    """Keep the injection flag (it needs the document text) and recompute the rest."""
    try:
        invoice = Invoice(**data)
    except ValidationError:
        raise HTTPException(422, "The edited invoice has invalid values")
    kept = [r for r in item["reasons"] if "prompt injection" in r or "possible duplicate" in r]
    return kept + review(invoice)["reasons"]


def find(name):
    item = store.get_invoice(name)
    if item is None:
        raise HTTPException(404, "Invoice not found")
    return item


@app.get("/")
def index():
    return FileResponse(WEB / "index.html")


@app.get("/api/invoices")
def invoices():
    return store.list_invoices()


@app.get("/api/invoices/{name}")
def invoice(name: str):
    return find(name)


@app.post("/api/invoices/{name}/recheck")
def recheck(name: str, body: RecheckBody):
    return {"reasons": combined_reasons(find(name), body.data)}


@app.post("/api/invoices/{name}/decision")
def decide(name: str, body: DecisionBody):
    if body.decision not in ALLOWED:
        raise HTTPException(400, "Unknown decision")
    item = find(name)
    reasons = None
    if body.data is not None:
        reasons = combined_reasons(item, body.data)
    store.set_decision(name, body.decision, body.data, reasons)
    return {"ok": True, "reasons": reasons if reasons is not None else item["reasons"]}