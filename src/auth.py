"""Authentication: login, session management, password hashing."""

import secrets
from datetime import datetime, timedelta
from typing import Optional
from werkzeug.security import check_password_hash, generate_password_hash
import sqlite3

from src.audit import record


def hash_password(password: str) -> str:
    """
    Hash a password using werkzeug's default (scrypt).
    Used when creating users or changing passwords.
    """
    return generate_password_hash(password)


def verify_password(password: str, password_hash: str) -> bool:
    """
    Verify a password against its hash.
    Returns True if the password matches.
    """
    return check_password_hash(password_hash, password)


def create_session(conn: sqlite3.Connection, email: str, duration_hours: int = 24) -> str:
    """
    Create a new session for a user.
    Returns the session_id (a random token).
    Sessions expire after duration_hours (default 24).
    """
    session_id = secrets.token_urlsafe(32)
    created_at = datetime.utcnow()
    expires_at = created_at + timedelta(hours=duration_hours)

    cursor = conn.cursor()
    cursor.execute(
        """
        INSERT INTO sessions (session_id, email, created_at, expires_at)
        VALUES (?, ?, ?, ?)
        """,
        (session_id, email, created_at.isoformat(), expires_at.isoformat()),
    )
    conn.commit()

    return session_id


def get_session_user(conn: sqlite3.Connection, session_id: str) -> Optional[str]:
    """
    Get the email associated with a session_id.
    Returns None if the session doesn't exist or has expired.
    """
    cursor = conn.cursor()
    cursor.execute(
        """
        SELECT email, expires_at FROM sessions
        WHERE session_id = ?
        """,
        (session_id,),
    )
    row = cursor.fetchone()

    if not row:
        return None

    email = row["email"]
    expires_at = datetime.fromisoformat(row["expires_at"])

    if datetime.utcnow() > expires_at:
        # Session expired
        return None

    return email


def delete_session(conn: sqlite3.Connection, session_id: str) -> None:
    """
    Delete a session (logout), together with its audit entry.
    """
    cursor = conn.cursor()
    session = cursor.execute("SELECT email FROM sessions WHERE session_id = ?", (session_id,)).fetchone()
    if session:
        record(conn, "logout", actor=session["email"])
    cursor.execute("DELETE FROM sessions WHERE session_id = ?", (session_id,))
    conn.commit()


def login(conn: sqlite3.Connection, email: str, password: str) -> Optional[str]:
    """
    Authenticate a user and create a session.
    Returns session_id if successful, None otherwise.
    
    Both leave an audit entry. The typed e-mail is saved only if it belongs to a user,
    because people sometimes type their password there by mistake.
    """
    cursor = conn.cursor()
    cursor.execute("SELECT password_hash FROM users WHERE email = ?", (email,))
    row = cursor.fetchone()

    if not row or not verify_password(password, row["password_hash"]):
        record(conn, "login_failed", actor=email if row else None)
        conn.commit()
        return None

    # The session and its audit entry are saved together, by create_session()
    record(conn, "login", actor=email)
    return create_session(conn, email)


def get_user(conn: sqlite3.Connection, email: str) -> Optional[dict]:
    """
    Get user details by email.
    Returns a dict with email, name, language, or None if not found.
    """
    cursor = conn.cursor()
    cursor.execute("SELECT email, name, language FROM users WHERE email = ?", (email,))
    row = cursor.fetchone()

    if not row:
        return None

    return dict(row)
