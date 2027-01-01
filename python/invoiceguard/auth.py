"""Local user accounts: password hashing, sessions and a small admin CLI.

Passwords are stored as PBKDF2-HMAC-SHA256 hashes with a random salt. Session
tokens are random secrets; only their SHA-256 hash is stored in the database,
so a copy of the database cannot be used to sign in.

Run the CLI with the same environment as the app:

    python -m invoiceguard.auth add-user owner@example.com --name "Owner" --role owner
    python -m invoiceguard.auth list-users
    python -m invoiceguard.auth set-password owner@example.com
"""
import argparse
import base64
import getpass
import hashlib
import hmac
import os
import re
import secrets
import sys

from python.invoiceguard import store

ROLES = ("owner", "reviewer")
PBKDF2_ROUNDS = 600_000
MIN_PASSWORD = 8
MAX_PASSWORD = 256
EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
SESSION_COOKIE = "invoiceguard_session"


def hash_password(password):
    """Return a salted PBKDF2 hash in a self-describing string format."""
    if not isinstance(password, str) or not (MIN_PASSWORD <= len(password) <= MAX_PASSWORD):
        raise ValueError(f"Password must be {MIN_PASSWORD} to {MAX_PASSWORD} characters")
    salt = secrets.token_bytes(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, PBKDF2_ROUNDS)
    return "pbkdf2_sha256${}${}${}".format(
        PBKDF2_ROUNDS,
        base64.b64encode(salt).decode("ascii"),
        base64.b64encode(digest).decode("ascii"),
    )


def verify_password(password, stored):
    """Check a password against a stored hash without leaking timing."""
    try:
        scheme, rounds, salt_b64, digest_b64 = str(stored).split("$")
        if scheme != "pbkdf2_sha256":
            return False
        salt = base64.b64decode(salt_b64)
        expected = base64.b64decode(digest_b64)
        given = hashlib.pbkdf2_hmac(
            "sha256", str(password).encode("utf-8"), salt, int(rounds)
        )
        return hmac.compare_digest(given, expected)
    except Exception:
        return False


# A real hash used when an email does not exist, so failed logins take about
# the same time whether the account exists or not.
_DUMMY_HASH = hash_password("not-a-real-password")


def burn_password_check(password):
    verify_password(password, _DUMMY_HASH)


def new_session_token():
    """Return (token for the cookie, hash for the database)."""
    token = secrets.token_urlsafe(32)
    return token, token_hash(token)


def token_hash(token):
    return hashlib.sha256(str(token).encode("utf-8")).hexdigest()


def clean_email(email):
    email = str(email or "").strip().lower()
    if len(email) > 254 or not EMAIL_RE.match(email):
        raise ValueError("Enter a valid email address")
    return email


def session_days():
    try:
        days = int(os.environ.get("INVOICEGUARD_SESSION_DAYS", "7"))
    except ValueError:
        days = 7
    return max(1, min(days, 90))


# ------------------------------------------------------------------ CLI

def _read_password():
    if sys.stdin.isatty():
        first = getpass.getpass("Password: ")
        second = getpass.getpass("Repeat password: ")
        if first != second:
            raise SystemExit("Passwords did not match")
        return first
    return sys.stdin.readline().rstrip("\r\n")


def main(argv=None):
    parser = argparse.ArgumentParser(prog="python -m invoiceguard.auth", description="Manage InvoiceGuard users")
    commands = parser.add_subparsers(dest="command", required=True)

    add = commands.add_parser("add-user", help="Create an owner or reviewer account")
    add.add_argument("email")
    add.add_argument("--name", default="")
    add.add_argument("--role", choices=ROLES, default="reviewer")

    commands.add_parser("list-users", help="Show all accounts")

    reset = commands.add_parser("set-password", help="Replace a user's password and sign them out")
    reset.add_argument("email")

    active = commands.add_parser("set-active", help="Enable or disable an account")
    active.add_argument("email")
    active.add_argument("state", choices=("on", "off"))

    args = parser.parse_args(argv)
    store.init_db()

    if args.command == "list-users":
        users = store.list_users()
        if not users:
            print("No users yet.")
        for user in users:
            state = "" if user["active"] else "  (disabled)"
            print(f"{user['id']:>3}  {user['email']:<40} {user['role']:<8}{state}")
        return 0

    try:
        email = clean_email(args.email)
    except ValueError as error:
        print(error)
        return 2

    if args.command == "add-user":
        if store.get_user_by_email(email):
            print("A user with that email already exists.")
            return 2
        try:
            password = _read_password()
            password_hash = hash_password(password)
            store.create_user(
                email=email,
                name=str(args.name or email.split("@")[0])[:100],
                password_hash=password_hash,
                role=args.role,
            )
        except ValueError as error:
            print(error)
            return 2
        print(f"Created {args.role} {email}")
        return 0

    user = store.get_user_by_email(email)
    if user is None:
        print("No user with that email.")
        return 2

    if args.command == "set-password":
        try:
            store.set_user_password(user["id"], hash_password(_read_password()))
        except ValueError as error:
            print(error)
            return 2
        print(f"Password updated for {email}; existing sessions were signed out.")
        return 0

    if args.command == "set-active":
        want_active = args.state == "on"
        if not want_active and user["role"] == "owner":
            owner_count = sum(1 for u in store.list_users() if u["role"] == "owner" and u["active"])
            if owner_count <= 1:
                print("Cannot disable the last active owner.")
                return 2
        store.set_user_active(user["id"], want_active)
        print(f"{email} is now {'active' if want_active else 'disabled'}.")
        return 0
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
