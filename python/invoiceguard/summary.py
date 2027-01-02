"""Purchase-register summary for approved GST documents.

Approved and auto-approved invoices add to the totals; supplier credit notes
subtract from them and debit notes add. Pending and rejected documents are
reported separately so they never inflate input tax credit.
"""
import csv
import io
from collections import defaultdict

from python.invoiceguard.checks import parse_date

MONEY_FIELDS = (
    "taxable_value", "cgst", "sgst", "igst", "cess", "round_off", "total",
)
CSV_COLUMNS = ("month", "documents", "taxable_value", "cgst", "sgst", "igst", "cess", "round_off", "itc", "total")


def _money(value):
    return round(float(value or 0), 2)


def _month_of(date_text):
    parsed = parse_date(date_text)
    return parsed.strftime("%Y-%m") if parsed else "unknown"


def _empty_bucket():
    bucket = {field: 0.0 for field in MONEY_FIELDS}
    bucket["itc"] = 0.0
    bucket["documents"] = 0
    return bucket


def _add_document(bucket, data, sign):
    for field in MONEY_FIELDS:
        bucket[field] += sign * float(data.get(field) or 0)
    bucket["itc"] += sign * sum(
        float(data.get(field) or 0) for field in ("cgst", "sgst", "igst", "cess")
    )
    bucket["documents"] += 1


def _round_bucket(bucket):
    return {
        key: (int(value) if key == "documents" else _money(value))
        for key, value in bucket.items()
    }


def build_summary(items, month=None):
    """Summarise stored invoice rows ({name, decision, data}), optionally for one YYYY-MM."""
    approved = _empty_bucket()
    months = {}
    by_rate = defaultdict(float)
    by_treatment = defaultdict(float)
    documents = {"invoice": 0, "credit_note": 0, "debit_note": 0}
    pending = {"count": 0, "total": 0.0}
    rejected = {"count": 0, "total": 0.0}
    included = 0

    for item in items:
        data = item.get("data") or {}
        decision = item.get("decision")
        month_key = _month_of(data.get("invoice_date"))
        if month and month_key != month:
            continue

        if decision == "pending":
            pending["count"] += 1
            pending["total"] += float(data.get("total") or 0)
            continue
        if decision == "rejected":
            rejected["count"] += 1
            rejected["total"] += float(data.get("total") or 0)
            continue
        if decision not in ("approved", "auto_approved"):
            continue

        document_type = data.get("document_type") or "invoice"
        # A supplier credit note reduces purchases and input tax credit.
        sign = -1 if document_type == "credit_note" else 1
        included += 1
        documents[document_type] = documents.get(document_type, 0) + 1

        bucket = months.setdefault(month_key, _empty_bucket())
        _add_document(bucket, data, sign)
        _add_document(approved, data, sign)

        for line in data.get("line_items") or []:
            treatment = line.get("tax_treatment") or "taxable"
            amount = sign * float(line.get("amount") or 0)
            if treatment == "taxable":
                by_rate[float(line.get("tax_rate") or 0)] += amount
            else:
                by_treatment[treatment] += amount

    return {
        "month": month or "",
        "included": included,
        "documents": documents,
        "totals": _round_bucket(approved),
        "months": [
            {"month": key, **_round_bucket(months[key])}
            for key in sorted(months)
        ],
        "taxable_by_rate": [
            {"rate": rate, "taxable_value": _money(value)}
            for rate, value in sorted(by_rate.items())
            if abs(value) >= 0.005
        ],
        "exempt_by_treatment": [
            {"treatment": treatment, "value": _money(value)}
            for treatment, value in sorted(by_treatment.items())
            if abs(value) >= 0.005
        ],
        "pending": {"count": pending["count"], "total": _money(pending["total"])},
        "rejected": {"count": rejected["count"], "total": _money(rejected["total"])},
    }


def to_csv(report):
    """One row per month from a build_summary() report, ready for a spreadsheet."""
    buffer = io.StringIO()
    writer = csv.DictWriter(buffer, fieldnames=list(CSV_COLUMNS), extrasaction="ignore")
    writer.writeheader()
    for month in report.get("months", []):
        writer.writerow(month)
    return buffer.getvalue()
