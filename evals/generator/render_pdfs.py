import json
from pathlib import Path
from xml.sax.saxutils import escape

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

styles = getSampleStyleSheet()

# Three different looks, so the benchmark isn't just one layout
TEMPLATES = [
    {"title": "TAX INVOICE", "color": colors.HexColor("#333333"),
     "side_by_side": True, "total_label": "Total", "align": "RIGHT"},
    {"title": "Invoice", "color": colors.HexColor("#1f4e79"),
     "side_by_side": False, "total_label": "Grand Total", "align": "RIGHT"},
    {"title": "TAX INVOICE (ORIGINAL)", "color": colors.HexColor("#7a1f1f"),
     "side_by_side": True, "total_label": "Amount Payable", "align": "LEFT"},
]


def party_block(title, party):
    text = (
        f"<b>{title}</b><br/>{escape(party['name'])}<br/>"
        f"{escape(party['address'])}<br/>State: {party['state']}<br/>"
        f"GSTIN: {party['gstin']}"
    )
    return Paragraph(text, styles["Normal"])


def items_table(inv, header_color):
    rows = [["#", "Description", "Qty", "Rate", "Tax %", "Amount"]]
    for i, item in enumerate(inv["line_items"], 1):
        rows.append([
            i,
            Paragraph(escape(item["description"]), styles["Normal"]),
            item["quantity"],
            f"{item['rate']:.2f}",
            item["tax_rate"],
            f"{item['amount']:.2f}",
        ])
    table = Table(rows, colWidths=[10*mm, 80*mm, 15*mm, 25*mm, 15*mm, 30*mm], repeatRows=1)
    table.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), header_color),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("GRID", (0, 0), (-1, -1), 0.5, colors.grey),
        ("ALIGN", (2, 0), (-1, -1), "RIGHT"),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
    ]))
    return table


def totals_table(inv, total_label):
    rows = [["Taxable value (Rs.)", f"{inv['taxable_value']:.2f}"]]
    if inv["igst"]:
        rows.append(["IGST", f"{inv['igst']:.2f}"])
    else:
        rows.append(["CGST", f"{inv['cgst']:.2f}"])
        rows.append(["SGST", f"{inv['sgst']:.2f}"])
    rows.append([f"{total_label} (Rs.)", f"{inv['total']:.2f}"])
    table = Table(rows, colWidths=[50*mm, 35*mm])
    table.setStyle(TableStyle([
        ("ALIGN", (1, 0), (1, -1), "RIGHT"),
        ("LINEABOVE", (0, -1), (-1, -1), 1, colors.black),
        ("FONTNAME", (0, -1), (-1, -1), "Helvetica-Bold"),
    ]))
    return table


def build(inv, path, tpl):
    doc = SimpleDocTemplate(str(path), pagesize=A4, leftMargin=15*mm,
                            rightMargin=15*mm, topMargin=15*mm, bottomMargin=15*mm)
    story = [
        Paragraph(tpl["title"], styles["Title"]),
        Paragraph(f"Invoice No: {inv['invoice_number']} &nbsp;&nbsp; "
                  f"Date: {inv['invoice_date']}", styles["Normal"]),
        Spacer(1, 8*mm),
    ]
    supplier = party_block("From", inv["supplier"])
    buyer = party_block("Bill To", inv["buyer"])
    if tpl["side_by_side"]:
        story.append(Table([[supplier, buyer]], colWidths=[90*mm, 90*mm]))
    else:
        story += [supplier, Spacer(1, 4*mm), buyer]

    story += [Spacer(1, 8*mm), items_table(inv, tpl["color"]), Spacer(1, 6*mm)]
    totals = totals_table(inv, tpl["total_label"])
    totals.hAlign = tpl["align"]
    story.append(totals)
    doc.build(story)


labels_dir = Path("evals/labels")
out_dir = Path("evals/invoices")
out_dir.mkdir(parents=True, exist_ok=True)

for i, label_file in enumerate(sorted(labels_dir.glob("invoice_*.json"))):
    inv = json.loads(label_file.read_text(encoding="utf-8"))
    pdf_path = out_dir / f"{label_file.stem}.pdf"
    build(inv, pdf_path, TEMPLATES[i % len(TEMPLATES)])

print("done: PDFs written to evals/invoices")