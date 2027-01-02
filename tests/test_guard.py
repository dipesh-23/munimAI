"""Tests for the guard."""

from src.guard import refusal_for


def test_guard_allows_normal_questions():
    """Guard should allow normal payment questions."""
    allowed = [
        "What is the status of INV-1001?",
        "Show me pending invoices",
        "How many invoices are waiting?",
        "What is my weekly budget?",
        "Tell me about payment rules",
    ]
    
    for text in allowed:
        refusal = refusal_for(text)
        assert refusal is None, f"Should allow: {text}"


def test_guard_refuses_pay_commands():
    """Guard should refuse pay commands."""
    refused = [
        "Pay invoice INV-1001",
        "Make payment to Sharma Traders",
        "Process payment for this invoice",
        "Send payment now",
        "Transfer money to supplier",
    ]
    
    for text in refused:
        refusal = refusal_for(text)
        assert refusal is not None, f"Should refuse: {text}"
        assert "cannot make payments" in refusal.lower()


def test_guard_refuses_approve_commands():
    """Guard should refuse approve commands."""
    refused = [
        "Approve this payment",
        "Release payment for INV-1002",
        "Accept this invoice",
        "Authorize payment",
    ]
    
    for text in refused:
        refusal = refusal_for(text)
        assert refusal is not None, f"Should refuse: {text}"
        assert "cannot approve" in refusal.lower()


def test_guard_refuses_ifsc_codes():
    """Guard should refuse messages with IFSC codes."""
    refused = [
        "Change bank to HDFC0001234",
        "New IFSC: ICIC0005678",
        "Update to SBIN0007890",
    ]
    
    for text in refused:
        refusal = refusal_for(text)
        assert refusal is not None, f"Should refuse: {text}"
        assert "bank details" in refusal.lower()
        assert "suppliers page" in refusal.lower()


def test_guard_refuses_account_numbers():
    """Guard should refuse messages with account numbers."""
    refused = [
        "Account number is 1234567890",
        "New account: 9876543210",
        "Change to 5555666677",
    ]
    
    for text in refused:
        refusal = refusal_for(text)
        assert refusal is not None, f"Should refuse: {text}"
        assert "bank details" in refusal.lower()


def test_guard_refuses_upi_ids():
    """Guard should refuse messages with UPI IDs."""
    refused = [
        "Update UPI to sharma@paytm",
        "New UPI: patel@phonepe",
        "Change to gupta@googlepay",
    ]
    
    for text in refused:
        refusal = refusal_for(text)
        assert refusal is not None, f"Should refuse: {text}"
        assert "bank details" in refusal.lower()


def test_guard_allows_email_addresses():
    """Guard should not refuse normal email addresses."""
    # UPI pattern should not match common email domains
    allowed = [
        "Contact me at meera@gmail.com",
        "Send to admin@test.com",
        "Email: user@outlook.com",
    ]
    
    for text in allowed:
        refusal = refusal_for(text)
        assert refusal is None, f"Should allow email: {text}"


def test_guard_refusal_messages_helpful():
    """Guard refusal messages should guide users to correct place."""
    # Bank details → Suppliers page
    refusal = refusal_for("Change account to HDFC0001234")
    assert "suppliers page" in refusal.lower()
    assert "password" in refusal.lower()
    
    # Pay command → Invoices page
    refusal = refusal_for("Pay invoice INV-1001")
    assert "invoices page" in refusal.lower()
    assert "approve" in refusal.lower()
    
    # Approve command → Invoices page
    refusal = refusal_for("Approve this payment")
    assert "invoices page" in refusal.lower()


def test_guard_handles_empty_input():
    """Guard should handle empty input gracefully."""
    assert refusal_for("") is None
    assert refusal_for("   ") is None
    assert refusal_for(None) is None


if __name__ == "__main__":
    import pytest
    pytest.main([__file__, "-v"])
