"""Database layer: the only file that talks to PostgreSQL.

Privacy rules enforced here:
- The password is never sent to the database, and neither is its full hash.
  The breach check sends only the first 5 hex characters of the SHA-256
  (k-anonymity), and the comparison with the candidates happens in Python.
- check_results receives only metadata: length, score, label, breached flag
  and which server handled the request.

Reliability rule: every function fails soft. If the database is down or not
configured, the functions return None/False and the app keeps scoring
passwords (graceful degradation). Errors are logged without request data.
"""

from __future__ import annotations

import hashlib
import hmac
import logging
import os
import socket

import psycopg

log = logging.getLogger(__name__)

# Which machine handled the request: a VM hostname, a container ID or a Pod name.
SERVED_BY = os.environ.get("HOSTNAME") or socket.gethostname()
# Which of the four deployment models this copy runs in (set per deployment).
DEPLOY_MODE = os.environ.get("DEPLOY_MODE", "local")

PREFIX_LEN = 5


def _conninfo() -> str | None:
    """Build connection settings from DB_* environment variables (never hard-coded)."""
    host = os.environ.get("DB_HOST")
    if not host:
        return None  # database not configured: run in scoring-only mode
    return psycopg.conninfo.make_conninfo(
        host=host,
        port=os.environ.get("DB_PORT", "5432"),
        dbname=os.environ.get("DB_NAME", "pwcheck"),
        user=os.environ.get("DB_USER", "pwcheck"),
        password=os.environ.get("DB_PASSWORD", ""),
        connect_timeout=2,  # fail fast instead of hanging the page when the DB is down
        application_name="pwcheck",
    )


def _connect():
    info = _conninfo()
    if info is None:
        raise psycopg.OperationalError("database not configured")
    return psycopg.connect(info, autocommit=True)


def _sha256(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def ping() -> bool:
    """True if the database answers. Used by the /ready endpoint."""
    try:
        with _connect() as conn:
            conn.execute("SELECT 1")
        return True
    except psycopg.Error:
        return False


def is_breached(password: str) -> bool | None:
    """Is the password on the public breach list? None means 'could not check'.

    k-anonymity: for each candidate (as typed, and lowercased) only the 5-character
    hash prefix leaves the app. The database returns every hash with that prefix
    and we compare in constant time here.
    """
    digests = {_sha256(password), _sha256(password.lower())}
    try:
        with _connect() as conn:
            for digest in digests:
                rows = conn.execute(
                    "SELECT sha256 FROM breached_hashes WHERE prefix = %s",
                    (digest[:PREFIX_LEN],),
                ).fetchall()
                if any(hmac.compare_digest(row[0], digest) for row in rows):
                    return True
        return False
    except psycopg.Error:
        log.warning("breach check skipped: database unavailable")
        return None


def record_result(length: int, score: int, label: str, breached: bool) -> bool:
    """Store one anonymous result row. Returns False if the database is unavailable."""
    try:
        with _connect() as conn:
            conn.execute(
                "INSERT INTO check_results (pw_length, score, label, breached, served_by)"
                " VALUES (%s, %s, %s, %s, %s)",
                (length, score, label, breached, SERVED_BY),
            )
        return True
    except psycopg.Error:
        log.warning("result not stored: database unavailable")
        return False


def get_stats() -> dict | None:
    """Aggregate, anonymous statistics for the /stats page. None if unavailable."""
    try:
        with _connect() as conn:
            total, avg_len, breached = conn.execute(
                "SELECT count(*), coalesce(round(avg(pw_length), 1), 0),"
                " count(*) FILTER (WHERE breached) FROM check_results"
            ).fetchone()
            by_label = conn.execute(
                "SELECT label, count(*) FROM check_results GROUP BY label"
            ).fetchall()
            by_server = conn.execute(
                "SELECT served_by, count(*) FROM check_results"
                " GROUP BY served_by ORDER BY count(*) DESC LIMIT 10"
            ).fetchall()
            breach_list_size = conn.execute("SELECT count(*) FROM breached_hashes").fetchone()[0]
        return {
            "total": total,
            "avg_length": float(avg_len),
            "breached": breached,
            "by_label": dict(by_label),
            "by_server": by_server,
            "breach_list_size": breach_list_size,
        }
    except psycopg.Error:
        log.warning("stats unavailable: database unavailable")
        return None