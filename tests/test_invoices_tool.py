"""Tests for the invoices tool."""

import pytest
from src.invoices_store import (
    get_all_invoices,
    mask_account_no,
    mask_upi_id,
    status_words,
)


def test_mask_account_no():
    """Account numbers should show only last 4 digits."""
    assert mask_account_no("1234567890") == "XXXXXX7890"
    assert mask_account_no("9876543210") == "XXXXXX3210"
    assert mask_account_no("123") == "****"  # Too short
    assert mask_account_no("") == "****"


def test_mask_upi_id():
    """UPI IDs should show first 2 chars and domain."""
    assert mask_upi_id("meera@paytm") == "me***@paytm"
    assert mask_upi_id("sharma@oksbi") == "sh***@oksbi"
    assert mask_upi_id("a@paytm") == "a***@paytm"  # Only 1 char
    assert mask_upi_id(None) is None
    assert mask_upi_id("invalid") == "XX@unknown"  # No @


def test_status_words():
    """Status should be converted to plain language."""
    # Pending
    assert status_words({"status": "pending"}) == "Waiting for review"
    
    # Paid
    assert "Paid on" in status_words({
        "status": "paid",
        "paid_at": "2024-12-12T10:30:00"
    })
    assert status_words({"status": "paid", "paid_at": None}) == "Paid"
    
    # Blocked
    assert status_words({
        "status": "blocked",
        "reason": "duplicate"
    }) == "Blocked: duplicate"
    
    # Held
    assert status_words({
        "status": "held",
        "reason": "over_budget"
    }) == "Held: over_budget"
    
    # Failed
    assert status_words({
        "status": "failed",
        "reason": "payment_error"
    }) == "Failed: payment_error"


def test_get_invoices_requires_asker():
    """Getting invoices without asker should raise an error."""
    with pytest.raises(ValueError) as exc_info:
        get_all_invoices(asker=None)
    
    assert "asker" in str(exc_info.value).lower()
    assert "authentication" in str(exc_info.value).lower()


def test_get_invoices_masks_bank_details():
    """Bank details should be masked in the output."""
    invoices = get_all_invoices(asker="meera@gupta-stores.test")
    
    for inv in invoices:
        # Account numbers should be masked
        account = inv["account_no"]
        assert account.startswith("XXXXXX") or account == "****"
        assert len(account) <= 10  # XXXXXX + 4 digits
        
        # Should NOT contain full account numbers
        assert "1234567890" not in str(inv)
        assert "9876543210" not in str(inv)
        
        # UPI should be masked (if present)
        if inv["upi_id"]:
            assert "***@" in inv["upi_id"]
            # Should NOT contain full UPI IDs
            assert "sharma@paytm" not in str(inv)
            assert "patel@oksbi" not in str(inv)


def test_get_invoices_newest_first():
    """Invoices should be returned newest first."""
    invoices = get_all_invoices(asker="meera@gupta-stores.test")
    
    # Check that dates are in descending order
    dates = [inv["invoice_date"] for inv in invoices]
    assert dates == sorted(dates, reverse=True)
    
    # First invoice should be the newest
    assert invoices[0]["invoice_date"] == "2024-12-16"
    assert invoices[0]["invoice_id"] == "INV-1006"


def test_get_invoices_has_status_words():
    """Each invoice should have status_words field."""
    invoices = get_all_invoices(asker="meera@gupta-stores.test")
    
    for inv in invoices:
        assert "status_words" in inv
        assert isinstance(inv["status_words"], str)
        assert len(inv["status_words"]) > 0
    
    # Check specific examples
    statuses = {inv["invoice_id"]: inv["status_words"] for inv in invoices}
    
    assert "Waiting for review" in statuses["INV-1006"]  # pending
    assert "Paid on" in statuses["INV-1001"]  # paid
    assert "Blocked: duplicate" in statuses["INV-1004"]  # blocked
    assert "Held: over_budget" in statuses["INV-1003"]  # held
    assert "Held: bank_changed" in statuses["INV-1005"]  # held


def test_get_invoices_includes_all_fields():
    """Each invoice should have all required fields."""
    invoices = get_all_invoices(asker="meera@gupta-stores.test")
    
    required_fields = [
        "invoice_id",
        "supplier_id",
        "supplier_name",
        "invoice_no",
        "amount",
        "invoice_date",
        "due_date",
        "account_no",
        "ifsc",
        "upi_id",  # Can be None
        "status",
        "status_words",
        "decided_by",  # Can be None
    ]
    
    for inv in invoices:
        for field in required_fields:
            assert field in inv, f"Missing field: {field}"


def test_get_invoices_different_statuses():
    """Sample data should include all status types."""
    invoices = get_all_invoices(asker="meera@gupta-stores.test")
    
    statuses = {inv["status"] for inv in invoices}
    
    # Should have pending, paid, blocked, held
    assert "pending" in statuses
    assert "paid" in statuses
    assert "blocked" in statuses
    assert "held" in statuses


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
