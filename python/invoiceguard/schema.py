from typing import Literal

from pydantic import BaseModel, field_validator

DocumentType = Literal["invoice", "credit_note", "debit_note"]
TaxTreatment = Literal["taxable", "exempt", "nil_rated", "non_gst"]

DOCUMENT_TYPES = {
    "invoice": "invoice",
    "tax_invoice": "invoice",
    "taxinvoice": "invoice",
    "credit_note": "credit_note",
    "credit": "credit_note",
    "cn": "credit_note",
    "debit_note": "debit_note",
    "debit": "debit_note",
    "dn": "debit_note",
}
TAX_TREATMENTS = {
    "taxable": "taxable",
    "exempt": "exempt",
    "exempted": "exempt",
    "exemption": "exempt",
    "nil_rated": "nil_rated",
    "nil": "nil_rated",
    "nil_rate": "nil_rated",
    "non_gst": "non_gst",
    "out_of_scope": "non_gst",
}


def _normalize(value, choices, default, field):
    if value is None:
        return default
    key = str(value).strip().lower().replace("-", "_").replace(" ", "_")
    if not key:
        return default
    if key in choices:
        return choices[key]
    raise ValueError(f"{field} must be one of: {', '.join(sorted(set(choices.values())))}")


class Party(BaseModel):
    name: str
    address: str
    state: str
    gstin: str


class LineItem(BaseModel):
    description: str
    quantity: float
    rate: float
    tax_rate: float
    amount: float
    # Discount given on the line. The amount is the net figure after discount.
    discount: float = 0.0
    # taxable: normal GST line. exempt / nil_rated / non_gst: no GST on this line.
    tax_treatment: TaxTreatment = "taxable"

    @field_validator("tax_treatment", mode="before")
    @classmethod
    def _tax_treatment(cls, value):
        return _normalize(value, TAX_TREATMENTS, "taxable", "tax_treatment")


class Invoice(BaseModel):
    # invoice: normal tax invoice. credit_note / debit_note: issued with reference
    # to an earlier invoice (original_invoice_number / original_invoice_date).
    document_type: DocumentType = "invoice"
    invoice_number: str
    invoice_date: str
    original_invoice_number: str = ""
    original_invoice_date: str = ""
    supplier: Party
    buyer: Party
    line_items: list[LineItem]
    taxable_value: float
    cgst: float
    sgst: float
    igst: float
    total: float
    # Optional charges on real invoices. Default to zero so older data stays valid.
    cess: float = 0.0
    round_off: float = 0.0

    @field_validator("document_type", mode="before")
    @classmethod
    def _document_type(cls, value):
        return _normalize(value, DOCUMENT_TYPES, "invoice", "document_type")
