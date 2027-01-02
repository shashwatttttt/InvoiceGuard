import base64
import hashlib
import importlib.util
import json
import os
import re
import secrets
import sqlite3
import uuid
from contextlib import asynccontextmanager
from datetime import datetime, timedelta, timezone
from pathlib import Path

from fastapi import FastAPI, File, HTTPException, Request, UploadFile
from fastapi.responses import FileResponse, JSONResponse, Response
from pydantic import BaseModel, ValidationError

from python.invoiceguard import auth, export, store, summary
from python.invoiceguard.jobs import JobRunner
from python.invoiceguard.models import ConfigError, config_from_env, load_env
from python.invoiceguard.pipeline import review
from python.invoiceguard.schema import Invoice

WEB = Path(__file__).parent / "web"
ALLOWED = {"pending", "auto_approved", "approved", "rejected"}
# Routes that stay reachable before signing in. Everything else under the app
# (including /docs and /openapi.json) needs a session or Basic login once auth
# is configured.
PUBLIC_PATHS = {"/", "/health", "/api/auth/me", "/api/auth/login", "/api/auth/logout"}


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

def basic_env_configured():
    return bool(os.environ.get("INVOICEGUARD_USER") and os.environ.get("INVOICEGUARD_PASSWORD"))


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


def session_user(request):
    token = request.cookies.get(auth.SESSION_COOKIE)
    if not token:
        return None
    user = store.user_for_session(auth.token_hash(token))
    if user is None:
        return None
    return {
        "id": user["id"],
        "email": user["email"],
        "name": user["name"],
        "role": user["role"],
        "method": "session",
    }


def resolve_user(request):
    """The signed-in account: session cookie first, then the legacy shared Basic login."""
    user = session_user(request)
    if user is not None:
        return user
    if basic_env_configured() and login_ok(request):
        name = os.environ.get("INVOICEGUARD_USER", "")
        return {"id": None, "email": name, "name": name, "role": "owner", "method": "basic"}
    return None


def current_user(request):
    """The request's user. When no login is configured at all, everyone is the local owner."""
    return getattr(request.state, "user", None) or {
        "id": None,
        "email": "local",
        "name": "local",
        "role": "owner",
        "method": "open",
    }


def require_owner(request):
    user = current_user(request)
    if user["role"] != "owner":
        raise HTTPException(403, "Only an owner can manage users")
    return user


@app.middleware("http")
async def guard_requests(request: Request, call_next):
    auth_is_required = basic_env_configured() or store.user_count() > 0
    user = resolve_user(request) if auth_is_required else None
    request.state.user = user
    request.state.auth_required = auth_is_required
    path = request.url.path

    if auth_is_required and path not in PUBLIC_PATHS and user is None:
        if basic_env_configured():
            return Response(
                "Login required",
                status_code=401,
                headers={"WWW-Authenticate": 'Basic realm="InvoiceGuard"'},
            )
        return JSONResponse({"detail": "Login required"}, status_code=401)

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


class LoginBody(BaseModel):
    email: str
    password: str


class UserCreateBody(BaseModel):
    email: str
    name: str = ""
    password: str
    role: str = "reviewer"


class UserPatchBody(BaseModel):
    name: str | None = None
    role: str | None = None
    active: bool | None = None
    password: str | None = None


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
    """Who made this request: the session user, the shared Basic user, or 'local'."""
    user = getattr(request.state, "user", None)
    return (user or {}).get("email") or "local"


def public_user(user):
    return {
        "id": user.get("id"),
        "email": user["email"],
        "name": user["name"],
        "role": user["role"],
        "active": bool(user.get("active", True)),
        "created_at": user.get("created_at", ""),
    }


def public_job(job):
    out = {
        k: job[k]
        for k in ("id", "filename", "state", "error", "invoice_name", "created_at", "finished_at")
    }
    try:
        names = json.loads(job.get("invoice_names") or "[]")
    except (TypeError, ValueError):
        names = []
    if not isinstance(names, list):
        names = []
    if not names and job.get("invoice_name"):
        # Jobs stored before batch PDF support have only the single name.
        names = [job["invoice_name"]]
    out["invoice_names"] = names
    return out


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


# ------------------------------------------------------------- accounts

def cookie_is_secure(request):
    flag = os.environ.get("INVOICEGUARD_COOKIE_SECURE", "").lower()
    return request.url.scheme == "https" or flag in ("1", "true", "yes")


@app.get("/api/auth/me")
def auth_me(request: Request):
    user = getattr(request.state, "user", None)
    required = getattr(request.state, "auth_required", False)
    if user is not None:
        return {
            "authenticated": True,
            "auth_required": required,
            "method": user["method"],
            "user": {k: user[k] for k in ("id", "name", "email", "role")},
            "can_manage_users": user["role"] == "owner",
        }
    if basic_env_configured():
        # Ask the browser for the shared Basic login.
        return JSONResponse(
            {"detail": "Login required"},
            status_code=401,
            headers={"WWW-Authenticate": 'Basic realm="InvoiceGuard"'},
        )
    if required:
        return {"authenticated": False, "auth_required": True, "login": "session"}
    return {
        "authenticated": True,
        "auth_required": False,
        "method": "open",
        "user": {"id": None, "name": "local", "email": "local", "role": "owner"},
        "can_manage_users": True,
    }


@app.post("/api/auth/login")
def login(body: LoginBody, request: Request):
    try:
        email = auth.clean_email(body.email)
    except ValueError:
        email = str(body.email or "").strip().lower()[:254]
    password = body.password if isinstance(body.password, str) else ""
    user = store.get_user_by_email(email)
    if user is None:
        auth.burn_password_check(password[:auth.MAX_PASSWORD])
        raise HTTPException(401, "Invalid email or password")
    if len(password) > auth.MAX_PASSWORD or not auth.verify_password(password, user["password_hash"]):
        raise HTTPException(401, "Invalid email or password")
    if not user["active"]:
        raise HTTPException(401, "Invalid email or password")

    token, digest = auth.new_session_token()
    days = auth.session_days()
    expires = (datetime.now(timezone.utc) + timedelta(days=days)).isoformat(timespec="seconds")
    store.create_session(digest, user["id"], expires)
    store.add_audit(user["email"], "login")

    response = JSONResponse({"user": public_user(user)})
    response.set_cookie(
        auth.SESSION_COOKIE,
        token,
        max_age=days * 86400,
        httponly=True,
        samesite="lax",
        secure=cookie_is_secure(request),
        path="/",
    )
    return response


@app.post("/api/auth/logout")
def logout(request: Request):
    token = request.cookies.get(auth.SESSION_COOKIE)
    if token:
        digest = auth.token_hash(token)
        user = store.user_for_session(digest)
        store.delete_session(digest)
        if user is not None:
            store.add_audit(user["email"], "logout")
    response = JSONResponse({"ok": True})
    response.delete_cookie(auth.SESSION_COOKIE, path="/")
    return response


@app.get("/api/users")
def list_users(request: Request):
    require_owner(request)
    return [public_user(u) for u in store.list_users()]


@app.post("/api/users", status_code=201)
def create_user(body: UserCreateBody, request: Request):
    actor = require_owner(request)
    if body.role not in auth.ROLES:
        raise HTTPException(400, "Role must be owner or reviewer")
    try:
        email = auth.clean_email(body.email)
    except ValueError as error:
        raise HTTPException(400, str(error))
    try:
        password_hash = auth.hash_password(body.password)
    except ValueError as error:
        raise HTTPException(400, str(error))
    name = str(body.name or "").strip()[:100] or email.split("@")[0]
    if store.get_user_by_email(email) is not None:
        raise HTTPException(409, "A user with that email already exists")
    try:
        user_id = store.create_user(email, name, password_hash, body.role)
    except sqlite3.IntegrityError:
        raise HTTPException(409, "A user with that email already exists")
    store.add_audit(actor["email"], "user_created", "", f"{email} ({body.role})")
    return public_user(store.get_user(user_id))


@app.patch("/api/users/{user_id}")
def update_user(user_id: int, body: UserPatchBody, request: Request):
    actor = require_owner(request)
    target = store.get_user(user_id)
    if target is None:
        raise HTTPException(404, "User not found")

    changes = {}
    if body.name is not None:
        name = body.name.strip()[:100]
        if not name:
            raise HTTPException(400, "Name cannot be empty")
        changes["name"] = name
    if body.role is not None:
        if body.role not in auth.ROLES:
            raise HTTPException(400, "Role must be owner or reviewer")
        changes["role"] = body.role
    if body.active is not None:
        changes["active"] = body.active

    new_password_hash = None
    if body.password is not None:
        try:
            new_password_hash = auth.hash_password(body.password)
        except ValueError as error:
            raise HTTPException(400, str(error))

    new_active = changes.get("active", bool(target["active"]))
    new_role = changes.get("role", target["role"])
    was_active_owner = target["role"] == "owner" and bool(target["active"])
    if was_active_owner and (not new_active or new_role != "owner"):
        if store.count_active_owners() <= 1:
            raise HTTPException(409, "An organisation needs at least one active owner")
    if actor.get("id") == user_id and not new_active:
        raise HTTPException(400, "You cannot disable your own account")

    if changes:
        store.update_user(user_id, **changes)

    # Signing out a user: deactivation removes sessions in update_user, and a
    # password reset removes them in set_user_password.
    if new_password_hash is not None:
        store.set_user_password(user_id, new_password_hash)

    changed = list(changes) + (["password"] if new_password_hash else [])
    store.add_audit(
        actor["email"], "user_updated", "", f"{target['email']}: {', '.join(changed) or 'no changes'}"
    )
    return public_user(store.get_user(user_id))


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


def clean_month(month):
    month = (month or "").strip()
    if month and not re.fullmatch(r"\d{4}-(0[1-9]|1[0-2])", month):
        raise HTTPException(400, "month must be in YYYY-MM format")
    return month or None


@app.get("/api/summary")
def purchase_summary(month: str = ""):
    return summary.build_summary(store.all_invoices(), month=clean_month(month))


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


@app.get("/api/export/summary.csv")
def export_summary(month: str = ""):
    report = summary.build_summary(store.all_invoices(), month=clean_month(month))
    return Response(
        summary.to_csv(report),
        media_type="text/csv",
        headers={"Content-Disposition": 'attachment; filename="invoiceguard-summary.csv"'},
    )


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
