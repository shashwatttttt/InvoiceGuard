from pydantic import BaseModel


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


class Invoice(BaseModel):
    invoice_number: str
    invoice_date: str
    supplier: Party
    buyer: Party
    line_items: list[LineItem]
    taxable_value: float
    cgst: float
    sgst: float
    igst: float
    total: float