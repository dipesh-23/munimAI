"""Tests for authentication module."""

import pytest
from datetime import datetime, timedelta
from src.auth import (
    hash_password,
    verify_password,
    create_session,
    get_session_user,
    delete_session,
    login,
    get_user,
)


def test_password_hashing():
    """Password hashing should produce different hashes for the same password."""
    password = "my_secret_password"
    hash1 = hash_password(password)
    hash2 = hash_password(password)
    
    # Different hashes (salt is random)
    assert hash1 != hash2
    
    # Both verify correctly
    assert verify_password(hash1, password)
    assert verify_password(hash2, password)
    
    # Wrong password fails
    assert not verify_password(hash1, "wrong_password")


def test_login_success(temp_db):
    """Successful login should return a session_id."""
    session_id = login(temp_db, "test@example.com", "demo123")
    
    assert session_id is not None
    assert len(session_id) > 20  # Random token is long
    
    # Session should exist in database
    email = get_session_user(temp_db, session_id)
    assert email == "test@example.com"


def test_login_failure_wrong_password(temp_db):
    """Login with wrong password should return None."""
    session_id = login(temp_db, "test@example.com", "wrong_password")
    assert session_id is None


def test_login_failure_wrong_email(temp_db):
    """Login with non-existent email should return None."""
    session_id = login(temp_db, "nobody@example.com", "demo123")
    assert session_id is None


def test_session_expiry(temp_db):
    """Expired session should return None."""
    # Create a session that expires in -1 hour (already expired)
    cursor = temp_db.cursor()
    created_at = datetime.utcnow()
    expires_at = created_at - timedelta(hours=1)
    
    cursor.execute(
        """
        INSERT INTO sessions (session_id, email, created_at, expires_at)
        VALUES (?, ?, ?, ?)
        """,
        ("expired_session", "test@example.com", created_at.isoformat(), expires_at.isoformat()),
    )
    temp_db.commit()
    
    # Expired session should return None
    email = get_session_user(temp_db, "expired_session")
    assert email is None


def test_logout(temp_db):
    """Logout should delete the session."""
    session_id = login(temp_db, "test@example.com", "demo123")
    
    # Session exists
    assert get_session_user(temp_db, session_id) == "test@example.com"
    
    # Delete session
    delete_session(temp_db, session_id)
    
    # Session no longer exists
    assert get_session_user(temp_db, session_id) is None


def test_get_user(temp_db):
    """get_user should return user details."""
    user = get_user(temp_db, "test@example.com")
    
    assert user is not None
    assert user["email"] == "test@example.com"
    assert user["name"] == "Test User"
    assert user["language"] == "en"


def test_get_user_not_found(temp_db):
    """get_user should return None for non-existent user."""
    user = get_user(temp_db, "nobody@example.com")
    assert user is None
