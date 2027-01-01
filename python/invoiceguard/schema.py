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
    # Discount given on the line. The amount is the net figure after discount.
    discount: float = 0.0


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
    # Optional charges on real invoices. Default to zero so older data stays valid.
    cess: float = 0.0
    round_off: float = 0.0
