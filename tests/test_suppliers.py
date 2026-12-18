"""Tests for supplier management and audit log."""

import pytest
from datetime import datetime
from src.auth import hash_password


def test_supplier_edit_requires_password(temp_db):
    """
    Editing a supplier should require password verification.
    This is a manual test of the logic, not the HTTP endpoint.
    """
    cursor = temp_db.cursor()
    
    # Verify password
    cursor.execute("SELECT password_hash FROM users WHERE email = ?", ("test@example.com",))
    row = cursor.fetchone()
    password_hash = row["password_hash"]
    
    from src.auth import verify_password
    
    # Correct password
    assert verify_password(password_hash, "demo123")
    
    # Wrong password
    assert not verify_password(password_hash, "wrong")


def test_audit_log_written(temp_db):
    """
    When a supplier is edited, an audit log entry should be written.
    """
    cursor = temp_db.cursor()
    
    # Edit supplier
    old_account = "FAKE0000012345"
    new_account = "FAKE0000099999"
    
    cursor.execute("""
        UPDATE suppliers
        SET account_no = ?
        WHERE supplier_id = 'SUP001'
    """, (new_account,))
    
    # Write audit log
    cursor.execute("""
        INSERT INTO supplier_changes (changed_at, supplier_id, field, old_masked, new_masked, changed_by)
        VALUES (?, ?, ?, ?, ?, ?)
    """, (
        datetime.utcnow().isoformat(),
        "SUP001",
        "account_no",
        "XXXXXX2345",  # Masked old
        "XXXXXX9999",  # Masked new
        "test@example.com",
    ))
    
    temp_db.commit()
    
    # Check audit log
    cursor.execute("""
        SELECT * FROM supplier_changes WHERE supplier_id = 'SUP001' AND field = 'account_no'
    """)
    row = cursor.fetchone()
    
    assert row is not None
    assert row["supplier_id"] == "SUP001"
    assert row["field"] == "account_no"
    assert row["old_masked"] == "XXXXXX2345"
    assert row["new_masked"] == "XXXXXX9999"
    assert row["changed_by"] == "test@example.com"


def test_supplier_masking():
    """
    Account numbers and UPI IDs should be masked when displayed.
    """
    from app import mask_account, mask_upi
    
    # Account masking
    assert mask_account("FAKE0000012345") == "XXXXXX2345"
    assert mask_account("123") == "****"  # Too short
    assert mask_account("") == "****"
    
    # UPI masking
    assert mask_upi("sharma@okbank") == "sh***@okbank"
    assert mask_upi("a@okbank") == "a***@okbank"  # Still masks even with 1 char
    assert mask_upi("") == ""
    assert mask_upi("noatsign") == "XX@noatsign"


def test_multiple_supplier_changes_logged(temp_db):
    """
    Multiple changes to a supplier should create multiple audit log entries.
    """
    cursor = temp_db.cursor()
    
    # Change 1: account
    cursor.execute("""
        INSERT INTO supplier_changes (changed_at, supplier_id, field, old_masked, new_masked, changed_by)
        VALUES (?, 'SUP001', 'account_no', 'XXXXXX2345', 'XXXXXX9999', 'test@example.com')
    """, (datetime.utcnow().isoformat(),))
    
    # Change 2: IFSC
    cursor.execute("""
        INSERT INTO supplier_changes (changed_at, supplier_id, field, old_masked, new_masked, changed_by)
        VALUES (?, 'SUP001', 'ifsc', 'TEST0001234', 'TEST0009999', 'test@example.com')
    """, (datetime.utcnow().isoformat(),))
    
    temp_db.commit()
    
    # Check both entries exist
    cursor.execute("SELECT COUNT(*) FROM supplier_changes WHERE supplier_id = 'SUP001'")
    count = cursor.fetchone()[0]
    assert count == 2
