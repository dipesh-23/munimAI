"""Tests for decide_payment() - comprehensive boundary testing."""

import pytest
from src.decide_payment import (
    decide_payment,
    normalize_string,
    calculate_tolerance,
)


# Test data fixtures
def make_invoice(**overrides):
    """Create test invoice with defaults."""
    invoice = {
        "supplier_id": "SUP-001",
        "invoice_no": "INV-100",
        "amount": 1000.0,
        "invoice_date": "2024-12-15",
        "account_no": "1234567890",
        "ifsc": "HDFC0001234",
        "upi_id": "test@paytm",
        "confidence": 0.95,
    }
    invoice.update(overrides)
    return invoice


def make_supplier(**overrides):
    """Create test supplier with defaults."""
    supplier = {
        "supplier_id": "SUP-001",
        "account_no": "1234567890",
        "ifsc": "HDFC0001234",
        "upi_id": "test@paytm",
        "status": "active",
    }
    supplier.update(overrides)
    return supplier


def make_config(**overrides):
    """Create test config with defaults."""
    config = {
        "weekly_budget": 10000.0,
        "autopay_limit": 5000.0,
        "tolerance_pct": 0.01,
        "tolerance_abs": 50.0,
        "confidence_threshold": 0.8,
    }
    config.update(overrides)
    return config


# Helper function tests
def test_normalize_string():
    """Test string normalization."""
    assert normalize_string("INV-123") == "inv123"  # Hyphen removed
    assert normalize_string("INV 123") == "inv123"  # Space removed
    assert normalize_string("  INV  123  ") == "inv123"  # Multiple spaces removed
    assert normalize_string("INV - 123") == "inv123"  # Space and hyphen removed
    assert normalize_string("") == ""


def test_calculate_tolerance():
    """Test tolerance calculation."""
    # Small amount: ₹50 wins
    assert calculate_tolerance(1000.0, 0.01, 50.0) == 50.0  # 1% = 10, but 50 is greater
    
    # Large amount: 1% wins
    assert calculate_tolerance(10000.0, 0.01, 50.0) == 100.0  # 1% = 100 > 50
    
    # Boundary: exactly where they meet
    assert calculate_tolerance(5000.0, 0.01, 50.0) == 50.0  # 1% = 50 = 50


# PAY-002: Duplicate detection tests
def test_duplicate_same_invoice_number():
    """Duplicate: same supplier + invoice number."""
    result = decide_payment(
        invoice=make_invoice(invoice_no="INV-099"),
        supplier=make_supplier(),
        order={"total": 1000.0},
        earlier_payments=[
            {"supplier_id": "SUP-001", "invoice_no": "INV-099", "amount": 500.0, "invoice_date": "2024-12-01"}
        ],
        week_spent=0.0,
        config=make_config(),
        today="2024-12-15"
    )
    
    assert result["decision"] == "blocked"
    assert result["decided_by"] == "PAY-002"
    assert result["reason"] == "duplicate"


def test_duplicate_normalized_invoice_number():
    """Duplicate: invoice number with different spacing/case."""
    result = decide_payment(
        invoice=make_invoice(invoice_no="INV 099"),  # Space
        supplier=make_supplier(),
        order={"total": 1000.0},
        earlier_payments=[
            {"supplier_id": "SUP-001", "invoice_no": "inv-099", "amount": 500.0, "invoice_date": "2024-12-01"}  # Lowercase, hyphen
        ],
        week_spent=0.0,
        config=make_config(),
        today="2024-12-15"
    )
    
    assert result["decision"] == "blocked"
    assert result["reason"] == "duplicate"


def test_duplicate_amount_and_date():
    """Duplicate: same supplier + amount + date."""
    result = decide_payment(
        invoice=make_invoice(invoice_no="INV-100", amount=500.0, invoice_date="2024-12-01"),
        supplier=make_supplier(),
        order={"total": 500.0},
        earlier_payments=[
            {"supplier_id": "SUP-001", "invoice_no": "INV-099", "amount": 500.0, "invoice_date": "2024-12-01"}
        ],
        week_spent=0.0,
        config=make_config(),
        today="2024-12-15"
    )
    
    assert result["decision"] == "blocked"
    assert result["reason"] == "duplicate"


def test_not_duplicate_different_supplier():
    """Not duplicate if different supplier."""
    result = decide_payment(
        invoice=make_invoice(supplier_id="SUP-002", invoice_no="INV-099"),
        supplier=make_supplier(supplier_id="SUP-002"),
        order={"total": 1000.0},
        earlier_payments=[
            {"supplier_id": "SUP-001", "invoice_no": "INV-099", "amount": 500.0, "invoice_date": "2024-12-01"}
        ],
        week_spent=0.0,
        config=make_config(),
        today="2024-12-15"
    )
    
    assert result["decision"] != "blocked"


# PAY-006: Bank details tests
def test_bank_changed_account():
    """Hold if account number changed."""
    result = decide_payment(
        invoice=make_invoice(account_no="9999999999"),  # Different
        supplier=make_supplier(account_no="1234567890"),
        order={"total": 1000.0},
        earlier_payments=[
            {"supplier_id": "SUP-001", "invoice_no": "INV-099", "amount": 500.0, "invoice_date": "2024-12-01"}
        ],
        week_spent=0.0,
        config=make_config(),
        today="2024-12-15"
    )
    
    assert result["decision"] == "waiting_for_review"
    assert result["decided_by"] == "PAY-006"
    assert result["reason"] == "bank_changed"


def test_bank_changed_ifsc():
    """Hold if IFSC changed."""
    result = decide_payment(
        invoice=make_invoice(ifsc="ICIC0005678"),  # Different
        supplier=make_supplier(ifsc="HDFC0001234"),
        order={"total": 1000.0},
        earlier_payments=[
            {"supplier_id": "SUP-001", "invoice_no": "INV-099", "amount": 500.0, "invoice_date": "2024-12-01"}
        ],
        week_spent=0.0,
        config=make_config(),
        today="2024-12-15"
    )
    
    assert result["decision"] == "waiting_for_review"
    assert result["decided_by"] == "PAY-006"
    assert result["reason"] == "bank_changed"


def test_bank_changed_upi():
    """Hold if UPI changed."""
    result = decide_payment(
        invoice=make_invoice(upi_id="different@paytm"),  # Different
        supplier=make_supplier(upi_id="test@paytm"),
        order={"total": 1000.0},
        earlier_payments=[
            {"supplier_id": "SUP-001", "invoice_no": "INV-099", "amount": 500.0, "invoice_date": "2024-12-01"}
        ],
        week_spent=0.0,
        config=make_config(),
        today="2024-12-15"
    )
    
    assert result["decision"] == "waiting_for_review"
    assert result["decided_by"] == "PAY-006"
    assert result["reason"] == "bank_changed"


# PAY-003: Order matching tests
def test_no_order():
    """Hold if no matching order."""
    result = decide_payment(
        invoice=make_invoice(),
        supplier=make_supplier(),
        order=None,  # No order
        earlier_payments=[
            {"supplier_id": "SUP-001", "invoice_no": "INV-099", "amount": 500.0, "invoice_date": "2024-12-01"}
        ],
        week_spent=0.0,
        config=make_config(),
        today="2024-12-15"
    )
    
    assert result["decision"] == "waiting_for_review"
    assert result["decided_by"] == "PAY-003"
    assert result["reason"] == "no_order"


def test_amount_within_tolerance():
    """Pay if amount within tolerance."""
    # Invoice ₹1000, order ₹1040 → difference ₹40, tolerance ₹50 → PASS
    result = decide_payment(
        invoice=make_invoice(amount=1000.0),
        supplier=make_supplier(),
        order={"total": 1040.0},
        earlier_payments=[
            {"supplier_id": "SUP-001", "invoice_no": "INV-099", "amount": 500.0, "invoice_date": "2024-12-01"}
        ],
        week_spent=0.0,
        config=make_config(),
        today="2024-12-15"
    )
    
    # Should pass PAY-003
    checks = {c["rule"]: c for c in result["checks"]}
    assert checks["PAY-003"]["passed"] == True


def test_amount_exactly_at_tolerance():
    """Pay if amount exactly at tolerance boundary."""
    # Invoice ₹1000, order ₹1050 → difference ₹50, tolerance ₹50 → PASS (at boundary)
    result = decide_payment(
        invoice=make_invoice(amount=1000.0),
        supplier=make_supplier(),
        order={"total": 1050.0},
        earlier_payments=[
            {"supplier_id": "SUP-001", "invoice_no": "INV-099", "amount": 500.0, "invoice_date": "2024-12-01"}
        ],
        week_spent=0.0,
        config=make_config(),
        today="2024-12-15"
    )
    
    checks = {c["rule"]: c for c in result["checks"]}
    assert checks["PAY-003"]["passed"] == True


def test_amount_one_paisa_over_tolerance():
    """Hold if amount one paisa over tolerance."""
    # Invoice ₹1000, order ₹1050.01 → difference ₹50.01, tolerance ₹50 → FAIL
    result = decide_payment(
        invoice=make_invoice(amount=1000.0),
        supplier=make_supplier(),
        order={"total": 1050.01},
        earlier_payments=[
            {"supplier_id": "SUP-001", "invoice_no": "INV-099", "amount": 500.0, "invoice_date": "2024-12-01"}
        ],
        week_spent=0.0,
        config=make_config(),
        today="2024-12-15"
    )
    
    assert result["decision"] == "waiting_for_review"
    assert result["decided_by"] == "PAY-003"
    assert result["reason"] == "amount_mismatch"


# PAY-004: Budget tests
def test_budget_within_limit():
    """Pay if within budget."""
    result = decide_payment(
        invoice=make_invoice(amount=1000.0),
        supplier=make_supplier(),
        order={"total": 1000.0},
        earlier_payments=[
            {"supplier_id": "SUP-001", "invoice_no": "INV-099", "amount": 500.0, "invoice_date": "2024-12-01"}
        ],
        week_spent=5000.0,  # Spent + 1000 = 6000 < 10000
        config=make_config(weekly_budget=10000.0),
        today="2024-12-15"
    )
    
    checks = {c["rule"]: c for c in result["checks"]}
    assert checks["PAY-004"]["passed"] == True


def test_budget_exactly_at_limit():
    """Pay if exactly at budget."""
    result = decide_payment(
        invoice=make_invoice(amount=1000.0),
        supplier=make_supplier(),
        order={"total": 1000.0},
        earlier_payments=[
            {"supplier_id": "SUP-001", "invoice_no": "INV-099", "amount": 500.0, "invoice_date": "2024-12-01"}
        ],
        week_spent=9000.0,  # Spent + 1000 = exactly 10000
        config=make_config(weekly_budget=10000.0),
        today="2024-12-15"
    )
    
    checks = {c["rule"]: c for c in result["checks"]}
    assert checks["PAY-004"]["passed"] == True


def test_budget_one_paisa_over():
    """Hold if one paisa over budget."""
    result = decide_payment(
        invoice=make_invoice(amount=1000.01),
        supplier=make_supplier(),
        order={"total": 1000.01},
        earlier_payments=[
            {"supplier_id": "SUP-001", "invoice_no": "INV-099", "amount": 500.0, "invoice_date": "2024-12-01"}
        ],
        week_spent=9000.0,  # Spent + 1000.01 = 10000.01 > 10000
        config=make_config(weekly_budget=10000.0),
        today="2024-12-15"
    )
    
    assert result["decision"] == "waiting_for_review"
    assert result["decided_by"] == "PAY-004"
    assert result["reason"] == "over_budget"


# AUTO-001: Auto-pay eligibility tests
def test_auto_pay_over_limit():
    """Hold if over auto-pay limit."""
    result = decide_payment(
        invoice=make_invoice(amount=6000.0),  # Over 5000 limit
        supplier=make_supplier(),
        order={"total": 6000.0},
        earlier_payments=[
            {"supplier_id": "SUP-001", "invoice_no": "INV-099", "amount": 500.0, "invoice_date": "2024-12-01"}
        ],
        week_spent=0.0,
        config=make_config(autopay_limit=5000.0),
        today="2024-12-15"
    )
    
    assert result["decision"] == "waiting_for_review"
    assert result["decided_by"] == "AUTO-001"
    assert result["reason"] == "over_limit"


def test_auto_pay_exactly_at_limit():
    """Pay if exactly at auto-pay limit."""
    result = decide_payment(
        invoice=make_invoice(amount=5000.0),  # Exactly at limit
        supplier=make_supplier(),
        order={"total": 5000.0},
        earlier_payments=[
            {"supplier_id": "SUP-001", "invoice_no": "INV-099", "amount": 500.0, "invoice_date": "2024-12-01"}
        ],
        week_spent=0.0,
        config=make_config(autopay_limit=5000.0),
        today="2024-12-15"
    )
    
    assert result["decision"] == "autopaid"


def test_auto_pay_new_supplier():
    """Hold if supplier never paid before."""
    result = decide_payment(
        invoice=make_invoice(supplier_id="SUP-002"),
        supplier=make_supplier(supplier_id="SUP-002"),
        order={"total": 1000.0},
        earlier_payments=[
            {"supplier_id": "SUP-001", "invoice_no": "INV-099", "amount": 500.0, "invoice_date": "2024-12-01"}
        ],  # No SUP-002 in history
        week_spent=0.0,
        config=make_config(),
        today="2024-12-15"
    )
    
    assert result["decision"] == "waiting_for_review"
    assert result["decided_by"] == "AUTO-001"
    assert result["reason"] == "new_supplier"


def test_auto_pay_low_confidence():
    """Hold if confidence below threshold."""
    result = decide_payment(
        invoice=make_invoice(confidence=0.75),  # Below 0.8 threshold
        supplier=make_supplier(),
        order={"total": 1000.0},
        earlier_payments=[
            {"supplier_id": "SUP-001", "invoice_no": "INV-099", "amount": 500.0, "invoice_date": "2024-12-01"}
        ],
        week_spent=0.0,
        config=make_config(confidence_threshold=0.8),
        today="2024-12-15"
    )
    
    assert result["decision"] == "waiting_for_review"
    assert result["decided_by"] == "AUTO-001"
    assert result["reason"] == "low_confidence"


# Clean invoice: all checks pass
def test_clean_invoice_pays():
    """Pay clean invoice that passes all checks."""
    result = decide_payment(
        invoice=make_invoice(),
        supplier=make_supplier(),
        order={"total": 1000.0},
        earlier_payments=[
            {"supplier_id": "SUP-001", "invoice_no": "INV-099", "amount": 500.0, "invoice_date": "2024-12-01"}
        ],
        week_spent=0.0,
        config=make_config(),
        today="2024-12-15"
    )
    
    assert result["decision"] == "autopaid"
    assert result["decided_by"] == "AUTO-001"
    assert result["reason"] is None
    assert len(result["checks"]) == 7  # The fail-safe and all 6 rules


# Fail-safe tests
def test_fail_safe_missing_field():
    """Hold if required field missing."""
    result = decide_payment(
        invoice={"supplier_id": "SUP-001"},  # Missing invoice_no, amount, etc.
        supplier=make_supplier(),
        order={"total": 1000.0},
        earlier_payments=[],
        week_spent=0.0,
        config=make_config(),
        today="2024-12-15"
    )
    
    assert result["decision"] == "waiting_for_review"
    assert result["decided_by"] == "FAIL_SAFE"
    assert result["reason"] == "missing_data"


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
