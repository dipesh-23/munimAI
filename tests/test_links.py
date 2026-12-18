"""
Tests for approval links system (Module 5).
"""

import os
import pytest
from datetime import datetime, timedelta
from src.links import sign, make_token, check_token, record_decision, make_approval_message
from src.db import get_connection, init_db


@pytest.fixture(autouse=True)
def setup_env():
    """Set APPROVAL_SECRET for all tests."""
    os.environ["APPROVAL_SECRET"] = "test-secret-key-for-approval-links-123"
    yield
    # Clean up approval_decisions table after each test
    conn = get_connection()
    cursor = conn.cursor()
    cursor.execute("DELETE FROM approval_decisions")
    conn.commit()
    conn.close()


@pytest.fixture
def db():
    """Initialize database for tests."""
    conn = get_connection()
    init_db(conn)
    conn.close()


def test_sign():
    """Test HMAC signature generation."""
    data = "inv123|meera@test.com|approve|1704124800"
    sig1 = sign(data)
    sig2 = sign(data)
    
    # Same data produces same signature
    assert sig1 == sig2
    
    # Signature is 64 hex chars (SHA256)
    assert len(sig1) == 64
    assert all(c in "0123456789abcdef" for c in sig1)
    
    # Different data produces different signature
    different_data = "inv123|meera@test.com|reject|1704124800"
    sig3 = sign(different_data)
    assert sig3 != sig1


def test_sign_requires_secret():
    """Test that sign() fails without APPROVAL_SECRET."""
    del os.environ["APPROVAL_SECRET"]
    
    with pytest.raises(ValueError, match="APPROVAL_SECRET not set"):
        sign("test")
    
    # Restore for other tests
    os.environ["APPROVAL_SECRET"] = "test-secret-key-for-approval-links-123"


def test_make_token_format():
    """Test token format and structure."""
    token = make_token("INV-001", "meera@test.com", "approve", hours=48)
    
    parts = token.split("|")
    assert len(parts) == 5
    
    invoice_id, manager, action, expiry_str, signature = parts
    assert invoice_id == "INV-001"
    assert manager == "meera@test.com"
    assert action == "approve"
    assert len(signature) == 64  # SHA256 hex


def test_make_token_expiry():
    """Test token expiry timestamp is correct."""
    before = datetime.utcnow() + timedelta(hours=48)
    token = make_token("INV-001", "meera@test.com", "approve", hours=48)
    after = datetime.utcnow() + timedelta(hours=48)
    
    parts = token.split("|")
    expiry_ts = int(parts[3])
    expiry = datetime.fromtimestamp(expiry_ts)
    
    # Expiry should be ~48 hours from now (within 2 second tolerance for test execution)
    assert (before - timedelta(seconds=2)) <= expiry <= (after + timedelta(seconds=2))


def test_make_token_invalid_action():
    """Test that invalid action raises error."""
    with pytest.raises(ValueError, match="Invalid action"):
        make_token("INV-001", "meera@test.com", "delete")


def test_make_token_different_actions():
    """Test approve and reject produce different tokens."""
    approve = make_token("INV-001", "meera@test.com", "approve")
    reject = make_token("INV-001", "meera@test.com", "reject")
    
    assert approve != reject


def test_check_token_valid(db):
    """Test checking a valid token."""
    token = make_token("INV-001", "meera@test.com", "approve", hours=48)
    allowed = ["meera@test.com", "admin@test.com"]
    
    result = check_token(token, allowed)
    
    assert result["valid"] is True
    assert result["error"] is None
    assert result["invoice_id"] == "INV-001"
    assert result["manager_email"] == "meera@test.com"
    assert result["action"] == "approve"
    assert result["already_used"] is False


def test_check_token_invalid_format(db):
    """Test checking token with invalid format."""
    result = check_token("invalid-token-no-pipes", ["meera@test.com"])
    
    assert result["valid"] is False
    assert result["error"] == "Invalid token format"
    assert result["invoice_id"] is None


def test_check_token_invalid_signature(db):
    """Test checking token with tampered signature."""
    token = make_token("INV-001", "meera@test.com", "approve")
    
    # Tamper with signature
    parts = token.split("|")
    parts[4] = "0" * 64  # Replace signature with zeros
    tampered = "|".join(parts)
    
    result = check_token(tampered, ["meera@test.com"])
    
    assert result["valid"] is False
    assert result["error"] == "Invalid signature"


def test_check_token_expired(db):
    """Test checking expired token."""
    # Create token that expires in -1 hour (already expired)
    token = make_token("INV-001", "meera@test.com", "approve", hours=-1)
    
    result = check_token(token, ["meera@test.com"])
    
    assert result["valid"] is False
    assert result["error"] == "Token expired"
    assert result["invoice_id"] == "INV-001"
    assert result["manager_email"] == "meera@test.com"
    assert result["action"] == "approve"


def test_check_token_unauthorized_manager(db):
    """Test checking token for unauthorized manager."""
    token = make_token("INV-001", "unauthorized@test.com", "approve")
    allowed = ["meera@test.com", "admin@test.com"]
    
    result = check_token(token, allowed)
    
    assert result["valid"] is False
    assert result["error"] == "Manager not authorized"
    assert result["manager_email"] == "unauthorized@test.com"


def test_check_token_already_used(db):
    """Test checking token that was already used."""
    token = make_token("INV-001", "meera@test.com", "approve")
    allowed = ["meera@test.com"]
    
    # First check - should be valid
    result1 = check_token(token, allowed)
    assert result1["valid"] is True
    
    # Record decision (use the token)
    record_decision(token, "INV-001", "meera@test.com", "approve")
    
    # Second check - should be invalid (already used)
    result2 = check_token(token, allowed)
    assert result2["valid"] is False
    assert result2["error"] == "Token already used"
    assert result2["already_used"] is True


def test_record_decision(db):
    """Test recording an approval decision."""
    token = make_token("INV-001", "meera@test.com", "approve")
    
    # Record decision
    record_decision(token, "INV-001", "meera@test.com", "approve")
    
    # Verify it's in database
    conn = get_connection()
    cursor = conn.cursor()
    cursor.execute("SELECT * FROM approval_decisions WHERE invoice_id = ?", ("INV-001",))
    row = cursor.fetchone()
    conn.close()
    
    assert row is not None
    assert row["invoice_id"] == "INV-001"
    assert row["manager_email"] == "meera@test.com"
    assert row["action"] == "approve"
    assert row["decided_at"] is not None


def test_record_decision_idempotent(db):
    """Test that recording same decision twice fails (idempotent)."""
    token = make_token("INV-001", "meera@test.com", "approve")
    
    # First record - should succeed
    record_decision(token, "INV-001", "meera@test.com", "approve")
    
    # Second record - should fail (token_signature is UNIQUE)
    with pytest.raises(ValueError, match="Failed to record decision"):
        record_decision(token, "INV-001", "meera@test.com", "approve")


def test_record_decision_invalid_token(db):
    """Test recording decision with invalid token format."""
    with pytest.raises(ValueError, match="Invalid token format"):
        record_decision("invalid-token", "INV-001", "meera@test.com", "approve")


def test_make_approval_message():
    """Test generating formatted approval message."""
    message = make_approval_message(
        invoice_id="123",
        invoice_no="INV-001",
        supplier_name="ABC Traders",
        amount=5000.0,
        invoice_date="2025-01-15",
        manager_email="meera@test.com",
        decision="HOLD",
        reason="Amount exceeds auto-pay limit",
        base_url="http://localhost:8000"
    )
    
    # Check message contains key information
    assert "INV-001" in message
    assert "ABC Traders" in message
    assert "₹5,000.00" in message
    assert "2025-01-15" in message
    assert "HOLD" in message
    assert "Amount exceeds auto-pay limit" in message
    assert "meera@test.com" in message
    
    # Check approval links are present
    assert "http://localhost:8000/approval/approve?token=" in message
    assert "http://localhost:8000/approval/reject?token=" in message
    
    # Check links expire in 48 hours
    assert "48 hours" in message


def test_make_approval_message_tokens_valid():
    """Test that tokens in approval message are valid."""
    message = make_approval_message(
        invoice_id="123",
        invoice_no="INV-001",
        supplier_name="ABC Traders",
        amount=5000.0,
        invoice_date="2025-01-15",
        manager_email="meera@test.com",
        decision="HOLD",
        reason="Test"
    )
    
    # Extract approve token from message
    approve_start = message.find("/approval/approve?token=") + len("/approval/approve?token=")
    approve_end = message.find("\n", approve_start)
    approve_token = message[approve_start:approve_end].strip()
    
    # Verify token is valid
    result = check_token(approve_token, ["meera@test.com"])
    assert result["valid"] is True
    assert result["invoice_id"] == "123"
    assert result["action"] == "approve"


def test_full_approval_flow(db):
    """Test complete approval flow: create token -> check -> use -> check again."""
    token = make_token("INV-001", "meera@test.com", "approve")
    allowed = ["meera@test.com"]
    
    # Step 1: Check token is valid
    result1 = check_token(token, allowed)
    assert result1["valid"] is True
    
    # Step 2: Record decision (manager clicks approve)
    record_decision(token, "INV-001", "meera@test.com", "approve")
    
    # Step 3: Try to use same token again (should fail)
    result2 = check_token(token, allowed)
    assert result2["valid"] is False
    assert result2["error"] == "Token already used"
    assert result2["already_used"] is True
    
    # Step 4: Try to record again (should fail)
    with pytest.raises(ValueError):
        record_decision(token, "INV-001", "meera@test.com", "approve")


def test_separate_approve_reject_tokens(db):
    """Test that approve and reject tokens are independent."""
    approve_token = make_token("INV-001", "meera@test.com", "approve")
    reject_token = make_token("INV-001", "meera@test.com", "reject")
    
    allowed = ["meera@test.com"]
    
    # Both should be valid initially
    assert check_token(approve_token, allowed)["valid"] is True
    assert check_token(reject_token, allowed)["valid"] is True
    
    # Use approve token
    record_decision(approve_token, "INV-001", "meera@test.com", "approve")
    
    # Approve token should be used
    assert check_token(approve_token, allowed)["already_used"] is True
    
    # Reject token should still be valid (independent)
    assert check_token(reject_token, allowed)["valid"] is True
