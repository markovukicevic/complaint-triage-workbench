"""Server-side Turnstile verification and bounded public-demo usage."""
from __future__ import annotations

from contextlib import contextmanager
from datetime import datetime, timezone
import hashlib
import hmac
import os
import sqlite3
import time
from typing import Iterator
from uuid import uuid4

import httpx


class PublicControlError(Exception):
    """A user-facing public-demo limit or verification failure."""


def controls_enabled() -> bool:
    return os.getenv("PUBLIC_ABUSE_CONTROLS", "0").strip() == "1"


def _db_path() -> str:
    return os.getenv("QUOTA_DB_PATH", "/var/lib/complaint-triage/quota.sqlite3")


def _connect() -> sqlite3.Connection:
    path = _db_path()
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    db = sqlite3.connect(path, timeout=10, isolation_level=None)
    db.execute("PRAGMA busy_timeout=10000")
    db.execute("PRAGMA journal_mode=WAL")
    db.execute("CREATE TABLE IF NOT EXISTS requests (at REAL NOT NULL, client_hash TEXT NOT NULL)")
    db.execute("CREATE INDEX IF NOT EXISTS requests_at_client ON requests(at, client_hash)")
    db.execute("CREATE TABLE IF NOT EXISTS active (lease TEXT PRIMARY KEY, client_hash TEXT NOT NULL, expires REAL NOT NULL)")
    return db


def _client_hash(client_ip: str) -> str:
    secret = os.getenv("QUOTA_HMAC_KEY", "")
    if len(secret) < 32:
        raise PublicControlError("The public usage controls are not configured. Please try again later.")
    return hmac.new(secret.encode(), client_ip.encode(), hashlib.sha256).hexdigest()


def verify_turnstile(token: str, client_ip: str) -> bool:
    secret = os.getenv("TURNSTILE_SECRET_KEY", "")
    expected_host = os.getenv("TURNSTILE_EXPECTED_HOSTNAME", "")
    if not secret or not expected_host or not token or len(token) > 2048:
        return False
    try:
        response = httpx.post(
            "https://challenges.cloudflare.com/turnstile/v0/siteverify",
            data={"secret": secret, "response": token, "remoteip": client_ip},
            timeout=5.0,
        )
        response.raise_for_status()
        result = response.json()
        return result.get("success") is True and result.get("hostname") == expected_host and result.get("action") == "triage"
    except (httpx.HTTPError, ValueError):
        return False


@contextmanager
def analysis_lease(client_ip: str) -> Iterator[None]:
    """Atomically enforce per-IP and global quotas, then release concurrency lease."""
    client_hash = _client_hash(client_ip)
    now = time.time()
    day_start = datetime.now(timezone.utc).replace(hour=0, minute=0, second=0, microsecond=0).timestamp()
    db = _connect()
    lease = uuid4().hex
    try:
        db.execute("BEGIN IMMEDIATE")
        db.execute("DELETE FROM active WHERE expires < ?", (now,))
        db.execute("DELETE FROM requests WHERE at < ?", (day_start,))
        per_ip_10m = db.execute("SELECT COUNT(*) FROM requests WHERE client_hash=? AND at>=?", (client_hash, now - 600)).fetchone()[0]
        per_ip_day = db.execute("SELECT COUNT(*) FROM requests WHERE client_hash=? AND at>=?", (client_hash, day_start)).fetchone()[0]
        global_day = db.execute("SELECT COUNT(*) FROM requests WHERE at>=?", (day_start,)).fetchone()[0]
        active = db.execute("SELECT COUNT(*) FROM active").fetchone()[0]
        if per_ip_10m >= 3:
            raise PublicControlError("This demo allows three analyses per IP address every 10 minutes. Please wait before trying again.")
        if per_ip_day >= 20:
            raise PublicControlError("This demo has reached the daily analysis limit for this IP address.")
        if global_day >= 100:
            raise PublicControlError("The demo has reached its daily analysis limit. Please try again tomorrow.")
        if active >= 2:
            raise PublicControlError("Two analyses are already running. Please wait a moment and try again.")
        db.execute("INSERT INTO requests(at, client_hash) VALUES (?, ?)", (now, client_hash))
        db.execute("INSERT INTO active(lease, client_hash, expires) VALUES (?, ?, ?)", (lease, client_hash, now + 1200))
        db.execute("COMMIT")
    except Exception:
        if db.in_transaction:
            db.execute("ROLLBACK")
        raise
    finally:
        db.close()
    try:
        yield
    finally:
        db = _connect()
        try:
            db.execute("DELETE FROM active WHERE lease=?", (lease,))
        finally:
            db.close()
