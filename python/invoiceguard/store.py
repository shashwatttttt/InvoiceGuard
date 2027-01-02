import json
import os
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path

# Where the database and uploaded files live. Docker sets this to /data.
DATA_DIR = Path(os.environ.get("INVOICEGUARD_DATA_DIR", "data"))
DB_PATH = DATA_DIR / "invoiceguard.db"


@contextmanager
def connect():
    """Open the database, commit on success and always close it."""
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(DB_PATH, timeout=30)
    conn.row_factory = sqlite3.Row
    try:
        with conn:
            yield conn
    finally:
        conn.close()


def now():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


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
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS jobs (
                id TEXT PRIMARY KEY,
                filename TEXT NOT NULL,
                stored_path TEXT NOT NULL,
                sha256 TEXT NOT NULL,
                state TEXT NOT NULL,
                error TEXT NOT NULL DEFAULT '',
                invoice_name TEXT NOT NULL DEFAULT '',
                invoice_names TEXT NOT NULL DEFAULT '',
                created_at TEXT NOT NULL,
                finished_at TEXT NOT NULL DEFAULT ''
            )
            """
        )
        job_columns = {row["name"] for row in conn.execute("PRAGMA table_info(jobs)")}
        if "invoice_names" not in job_columns:
            # Existing databases from before batch PDFs: add the column in place.
            conn.execute("ALTER TABLE jobs ADD COLUMN invoice_names TEXT NOT NULL DEFAULT ''")
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS audit (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                at TEXT NOT NULL,
                actor TEXT NOT NULL,
                action TEXT NOT NULL,
                invoice_name TEXT NOT NULL DEFAULT '',
                detail TEXT NOT NULL DEFAULT ''
            )
            """
        )
        conn.execute("CREATE INDEX IF NOT EXISTS idx_audit_invoice ON audit(invoice_name)")
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS users (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                email TEXT UNIQUE NOT NULL,
                name TEXT NOT NULL,
                password_hash TEXT NOT NULL,
                role TEXT NOT NULL CHECK (role IN ('owner', 'reviewer')),
                active INTEGER NOT NULL DEFAULT 1,
                created_at TEXT NOT NULL
            )
            """
        )
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS sessions (
                token_hash TEXT PRIMARY KEY,
                user_id INTEGER NOT NULL,
                created_at TEXT NOT NULL,
                expires_at TEXT NOT NULL,
                FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
            )
            """
        )
        conn.execute("CREATE INDEX IF NOT EXISTS idx_sessions_user ON sessions(user_id)")


# ---------------------------------------------------------------- invoices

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
            "document_type": data.get("document_type", "invoice"),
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


def original_for_invoice(name):
    """The stored path of the uploaded file this invoice was made from, if any.

    Invoices loaded from the benchmark or seed scripts have no job, so they
    have no original file. The path comes from the database (written by us),
    never from the client. A batch PDF can produce several invoices, so check
    every name in the job's invoice_names list as well as the first name.
    """
    with connect() as conn:
        rows = conn.execute(
            "SELECT stored_path, invoice_name, invoice_names FROM jobs "
            "WHERE state = 'done' ORDER BY rowid DESC"
        ).fetchall()
    for row in rows:
        if row["invoice_name"] == name:
            return row["stored_path"]
        try:
            names = json.loads(row["invoice_names"] or "[]")
        except (TypeError, ValueError):
            names = []
        if isinstance(names, list) and name in names:
            return row["stored_path"]
    return None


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


def all_invoices():
    """Every stored invoice with its decision, for the purchase summary."""
    with connect() as conn:
        rows = conn.execute(
            "SELECT name, decision, data FROM invoices ORDER BY id"
        ).fetchall()
    return [{"name": r["name"], "decision": r["decision"], "data": json.loads(r["data"])} for r in rows]


# -------------------------------------------------------------------- jobs

def create_job(job_id, filename, stored_path, sha256):
    with connect() as conn:
        conn.execute(
            "INSERT INTO jobs (id, filename, stored_path, sha256, state, created_at) "
            "VALUES (?, ?, ?, ?, 'queued', ?)",
            (job_id, filename, stored_path, sha256, now()),
        )


def get_job(job_id):
    with connect() as conn:
        row = conn.execute("SELECT * FROM jobs WHERE id = ?", (job_id,)).fetchone()
    return dict(row) if row else None


def find_job_by_hash(sha256):
    """The newest job for the same file that did not fail, so a repeat upload is recognised."""
    with connect() as conn:
        row = conn.execute(
            "SELECT * FROM jobs WHERE sha256 = ? AND state != 'failed' "
            "ORDER BY created_at DESC, rowid DESC LIMIT 1",
            (sha256,),
        ).fetchone()
    return dict(row) if row else None


def next_queued_job():
    with connect() as conn:
        row = conn.execute(
            "SELECT * FROM jobs WHERE state = 'queued' ORDER BY created_at, rowid LIMIT 1"
        ).fetchone()
    return dict(row) if row else None


def claim_job(job_id):
    """Mark a queued job as processing. False if someone else already took it."""
    with connect() as conn:
        cursor = conn.execute(
            "UPDATE jobs SET state = 'processing' WHERE id = ? AND state = 'queued'", (job_id,)
        )
    return cursor.rowcount == 1


def finish_job(job_id, state, error="", invoice_name="", invoice_names=None):
    if invoice_names is None:
        names = [invoice_name] if invoice_name else []
    else:
        names = list(invoice_names)
    with connect() as conn:
        conn.execute(
            "UPDATE jobs SET state = ?, error = ?, invoice_name = ?, invoice_names = ?, finished_at = ? "
            "WHERE id = ?",
            (state, error, invoice_name, json.dumps(names), now(), job_id),
        )


def requeue_job(job_id):
    with connect() as conn:
        cursor = conn.execute(
            "UPDATE jobs SET state = 'queued', error = '', finished_at = '' "
            "WHERE id = ? AND state = 'failed'",
            (job_id,),
        )
    return cursor.rowcount == 1


def reset_stuck_jobs():
    """After a crash or restart, jobs left 'processing' go back in the queue."""
    with connect() as conn:
        conn.execute("UPDATE jobs SET state = 'queued' WHERE state = 'processing'")


def list_jobs(limit=20):
    with connect() as conn:
        rows = conn.execute(
            "SELECT * FROM jobs ORDER BY created_at DESC, rowid DESC LIMIT ?", (limit,)
        ).fetchall()
    return [dict(r) for r in rows]


def job_counts():
    with connect() as conn:
        rows = conn.execute("SELECT state, COUNT(*) AS n FROM jobs GROUP BY state").fetchall()
    result = {"queued": 0, "processing": 0, "done": 0, "failed": 0}
    result.update({r["state"]: r["n"] for r in rows})
    return result


# -------------------------------------------------------------------- audit

def add_audit(actor, action, invoice_name="", detail=""):
    """Record who did what, so a business can show an approval trail."""
    with connect() as conn:
        conn.execute(
            "INSERT INTO audit (at, actor, action, invoice_name, detail) VALUES (?, ?, ?, ?, ?)",
            (now(), str(actor)[:100], str(action)[:50], str(invoice_name)[:100], str(detail)[:500]),
        )


def list_audit(limit=100, invoice_name=None):
    query = "SELECT id, at, actor, action, invoice_name, detail FROM audit"
    args = []
    if invoice_name:
        query += " WHERE invoice_name = ?"
        args.append(invoice_name)
    query += " ORDER BY id DESC LIMIT ?"
    args.append(limit)
    with connect() as conn:
        rows = conn.execute(query, args).fetchall()
    return [dict(r) for r in rows]


# -------------------------------------------------------------------- users

def create_user(email, name, password_hash, role="reviewer", active=True):
    with connect() as conn:
        cursor = conn.execute(
            "INSERT INTO users (email, name, password_hash, role, active, created_at) "
            "VALUES (?, ?, ?, ?, ?, ?)",
            (email, name, password_hash, role, 1 if active else 0, now()),
        )
        return cursor.lastrowid


def get_user(user_id):
    with connect() as conn:
        row = conn.execute("SELECT * FROM users WHERE id = ?", (user_id,)).fetchone()
    return dict(row) if row else None


def get_user_by_email(email):
    with connect() as conn:
        row = conn.execute("SELECT * FROM users WHERE email = ?", (email,)).fetchone()
    return dict(row) if row else None


def list_users():
    """All users without password hashes."""
    with connect() as conn:
        rows = conn.execute(
            "SELECT id, email, name, role, active, created_at FROM users ORDER BY id"
        ).fetchall()
    return [dict(r) for r in rows]


def user_count():
    with connect() as conn:
        return conn.execute("SELECT COUNT(*) FROM users").fetchone()[0]


def count_active_owners():
    with connect() as conn:
        return conn.execute(
            "SELECT COUNT(*) FROM users WHERE role = 'owner' AND active = 1"
        ).fetchone()[0]


def update_user(user_id, **changes):
    """Allowed changes: name, role, active. Password is set separately."""
    allowed = {"name", "role", "active"}
    fields = {k: v for k, v in changes.items() if k in allowed}
    if not fields:
        return
    if "active" in fields:
        fields["active"] = 1 if fields["active"] else 0
    assignments = ", ".join(f"{key} = ?" for key in fields)
    with connect() as conn:
        conn.execute(
            f"UPDATE users SET {assignments} WHERE id = ?", (*fields.values(), user_id)
        )
        if fields.get("active") == 0:
            conn.execute("DELETE FROM sessions WHERE user_id = ?", (user_id,))


def set_user_password(user_id, password_hash):
    """Replace the hash and sign the user out everywhere."""
    with connect() as conn:
        conn.execute("UPDATE users SET password_hash = ? WHERE id = ?", (password_hash, user_id))
        conn.execute("DELETE FROM sessions WHERE user_id = ?", (user_id,))


def set_user_active(user_id, active):
    with connect() as conn:
        conn.execute("UPDATE users SET active = ? WHERE id = ?", (1 if active else 0, user_id))
        if not active:
            conn.execute("DELETE FROM sessions WHERE user_id = ?", (user_id,))


# ----------------------------------------------------------------- sessions

def create_session(token_hash, user_id, expires_at):
    with connect() as conn:
        conn.execute("DELETE FROM sessions WHERE expires_at <= ?", (now(),))
        conn.execute(
            "INSERT INTO sessions (token_hash, user_id, created_at, expires_at) VALUES (?, ?, ?, ?)",
            (token_hash, user_id, now(), expires_at),
        )


def user_for_session(token_hash):
    """The active user for a non-expired session, or None."""
    with connect() as conn:
        row = conn.execute(
            "SELECT u.* FROM sessions s JOIN users u ON u.id = s.user_id "
            "WHERE s.token_hash = ? AND s.expires_at > ? AND u.active = 1",
            (token_hash, now()),
        ).fetchone()
    return dict(row) if row else None


def delete_session(token_hash):
    with connect() as conn:
        conn.execute("DELETE FROM sessions WHERE token_hash = ?", (token_hash,))
