import io
import json
import sys

import pytest
from fastapi.testclient import TestClient

from python.invoiceguard import api, auth, jobs, store
from python.invoiceguard.schema import Invoice

INVOICE = {
    "invoice_number": "INV-100",
    "invoice_date": "2026-03-04",
    "supplier": {"name": "Acme Traders", "address": "1 Road", "state": "Maharashtra", "gstin": "27AAPFU0939F1ZV"},
    "buyer": {"name": "Beta Retail", "address": "2 Lane", "state": "Karnataka", "gstin": "29AAPFU0939F1ZR"},
    "line_items": [{"description": "Widget", "quantity": 1, "rate": 100.0, "tax_rate": 18, "amount": 100.0}],
    "taxable_value": 100.0,
    "cgst": 0.0,
    "sgst": 0.0,
    "igst": 18.0,
    "total": 118.0,
}
PNG = b"\x89PNG\r\n\x1a\n" + b"0" * 64


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(store, "DATA_DIR", tmp_path)
    monkeypatch.setattr(store, "DB_PATH", tmp_path / "test.db")
    monkeypatch.setenv("INVOICEGUARD_WORKER", "off")
    for name in (
        "INVOICEGUARD_USER",
        "INVOICEGUARD_PASSWORD",
        "INVOICEGUARD_COOKIE_SECURE",
        "INVOICEGUARD_SESSION_DAYS",
    ):
        monkeypatch.delenv(name, raising=False)
    with TestClient(api.app) as test_client:
        yield test_client


def seed_invoice(name="inv-1"):
    store.save_result(
        name,
        "upload",
        {
            "status": "approved",
            "reasons": [],
            "injection_scan": "not_run",
            "invoice": Invoice(**INVOICE).model_dump(),
        },
    )


def make_owner(client, email="owner@example.com", password="correct-horse"):
    response = client.post(
        "/api/users",
        json={"email": email, "name": "Owner", "password": password, "role": "owner"},
    )
    assert response.status_code == 201, response.text
    return response.json()


def login(client, email, password):
    return client.post("/api/auth/login", json={"email": email, "password": password})


# ---- password hashing ----

def test_passwords_are_salted_and_verifiable():
    first = auth.hash_password("correct-horse")
    second = auth.hash_password("correct-horse")
    assert first != second and "correct-horse" not in first
    assert auth.verify_password("correct-horse", first)
    assert not auth.verify_password("wrong", first)
    assert not auth.verify_password("correct-horse", "garbage")


def test_password_length_limits():
    with pytest.raises(ValueError):
        auth.hash_password("short")
    with pytest.raises(ValueError):
        auth.hash_password("x" * (auth.MAX_PASSWORD + 1))


def test_session_tokens_are_random_and_stored_hashed():
    first, first_hash = auth.new_session_token()
    second, second_hash = auth.new_session_token()
    assert first != second and first_hash != second_hash
    assert first not in first_hash
    assert auth.token_hash(first) == first_hash


def test_expired_sessions_are_rejected(client):
    store.create_session("digest", 1, "2000-01-01T00:00:00+00:00")
    assert store.user_for_session("digest") is None


# ---- first account and login ----

def test_creating_the_first_user_turns_on_session_login(client):
    before = client.get("/api/auth/me").json()
    assert before["authenticated"] is True and before["auth_required"] is False
    assert before["method"] == "open"

    owner = make_owner(client)
    assert set(owner) == {"id", "email", "name", "role", "active", "created_at"}
    assert "password" not in json.dumps(owner) and "pbkdf2" not in json.dumps(owner)

    # Now a login is required, with a plain JSON 401 (not a browser Basic prompt).
    blocked = client.get("/api/invoices")
    assert blocked.status_code == 401
    assert "www-authenticate" not in blocked.headers
    assert client.get("/api/users").status_code == 401
    assert client.get("/docs").status_code == 401
    assert client.get("/").status_code == 200  # the page itself can load to show the login form

    me = client.get("/api/auth/me").json()
    assert me == {"authenticated": False, "auth_required": True, "login": "session"}

    audit = store.list_audit()
    assert audit[0]["action"] == "user_created" and audit[0]["actor"] == "local"


def test_login_sets_an_httponly_cookie_and_logout_clears_it(client):
    email = make_owner(client)["email"]
    wrong = login(client, email, "not-the-password")
    assert wrong.status_code == 401
    assert wrong.json()["detail"] == "Invalid email or password"
    assert login(client, "nobody@example.com", "whatever").json()["detail"] == "Invalid email or password"

    response = login(client, email.upper(), "correct-horse")
    assert response.status_code == 200
    cookie = response.headers["set-cookie"]
    assert "invoiceguard_session=" in cookie and "HttpOnly" in cookie and "SameSite=lax" in cookie
    assert "Secure" not in cookie  # plain HTTP test client

    assert client.get("/api/invoices").status_code == 200
    me = client.get("/api/auth/me").json()
    assert me["authenticated"] is True and me["method"] == "session"
    assert me["user"]["email"] == "owner@example.com" and me["user"]["role"] == "owner"
    assert me["can_manage_users"] is True

    assert client.post("/api/auth/logout").status_code == 200
    assert client.get("/api/invoices").status_code == 401
    actions = [row["action"] for row in store.list_audit()]
    assert "logout" in actions and "login" in actions


def test_secure_cookie_flag_can_be_forced(client, monkeypatch):
    monkeypatch.setenv("INVOICEGUARD_COOKIE_SECURE", "1")
    email = make_owner(client)["email"]
    response = login(client, email, "correct-horse")
    assert "Secure" in response.headers["set-cookie"]


def test_invalid_user_input_is_rejected(client):
    assert client.post("/api/users", json={"email": "not-an-email", "password": "longenough", "role": "owner"}).status_code == 400
    assert client.post("/api/users", json={"email": "a@b.co", "password": "short", "role": "owner"}).status_code == 400
    assert client.post("/api/users", json={"email": "a@b.co", "password": "longenough", "role": "admin"}).status_code == 400

    make_owner(client)
    login(client, "owner@example.com", "correct-horse")
    duplicate = client.post("/api/users", json={"email": "OWNER@example.com", "password": "longenough", "role": "owner"})
    assert duplicate.status_code == 409
    assert client.patch("/api/users/999", json={"name": "Nobody"}).status_code == 404
    assert client.patch("/api/users/1", json={"name": "  "}).status_code == 400
    assert client.patch("/api/users/1", json={"password": "short"}).status_code == 400
    assert client.patch("/api/users/1", json={"role": "admin"}).status_code == 400


# ---- roles ----

def test_a_reviewer_can_review_but_cannot_manage_users(client):
    seed_invoice("inv-1")
    make_owner(client)
    login(client, "owner@example.com", "correct-horse")
    created = client.post(
        "/api/users",
        json={"email": "reviewer@example.com", "name": "Rev", "password": "review-pass", "role": "reviewer"},
    )
    assert created.status_code == 201
    reviewer_id = created.json()["id"]
    client.post("/api/auth/logout")

    assert login(client, "reviewer@example.com", "review-pass").status_code == 200
    me = client.get("/api/auth/me").json()
    assert me["user"]["role"] == "reviewer" and me["can_manage_users"] is False

    assert client.get("/api/invoices").status_code == 200
    assert client.get("/api/audit").status_code == 200
    assert client.get("/api/export/csv").status_code == 200
    assert client.post("/api/invoices/inv-1/decision", json={"decision": "approved"}).status_code == 200
    log = client.get("/api/audit?invoice=inv-1").json()
    assert log[0]["actor"] == "reviewer@example.com" and log[0]["action"] == "approved"

    assert client.get("/api/users").status_code == 403
    assert client.post("/api/users", json={"email": "x@y.co", "password": "longenough", "role": "owner"}).status_code == 403
    assert client.patch(f"/api/users/{reviewer_id}", json={"role": "owner"}).status_code == 403


def test_a_reviewer_can_still_upload_and_review(client, monkeypatch):
    seed_invoice("inv-1")
    make_owner(client)
    login(client, "owner@example.com", "correct-horse")
    client.post(
        "/api/users",
        json={"email": "reviewer@example.com", "password": "review-pass", "role": "reviewer"},
    )
    client.post("/api/auth/logout")
    login(client, "reviewer@example.com", "review-pass")

    monkeypatch.setattr(jobs, "read_document", lambda path: ("harmless text", "text_layer"))
    monkeypatch.setattr(jobs, "extract_invoice", lambda image: Invoice(**INVOICE))
    response = client.post("/api/upload", files={"file": ("bill.png", PNG, "application/octet-stream")})
    assert response.status_code == 202
    assert jobs.JobRunner().process_one() is True
    uploads = [row for row in client.get("/api/audit").json() if row["action"] == "uploaded"]
    assert uploads[0]["actor"] == "reviewer@example.com"


def test_the_last_active_owner_cannot_be_demoted_or_disabled(client):
    first = make_owner(client)
    login(client, "owner@example.com", "correct-horse")
    assert client.patch(f"/api/users/{first['id']}", json={"role": "reviewer"}).status_code == 409
    assert client.patch(f"/api/users/{first['id']}", json={"active": False}).status_code == 409

    second = client.post(
        "/api/users",
        json={"email": "second@example.com", "password": "longenough", "role": "owner"},
    ).json()
    # With another owner present, self-demotion is allowed; disabling yourself is still refused.
    assert client.patch(f"/api/users/{second['id']}", json={"active": False}).status_code == 200
    assert client.patch(f"/api/users/{second['id']}", json={"active": True}).status_code == 200
    assert client.patch(f"/api/users/{first['id']}", json={"active": False}).status_code == 400
    assert client.patch(f"/api/users/{first['id']}", json={"role": "reviewer"}).status_code == 200
    # Signed in as the demoted reviewer, user management is refused.
    assert client.patch(f"/api/users/{second['id']}", json={"role": "reviewer"}).status_code == 403
    # Signing in as the second owner: they are the only active owner, so they cannot demote themselves.
    assert login(client, "second@example.com", "longenough").status_code == 200
    assert client.patch(f"/api/users/{second['id']}", json={"role": "reviewer"}).status_code == 409


def test_disabling_a_user_and_resetting_a_password_sign_them_out(client):
    make_owner(client)
    login(client, "owner@example.com", "correct-horse")
    reviewer = client.post(
        "/api/users",
        json={"email": "reviewer@example.com", "password": "old-password", "role": "reviewer"},
    ).json()

    with TestClient(api.app) as other:
        assert login(other, "reviewer@example.com", "old-password").status_code == 200
        assert other.get("/api/invoices").status_code == 200

        # Password reset ends existing sessions and only the new password works.
        assert client.patch(f"/api/users/{reviewer['id']}", json={"password": "new-password"}).status_code == 200
        assert other.get("/api/invoices").status_code == 401
        assert login(other, "reviewer@example.com", "old-password").status_code == 401
        assert login(other, "reviewer@example.com", "new-password").status_code == 200
        assert other.get("/api/invoices").status_code == 200

        # Disabling ends existing sessions and blocks new logins.
        assert client.patch(f"/api/users/{reviewer['id']}", json={"active": False}).status_code == 200
        assert other.get("/api/invoices").status_code == 401
        assert login(other, "reviewer@example.com", "new-password").status_code == 401

        # Re-enabling lets them sign in again.
        assert client.patch(f"/api/users/{reviewer['id']}", json={"active": True}).status_code == 200
        assert login(other, "reviewer@example.com", "new-password").status_code == 200

    listed = client.get("/api/users").json()
    assert [u["email"] for u in listed] == ["owner@example.com", "reviewer@example.com"]
    assert all("password_hash" not in u for u in listed)
    actions = [row["action"] for row in store.list_audit(limit=200)]
    assert "user_updated" in actions


# ---- legacy shared Basic login still works ----

def test_shared_basic_login_still_works_and_is_an_owner(client, monkeypatch):
    monkeypatch.setenv("INVOICEGUARD_USER", "alice")
    monkeypatch.setenv("INVOICEGUARD_PASSWORD", "s3cret")
    assert client.get("/api/invoices").status_code == 401
    assert client.get("/api/invoices", auth=("alice", "s3cret")).status_code == 200
    me = client.get("/api/auth/me", auth=("alice", "s3cret")).json()
    assert me["authenticated"] is True and me["method"] == "basic" and me["user"]["role"] == "owner"
    # an owner in Basic mode can create accounts too
    created = client.post(
        "/api/users",
        json={"email": "account@example.com", "password": "longenough", "role": "reviewer"},
        auth=("alice", "s3cret"),
    )
    assert created.status_code == 201


# ---- CLI ----

def test_cli_can_create_list_and_update_users(client, monkeypatch, capsys):
    monkeypatch.setattr(sys, "stdin", io.StringIO("cli-password\n"))
    assert auth.main(["add-user", "cli@example.com", "--name", "CLI User", "--role", "owner"]) == 0
    assert "Created owner cli@example.com" in capsys.readouterr().out
    assert auth.main(["add-user", "cli@example.com"]) == 2

    assert auth.main(["list-users"]) == 0
    assert "cli@example.com" in capsys.readouterr().out

    monkeypatch.setattr(sys, "stdin", io.StringIO("new-cli-pass\n"))
    assert auth.main(["set-password", "cli@example.com"]) == 0
    user = store.get_user_by_email("cli@example.com")
    assert auth.verify_password("new-cli-pass", user["password_hash"])

    assert auth.main(["set-active", "cli@example.com", "off"]) == 2  # last active owner

    assert login(client, "cli@example.com", "new-cli-pass").status_code == 200
