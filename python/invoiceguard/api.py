import base64
import hashlib
import importlib.util
import os
import re
import secrets
import uuid
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, File, HTTPException, Request, UploadFile
from fastapi.responses import FileResponse, JSONResponse, Response
from pydantic import BaseModel, ValidationError

from python.invoiceguard import export, store
from python.invoiceguard.jobs import JobRunner
from python.invoiceguard.models import ConfigError, config_from_env, load_env
from python.invoiceguard.pipeline import review
from python.invoiceguard.schema import Invoice

WEB = Path(__file__).parent / "web"
ALLOWED = {"pending", "auto_approved", "approved", "rejected"}


@asynccontextmanager
async def lifespan(app):
    load_env()
    store.init_db()
    runner = None
    if os.environ.get("INVOICEGUARD_WORKER", "on").lower() != "off":
        runner = JobRunner()
        runner.start()
    yield
    if runner:
        runner.stop()


app = FastAPI(title="InvoiceGuard", lifespan=lifespan)


# ------------------------------------------------------------ settings

def max_upload_mb():
    try:
        return float(os.environ.get("INVOICEGUARD_MAX_UPLOAD_MB", "15"))
    except ValueError:
        return 15.0


def uploads_dir():
    path = store.DATA_DIR / "uploads"
    path.mkdir(parents=True, exist_ok=True)
    return path


# ------------------------------------------------- login and size limits

def login_ok(request):
    user, password = os.environ.get("INVOICEGUARD_USER", ""), os.environ.get("INVOICEGUARD_PASSWORD", "")
    header = request.headers.get("authorization", "")
    if not header.lower().startswith("basic "):
        return False
    try:
        given_user, _, given_password = base64.b64decode(header[6:]).decode("utf-8").partition(":")
    except Exception:
        return False
    # Both comparisons always run, and take the same time however much of the guess is right.
    user_ok = secrets.compare_digest(given_user.encode(), user.encode())
    password_ok = secrets.compare_digest(given_password.encode(), password.encode())
    return user_ok and password_ok


@app.middleware("http")
async def guard_requests(request: Request, call_next):
    login_required = bool(os.environ.get("INVOICEGUARD_USER") and os.environ.get("INVOICEGUARD_PASSWORD"))
    if login_required and request.url.path != "/health" and not login_ok(request):
        return Response(
            "Login required",
            status_code=401,
            headers={"WWW-Authenticate": 'Basic realm="InvoiceGuard"'},
        )

    if request.method == "POST" and request.url.path == "/api/upload":
        # Reject oversized uploads before the body is read. The extra 1 MB is the multipart envelope.
        limit = int(max_upload_mb() * 1024 * 1024) + 1024 * 1024
        length = request.headers.get("content-length", "")
        if not length.isdigit():
            return JSONResponse({"detail": "A Content-Length header is required"}, status_code=411)
        if int(length) > limit:
            return JSONResponse({"detail": f"File is larger than {max_upload_mb():g} MB"}, status_code=413)

    return await call_next(request)


# ------------------------------------------------------------ helpers

class DecisionBody(BaseModel):
    decision: str
    data: dict | None = None


class RecheckBody(BaseModel):
    data: dict


def combined_reasons(item, data):
    """Keep the flags that need the document text or history, and recompute the rest."""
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


def original_media(path):
    """Media type and viewer kind for a stored original, or (None, None) if unsupported."""
    kind = {".pdf": ("application/pdf", "pdf"), ".png": ("image/png", "image"), ".jpg": ("image/jpeg", "image")}
    return kind.get(Path(path).suffix.lower(), (None, None))


def original_info(name):
    """Where the original document is, if this invoice came from an upload and the file still exists."""
    path = store.original_for_invoice(name)
    if not path:
        return None
    file = Path(path)
    _media, kind = original_media(file)
    if kind is None or not file.is_file():
        return None
    return {"url": f"/api/invoices/{name}/original", "kind": kind}


def actor_of(request):
    """Who made this request: the logged-in Basic user, or 'local' when no login is set."""
    user = os.environ.get("INVOICEGUARD_USER", "")
    header = request.headers.get("authorization", "")
    if user and header.lower().startswith("basic "):
        try:
            given = base64.b64decode(header[6:]).decode("utf-8").partition(":")[0]
            if secrets.compare_digest(given.encode(), user.encode()):
                return given
        except Exception:
            pass
    return "local"


def public_job(job):
    return {k: job[k] for k in ("id", "filename", "state", "error", "invoice_name", "created_at", "finished_at")}


def display_name(name):
    """A safe name to show. It is never used to build a file path."""
    name = Path((name or "upload").replace("\\", "/")).name
    name = re.sub(r"[\x00-\x1f\x7f]", "", name).strip()
    return (name or "upload")[:100]


def sniff(data):
    """Decide the file type from its first bytes, never from the name or the declared type."""
    if data.startswith(b"%PDF-"):
        return ".pdf"
    if data.startswith(b"\x89PNG\r\n\x1a\n"):
        return ".png"
    if data.startswith(b"\xff\xd8\xff"):
        return ".jpg"
    return None


# ------------------------------------------------------------- routes

@app.get("/health")
def health():
    return {"status": "ok"}


@app.get("/")
def index():
    return FileResponse(WEB / "index.html")


@app.get("/api/status")
def status():
    try:
        config = config_from_env()
        provider, model = config.provider, config.model
    except ConfigError as error:
        provider, model = "not configured", str(error)
    return {
        "provider": provider,
        "model": model,
        "ocr": importlib.util.find_spec("rapidocr_onnxruntime") is not None,
        "jobs": store.job_counts(),
        "max_upload_mb": max_upload_mb(),
    }


@app.get("/api/invoices")
def invoices():
    return store.list_invoices()


@app.get("/api/invoices/{name}")
def invoice(name: str):
    item = find(name)
    item["original"] = original_info(name)
    return item


@app.get("/api/invoices/{name}/original")
def original(name: str):
    find(name)
    path = store.original_for_invoice(name)
    if not path:
        raise HTTPException(404, "This invoice has no original file")
    file = Path(path)
    media, _kind = original_media(file)
    if media is None or not file.is_file():
        raise HTTPException(404, "The original file is not available")
    return FileResponse(file, media_type=media, headers={"X-Content-Type-Options": "nosniff"})


@app.post("/api/invoices/{name}/recheck")
def recheck(name: str, body: RecheckBody):
    return {"reasons": combined_reasons(find(name), body.data)}


@app.get("/api/audit")
def audit(invoice: str = "", limit: int = 100):
    return store.list_audit(limit=max(1, min(limit, 500)), invoice_name=invoice or None)


@app.post("/api/invoices/{name}/decision")
def decide(name: str, body: DecisionBody, request: Request):
    if body.decision not in ALLOWED:
        raise HTTPException(400, "Unknown decision")
    item = find(name)
    reasons = None
    if body.data is not None:
        reasons = combined_reasons(item, body.data)
    store.set_decision(name, body.decision, body.data, reasons)
    store.add_audit(actor_of(request), body.decision, name, "fields edited" if body.data is not None else "")
    return {"ok": True, "reasons": reasons if reasons is not None else item["reasons"]}


@app.post("/api/upload", status_code=202)
async def upload(request: Request, file: UploadFile = File(...)):
    limit = int(max_upload_mb() * 1024 * 1024)
    data = await file.read(limit + 1)
    if len(data) > limit:
        raise HTTPException(413, f"File is larger than {max_upload_mb():g} MB")
    extension = sniff(data)
    if extension is None:
        raise HTTPException(415, "Only PDF, PNG and JPEG files are accepted")

    digest = hashlib.sha256(data).hexdigest()
    existing = store.find_job_by_hash(digest)
    if existing:
        return JSONResponse({**public_job(existing), "duplicate": True}, status_code=200)

    job_id = uuid.uuid4().hex
    path = uploads_dir() / f"{job_id}{extension}"  # the stored name is ours, not the client's
    path.write_bytes(data)
    store.create_job(job_id, display_name(file.filename), str(path), digest)
    store.add_audit(actor_of(request), "uploaded", "", f"{display_name(file.filename)} (job {job_id[:8]})")
    return {**public_job(store.get_job(job_id)), "duplicate": False}


@app.get("/api/jobs")
def jobs():
    return [public_job(j) for j in store.list_jobs()]


@app.get("/api/jobs/{job_id}")
def job(job_id: str):
    found = store.get_job(job_id)
    if found is None:
        raise HTTPException(404, "Job not found")
    return public_job(found)


@app.post("/api/jobs/{job_id}/retry")
def retry(job_id: str, request: Request):
    job = store.get_job(job_id)
    if job is None:
        raise HTTPException(404, "Job not found")
    if not store.requeue_job(job_id):
        raise HTTPException(409, "Only failed jobs can be retried")
    store.add_audit(actor_of(request), "retry", job["invoice_name"], f"job {job_id[:8]}")
    return public_job(store.get_job(job_id))


@app.get("/api/export/{fmt}")
def export_invoices(fmt: str, company: str = "Your Company"):
    items = store.exportable()
    if fmt == "csv":
        body, media, ext = export.to_csv(items), "text/csv", "csv"
    elif fmt == "json":
        body, media, ext = export.to_json(items), "application/json", "json"
    elif fmt == "tally":
        body, _skipped = export.to_tally_xml(items, company)
        media, ext = "application/xml", "xml"
    else:
        raise HTTPException(404, "Unknown export format")
    return Response(
        body,
        media_type=media,
        headers={"Content-Disposition": f'attachment; filename="invoiceguard-{fmt}.{ext}"'},
    )
