"""SQLite storage for OAuth tokens and in-flight OAuth state/PKCE verifiers."""
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Iterator, Optional

from app.config import settings


@contextmanager
def get_connection() -> Iterator[sqlite3.Connection]:
    Path(settings.db_path).parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(settings.db_path)
    conn.row_factory = sqlite3.Row
    try:
        yield conn
        conn.commit()
    finally:
        conn.close()


def init_db() -> None:
    with get_connection() as conn:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS tokens (
                crm TEXT PRIMARY KEY,
                access_token TEXT NOT NULL,
                refresh_token TEXT,
                expires_at TEXT NOT NULL,
                instance_url TEXT
            )
            """
        )
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS oauth_state (
                state TEXT PRIMARY KEY,
                crm TEXT NOT NULL,
                code_verifier TEXT,
                created_at TEXT NOT NULL
            )
            """
        )


def save_token(
    crm: str,
    access_token: str,
    refresh_token: Optional[str],
    expires_at: str,
    instance_url: Optional[str] = None,
) -> None:
    """Store a token response. A refresh that omits refresh_token/instance_url

    (as HubSpot sometimes does, and as expected when Salesforce's rotation
    policy doesn't issue a new one) keeps whatever was already stored instead
    of overwriting it with None.
    """
    with get_connection() as conn:
        existing = conn.execute(
            "SELECT refresh_token, instance_url FROM tokens WHERE crm = ?", (crm,)
        ).fetchone()
        if refresh_token is None and existing is not None:
            refresh_token = existing["refresh_token"]
        if instance_url is None and existing is not None:
            instance_url = existing["instance_url"]
        conn.execute(
            """
            INSERT INTO tokens (crm, access_token, refresh_token, expires_at, instance_url)
            VALUES (?, ?, ?, ?, ?)
            ON CONFLICT(crm) DO UPDATE SET
                access_token = excluded.access_token,
                refresh_token = excluded.refresh_token,
                expires_at = excluded.expires_at,
                instance_url = excluded.instance_url
            """,
            (crm, access_token, refresh_token, expires_at, instance_url),
        )


def get_token(crm: str) -> Optional[sqlite3.Row]:
    with get_connection() as conn:
        return conn.execute("SELECT * FROM tokens WHERE crm = ?", (crm,)).fetchone()


def save_oauth_state(state: str, crm: str, code_verifier: Optional[str] = None) -> None:
    with get_connection() as conn:
        conn.execute(
            "INSERT INTO oauth_state (state, crm, code_verifier, created_at) VALUES (?, ?, ?, ?)",
            (state, crm, code_verifier, datetime.now(timezone.utc).isoformat()),
        )


def pop_oauth_state(state: str) -> Optional[sqlite3.Row]:
    """Fetch and delete a stored OAuth state so it can only be used once."""
    with get_connection() as conn:
        row = conn.execute("SELECT * FROM oauth_state WHERE state = ?", (state,)).fetchone()
        if row is not None:
            conn.execute("DELETE FROM oauth_state WHERE state = ?", (state,))
        return row
