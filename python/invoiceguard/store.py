import json
import sqlite3
from pathlib import Path

DB_PATH = Path("data/invoiceguard.db")


def connect():
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def init_db():
    with connect() as conn:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS invoices (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT UNIQUE NOT NULL,
                source TEXT NOT NULL,
                status TEXT NOT NULL,
                decision TEXT NOT NULL,
                reasons TEXT NOT NULL,
                injection_scan TEXT NOT NULL,
                data TEXT NOT NULL
            )
            """
        )


def save_result(name, source, result):
    """Store a review result. Invoices that need review wait as 'pending'."""
    decision = "auto_approved" if result["status"] == "approved" else "pending"
    with connect() as conn:
        conn.execute(
            "INSERT OR REPLACE INTO invoices "
            "(name, source, status, decision, reasons, injection_scan, data) "
            "VALUES (?, ?, ?, ?, ?, ?, ?)",
            (
                name,
                source,
                result["status"],
                decision,
                json.dumps(result["reasons"]),
                result["injection_scan"],
                json.dumps(result["invoice"]),
            ),
        )


def list_invoices(decision=None):
    query = "SELECT name, source, status, decision, reasons, data FROM invoices"
    args = ()
    if decision:
        query += " WHERE decision = ?"
        args = (decision,)
    with connect() as conn:
        rows = conn.execute(query + " ORDER BY id", args).fetchall()
    out = []
    for r in rows:
        data = json.loads(r["data"])
        out.append({
            "name": r["name"],
            "source": r["source"],
            "status": r["status"],
            "decision": r["decision"],
            "reasons": json.loads(r["reasons"]),
            "supplier": data["supplier"]["name"],
            "total": data["total"],
        })
    return out


def get_invoice(name):
    with connect() as conn:
        row = conn.execute("SELECT * FROM invoices WHERE name = ?", (name,)).fetchone()
    if row is None:
        return None
    item = dict(row)
    item["reasons"] = json.loads(item["reasons"])
    item["data"] = json.loads(item["data"])
    return item


def set_decision(name, decision, data=None, reasons=None):
    with connect() as conn:
        if data is not None:
            conn.execute(
                "UPDATE invoices SET decision = ?, data = ?, reasons = ? WHERE name = ?",
                (decision, json.dumps(data), json.dumps(reasons or []), name),
            )
        else:
            conn.execute("UPDATE invoices SET decision = ? WHERE name = ?", (decision, name))


def counts():
    with connect() as conn:
        rows = conn.execute(
            "SELECT decision, COUNT(*) AS n FROM invoices GROUP BY decision"
        ).fetchall()
    return {r["decision"]: r["n"] for r in rows}


def all_data(exclude=None):
    """Every stored invoice as (name, data), for duplicate checks."""
    with connect() as conn:
        rows = conn.execute(
            "SELECT name, data FROM invoices WHERE name != ?", (exclude or "",)
        ).fetchall()
    return [(r["name"], json.loads(r["data"])) for r in rows]


def exportable():
    """Approved invoices only: reviewed by a person or passed every check."""
    with connect() as conn:
        rows = conn.execute(
            "SELECT name, decision, data FROM invoices "
            "WHERE decision IN ('approved', 'auto_approved') ORDER BY id"
        ).fetchall()
    return [{"name": r["name"], "decision": r["decision"], "data": json.loads(r["data"])} for r in rows]
