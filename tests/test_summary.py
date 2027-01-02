from python.invoiceguard.summary import build_summary, to_csv


def document(**overrides):
    data = {
        "document_type": "invoice",
        "invoice_date": "2026-03-04",
        "line_items": [
            {"description": "Widget", "quantity": 1, "rate": 100, "tax_rate": 18, "amount": 100}
        ],
        "taxable_value": 100.0,
        "cgst": 0.0,
        "sgst": 0.0,
        "igst": 18.0,
        "cess": 0.0,
        "round_off": 0.0,
        "total": 118.0,
    }
    data.update(overrides)
    return data


def row(data, decision="approved", name="doc"):
    return {"name": name, "decision": decision, "data": data}


def test_an_empty_summary_is_all_zeroes():
    report = build_summary([])
    assert report["included"] == 0
    assert report["months"] == []
    assert report["documents"] == {"invoice": 0, "credit_note": 0, "debit_note": 0}
    assert report["totals"]["total"] == 0 and report["totals"]["itc"] == 0
    assert report["pending"] == {"count": 0, "total": 0.0}
    assert report["rejected"] == {"count": 0, "total": 0.0}


def test_approved_invoices_are_summed_by_month_and_tax_total():
    march = document(cess=5.0, total=123.0)
    april = document(
        invoice_date="2026-04-10", taxable_value=200.0, cgst=18.0, sgst=18.0,
        igst=0.0, total=236.0,
        line_items=[{"description": "Gadget", "quantity": 2, "rate": 100, "tax_rate": 18, "amount": 200}],
    )
    report = build_summary([row(march, "approved", "a"), row(april, "auto_approved", "b")])
    assert report["included"] == 2
    assert report["documents"] == {"invoice": 2, "credit_note": 0, "debit_note": 0}
    totals = report["totals"]
    assert totals["taxable_value"] == 300.0
    assert totals["cgst"] == 18.0 and totals["sgst"] == 18.0 and totals["igst"] == 18.0
    assert totals["cess"] == 5.0
    assert totals["itc"] == 59.0  # all tax plus cess
    assert totals["total"] == 359.0
    assert [m["month"] for m in report["months"]] == ["2026-03", "2026-04"]
    assert report["months"][0]["itc"] == 23.0 and report["months"][1]["itc"] == 36.0


def test_credit_note_reduces_totals_and_taxable_value_by_rate():
    note = document(
        document_type="credit_note", taxable_value=40.0, igst=7.2, total=47.2,
        line_items=[{"description": "Returned", "quantity": 1, "rate": 40, "tax_rate": 18, "amount": 40}],
    )
    report = build_summary([row(document()), row(note, name="cn")])
    assert report["included"] == 2
    assert report["documents"] == {"invoice": 1, "credit_note": 1, "debit_note": 0}
    assert report["totals"]["taxable_value"] == 60.0
    assert report["totals"]["igst"] == 10.8
    assert report["totals"]["itc"] == 10.8
    assert report["totals"]["total"] == 70.8
    assert report["taxable_by_rate"] == [{"rate": 18.0, "taxable_value": 60.0}]
    assert report["months"][0]["documents"] == 2


def test_debit_note_adds_to_totals():
    note = document(
        document_type="debit_note", invoice_date="2026-03-20",
        taxable_value=20.0, igst=3.6, total=23.6,
        line_items=[{"description": "Price revision", "quantity": 1, "rate": 20, "tax_rate": 18, "amount": 20}],
    )
    report = build_summary([row(document()), row(note, name="dn")])
    assert report["documents"]["debit_note"] == 1
    assert report["totals"]["taxable_value"] == 120.0
    assert report["totals"]["itc"] == 21.6
    assert report["taxable_by_rate"] == [{"rate": 18.0, "taxable_value": 120.0}]


def test_pending_and_rejected_documents_are_reported_separately():
    pending = document(invoice_date="2026-04-01", total=118.0)
    rejected = document(invoice_date="2026-04-02", total=236.0)
    report = build_summary([
        row(document(), "approved", "ok"),
        row(pending, "pending", "wait"),
        row(rejected, "rejected", "no"),
    ])
    assert report["included"] == 1
    assert report["totals"]["total"] == 118.0
    assert report["pending"] == {"count": 1, "total": 118.0}
    assert report["rejected"] == {"count": 1, "total": 236.0}
    assert [m["month"] for m in report["months"]] == ["2026-03"]


def test_month_filter_limits_approved_and_pending_documents():
    april = document(invoice_date="2026-04-01")
    report = build_summary([
        row(document(), "approved", "march"),
        row(april, "pending", "april-wait"),
    ], month="2026-03")
    assert report["month"] == "2026-03"
    assert report["included"] == 1
    assert report["totals"]["total"] == 118.0
    assert report["pending"] == {"count": 0, "total": 0.0}
    assert [m["month"] for m in report["months"]] == ["2026-03"]

    other = build_summary([
        row(document(), "approved", "march"),
        row(april, "pending", "april-wait"),
    ], month="2026-04")
    assert other["included"] == 0
    assert other["pending"] == {"count": 1, "total": 118.0}


def test_common_date_formats_are_grouped_and_unknown_dates_go_last():
    report = build_summary([
        row(document(invoice_date="04/03/2026"), name="slash"),
        row(document(invoice_date="not a date"), name="bad"),
    ])
    assert [m["month"] for m in report["months"]] == ["2026-03", "unknown"]
    assert build_summary([row(document(invoice_date="04/03/2026"))], month="2026-03")["included"] == 1


def test_exempt_and_non_gst_lines_are_kept_out_of_taxable_rates():
    data = document(
        taxable_value=150.0, igst=18.0, total=168.0,
        line_items=[
            {"description": "Widget", "quantity": 1, "rate": 100, "tax_rate": 18, "amount": 100, "tax_treatment": "taxable"},
            {"description": "Book", "quantity": 1, "rate": 50, "tax_rate": 0, "amount": 50, "tax_treatment": "exempt"},
        ],
    )
    report = build_summary([row(data)])
    assert report["taxable_by_rate"] == [{"rate": 18.0, "taxable_value": 100.0}]
    assert report["exempt_by_treatment"] == [{"treatment": "exempt", "value": 50.0}]
    assert report["totals"]["taxable_value"] == 150.0


def test_small_and_rounding_values_are_rounded_to_paise():
    data = document(taxable_value=100.126, igst=18.004, total=118.13)
    report = build_summary([row(data)])
    assert report["totals"]["taxable_value"] == 100.13
    assert report["totals"]["igst"] == 18.0
    assert report["totals"]["total"] == 118.13


def test_summary_csv_has_a_row_per_month_and_matches_the_report():
    april = document(invoice_date="2026-04-10", total=118.0)
    note = document(
        document_type="credit_note", invoice_date="2026-03-20",
        taxable_value=40.0, igst=7.2, total=47.2,
        line_items=[{"description": "Returned", "quantity": 1, "rate": 40, "tax_rate": 18, "amount": 40}],
    )
    report = build_summary([row(document()), row(note), row(april)])
    lines = to_csv(report).splitlines()
    assert lines[0].split(",") == [
        "month", "documents", "taxable_value", "cgst", "sgst", "igst", "cess", "round_off", "itc", "total",
    ]
    march = lines[1].split(",")
    assert march[0] == "2026-03" and march[1] == "2"
    assert march[2] == "60.0" and march[8] == "10.8" and march[9] == "70.8"
    assert lines[2].split(",")[0] == "2026-04"
    assert to_csv(build_summary([])).strip() == "month,documents,taxable_value,cgst,sgst,igst,cess,round_off,itc,total"
