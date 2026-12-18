"""
Tests for dashboard functions (Module 6).
"""

import pytest
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo
from src.dashboard import (
    week_bounds,
    weekly_summary,
    format_indian_number,
    log_line
)


# ============================================================
# Tests: week_bounds
# ============================================================

def test_week_bounds_monday():
    """Test week bounds when today is Monday."""
    ist = ZoneInfo("Asia/Kolkata")
    monday = datetime(2025, 1, 13, 10, 30, tzinfo=ist)  # Monday
    
    start, end = week_bounds(monday)
    
    assert start.date().isoformat() == "2025-01-13"
    assert start.hour == 0
    assert start.minute == 0
    assert start.second == 0
    
    assert end.date().isoformat() == "2025-01-19"
    assert end.hour == 23
    assert end.minute == 59
    assert end.second == 59


def test_week_bounds_sunday():
    """Test week bounds when today is Sunday."""
    ist = ZoneInfo("Asia/Kolkata")
    sunday = datetime(2025, 1, 19, 10, 30, tzinfo=ist)  # Sunday
    
    start, end = week_bounds(sunday)
    
    assert start.date().isoformat() == "2025-01-13"
    assert end.date().isoformat() == "2025-01-19"


def test_week_bounds_wednesday():
    """Test week bounds when today is Wednesday."""
    ist = ZoneInfo("Asia/Kolkata")
    wednesday = datetime(2025, 1, 15, 14, 30, tzinfo=ist)
    
    start, end = week_bounds(wednesday)
    
    assert start.date().isoformat() == "2025-01-13"
    assert end.date().isoformat() == "2025-01-19"


def test_week_bounds_spans_exactly_7_days():
    """Test that week bounds span exactly 7 days."""
    ist = ZoneInfo("Asia/Kolkata")
    today = datetime(2025, 1, 15, tzinfo=ist)
    
    start, end = week_bounds(today)
    
    # From Monday 00:00 to Sunday 23:59 is 6 days, 23 hours, 59 minutes, 59 seconds
    duration = end - start
    assert duration.days == 6
    assert duration.seconds == 86399  # 23:59:59


def test_week_bounds_sunday_night():
    """Test payment at Sunday 23:59 is in this week."""
    ist = ZoneInfo("Asia/Kolkata")
    sunday_night = datetime(2025, 1, 19, 23, 59, 0, tzinfo=ist)
    
    start, end = week_bounds(sunday_night)
    
    assert start.date().isoformat() == "2025-01-13"
    assert end.date().isoformat() == "2025-01-19"
    assert start <= sunday_night <= end


def test_week_bounds_monday_morning():
    """Test payment at Monday 00:00 is in next week."""
    ist = ZoneInfo("Asia/Kolkata")
    
    # Sunday 23:59 - in this week
    sunday_night = datetime(2025, 1, 19, 23, 59, 59, tzinfo=ist)
    start1, end1 = week_bounds(sunday_night)
    
    # Monday 00:00 - in next week
    monday_morning = datetime(2025, 1, 20, 0, 0, 0, tzinfo=ist)
    start2, end2 = week_bounds(monday_morning)
    
    # They should be in different weeks
    assert end1 < monday_morning
    assert start2 == monday_morning.replace(hour=0, minute=0, second=0, microsecond=0)


# ============================================================
# Tests: weekly_summary
# ============================================================

def test_weekly_summary_empty():
    """Test weekly summary with no payments."""
    ist = ZoneInfo("Asia/Kolkata")
    today = datetime(2025, 1, 15, tzinfo=ist)
    
    summary = weekly_summary(
        payments=[],
        held=[],
        config={"weekly_budget": 10000.0},
        today=today
    )
    
    assert summary["budget"] == 10000.0
    assert summary["paid"] == 0.0
    assert summary["pending"] == 0.0
    assert summary["remaining"] == 10000.0
    assert summary["over_budget"] is False
    assert summary["week_start"] == "2025-01-13"
    assert summary["week_end"] == "2025-01-19"


def test_weekly_summary_with_payments():
    """Test weekly summary with paid invoices."""
    ist = ZoneInfo("Asia/Kolkata")
    today = datetime(2025, 1, 15, 10, 0, tzinfo=ist)
    
    payments = [
        {
            "decision": "PAY",
            "payment_status": "paid",
            "amount": 3000.0,
            "paid_at": "2025-01-14T10:00:00+05:30"
        },
        {
            "decision": "PAY",
            "payment_status": "paid",
            "amount": 2500.0,
            "paid_at": "2025-01-15T14:00:00+05:30"
        }
    ]
    
    summary = weekly_summary(
        payments=payments,
        held=[],
        config={"weekly_budget": 10000.0},
        today=today
    )
    
    assert summary["paid"] == 5500.0
    assert summary["pending"] == 0.0
    assert summary["remaining"] == 4500.0
    assert summary["over_budget"] is False


def test_weekly_summary_with_held():
    """Test weekly summary with held invoices."""
    ist = ZoneInfo("Asia/Kolkata")
    today = datetime(2025, 1, 15, tzinfo=ist)
    
    held = [
        {"decision": "HOLD", "amount": 2000.0},
        {"decision": "HOLD", "amount": 1500.0}
    ]
    
    summary = weekly_summary(
        payments=[],
        held=held,
        config={"weekly_budget": 10000.0},
        today=today
    )
    
    assert summary["paid"] == 0.0
    assert summary["pending"] == 3500.0
    assert summary["remaining"] == 6500.0
    assert summary["over_budget"] is False


def test_weekly_summary_over_budget():
    """Test weekly summary when over budget."""
    ist = ZoneInfo("Asia/Kolkata")
    today = datetime(2025, 1, 15, tzinfo=ist)
    
    payments = [
        {
            "decision": "PAY",
            "payment_status": "paid",
            "amount": 8000.0,
            "paid_at": "2025-01-14T10:00:00+05:30"
        }
    ]
    
    held = [
        {"decision": "HOLD", "amount": 3000.0}
    ]
    
    summary = weekly_summary(
        payments=payments,
        held=held,
        config={"weekly_budget": 10000.0},
        today=today
    )
    
    assert summary["paid"] == 8000.0
    assert summary["pending"] == 3000.0
    assert summary["remaining"] == -1000.0
    assert summary["over_budget"] is True


def test_weekly_summary_exactly_at_budget():
    """Test weekly summary exactly at budget."""
    ist = ZoneInfo("Asia/Kolkata")
    today = datetime(2025, 1, 15, tzinfo=ist)
    
    payments = [
        {
            "decision": "PAY",
            "payment_status": "paid",
            "amount": 7000.0,
            "paid_at": "2025-01-14T10:00:00+05:30"
        }
    ]
    
    held = [
        {"decision": "HOLD", "amount": 3000.0}
    ]
    
    summary = weekly_summary(
        payments=payments,
        held=held,
        config={"weekly_budget": 10000.0},
        today=today
    )
    
    assert summary["paid"] == 7000.0
    assert summary["pending"] == 3000.0
    assert summary["remaining"] == 0.0
    assert summary["over_budget"] is False


def test_weekly_summary_excludes_blocked():
    """Test that blocked payments don't count."""
    ist = ZoneInfo("Asia/Kolkata")
    today = datetime(2025, 1, 15, tzinfo=ist)
    
    payments = [
        {
            "decision": "PAY",
            "payment_status": "paid",
            "amount": 3000.0,
            "paid_at": "2025-01-14T10:00:00+05:30"
        },
        {
            "decision": "BLOCK",
            "payment_status": "blocked",
            "amount": 5000.0,
            "paid_at": "2025-01-15T10:00:00+05:30"
        }
    ]
    
    summary = weekly_summary(
        payments=payments,
        held=[],
        config={"weekly_budget": 10000.0},
        today=today
    )
    
    # Only the PAY should count
    assert summary["paid"] == 3000.0
    assert summary["remaining"] == 7000.0


def test_weekly_summary_excludes_failed_payments():
    """Test that failed payments don't count."""
    ist = ZoneInfo("Asia/Kolkata")
    today = datetime(2025, 1, 15, tzinfo=ist)
    
    payments = [
        {
            "decision": "PAY",
            "payment_status": "paid",
            "amount": 3000.0,
            "paid_at": "2025-01-14T10:00:00+05:30"
        },
        {
            "decision": "PAY",
            "payment_status": "failed",
            "amount": 5000.0,
            "paid_at": "2025-01-15T10:00:00+05:30"
        }
    ]
    
    summary = weekly_summary(
        payments=payments,
        held=[],
        config={"weekly_budget": 10000.0},
        today=today
    )
    
    # Only the successful payment should count
    assert summary["paid"] == 3000.0


def test_weekly_summary_excludes_previous_week():
    """Test that payments from previous week don't count."""
    ist = ZoneInfo("Asia/Kolkata")
    today = datetime(2025, 1, 15, tzinfo=ist)  # Week of Jan 13-19
    
    payments = [
        {
            "decision": "PAY",
            "payment_status": "paid",
            "amount": 3000.0,
            "paid_at": "2025-01-15T10:00:00+05:30"  # This week
        },
        {
            "decision": "PAY",
            "payment_status": "paid",
            "amount": 5000.0,
            "paid_at": "2025-01-10T10:00:00+05:30"  # Previous week
        }
    ]
    
    summary = weekly_summary(
        payments=payments,
        held=[],
        config={"weekly_budget": 10000.0},
        today=today
    )
    
    # Only this week's payment should count
    assert summary["paid"] == 3000.0


# ============================================================
# Tests: format_indian_number
# ============================================================

def test_format_indian_number_thousands():
    """Test formatting numbers in thousands."""
    assert format_indian_number(1000) == "1,000.00"
    assert format_indian_number(10000) == "10,000.00"


def test_format_indian_number_lakhs():
    """Test formatting numbers in lakhs."""
    assert format_indian_number(100000) == "1,00,000.00"
    assert format_indian_number(500000) == "5,00,000.00"


def test_format_indian_number_crores():
    """Test formatting numbers in crores."""
    assert format_indian_number(10000000) == "1,00,00,000.00"
    assert format_indian_number(50000000) == "5,00,00,000.00"


def test_format_indian_number_mixed():
    """Test formatting mixed amounts."""
    assert format_indian_number(124500) == "1,24,500.00"
    assert format_indian_number(1234567) == "12,34,567.00"


def test_format_indian_number_small():
    """Test formatting small amounts."""
    assert format_indian_number(100) == "100.00"
    assert format_indian_number(50) == "50.00"


def test_format_indian_number_decimals():
    """Test formatting with decimal places."""
    assert format_indian_number(1234.56) == "1,234.56"
    assert format_indian_number(123456.78) == "1,23,456.78"


def test_format_indian_number_negative():
    """Test formatting negative numbers."""
    assert format_indian_number(-1000) == "-1,000.00"
    assert format_indian_number(-124500) == "-1,24,500.00"


# ============================================================
# Tests: log_line
# ============================================================

def test_log_line_paid_simple():
    """Test log line for paid invoice."""
    record = {
        "decision": "PAY",
        "amount": 4200.0,
        "supplier_name": "Sharma Traders",
        "invoice_no": "INV-102",
        "decided_by": "AUTO-001",
        "checks": []
    }
    
    line = log_line(record)
    
    assert "Paid ₹4,200.00" in line
    assert "Sharma Traders" in line
    assert "INV-102" in line
    assert "AUTO-001" in line


def test_log_line_paid_with_order():
    """Test log line for paid invoice with order match."""
    record = {
        "decision": "PAY",
        "amount": 4200.0,
        "supplier_name": "Sharma Traders",
        "invoice_no": "INV-102",
        "decided_by": "AUTO-001",
        "checks": [
            {"check": "order_match", "passed": True, "order_id": "PO-17"}
        ]
    }
    
    line = log_line(record)
    
    assert "matched order PO-17" in line


def test_log_line_paid_with_bank_verified():
    """Test log line for paid invoice with bank verification."""
    record = {
        "decision": "PAY",
        "amount": 4200.0,
        "supplier_name": "Sharma Traders",
        "invoice_no": "INV-102",
        "decided_by": "AUTO-001",
        "checks": [
            {"check": "bank_details", "passed": True}
        ]
    }
    
    line = log_line(record)
    
    assert "bank details verified" in line


def test_log_line_held():
    """Test log line for held invoice."""
    record = {
        "decision": "HOLD",
        "amount": 5000.0,
        "supplier_name": "ABC Traders",
        "invoice_no": "ABC-123",
        "reason": "Amount exceeds auto-pay limit"
    }
    
    line = log_line(record)
    
    assert "Held ₹5,000.00" in line
    assert "ABC Traders" in line
    assert "ABC-123" in line
    assert "Amount exceeds auto-pay limit" in line


def test_log_line_blocked():
    """Test log line for blocked invoice."""
    record = {
        "decision": "BLOCK",
        "amount": 3500.0,
        "supplier_name": "XYZ Corp",
        "invoice_no": "XYZ-999",
        "reason": "Duplicate payment detected"
    }
    
    line = log_line(record)
    
    assert "Blocked ₹3,500.00" in line
    assert "XYZ Corp" in line
    assert "XYZ-999" in line
    assert "Duplicate payment detected" in line


def test_log_line_indian_formatting():
    """Test that log line uses Indian number formatting."""
    record = {
        "decision": "PAY",
        "amount": 124500.0,
        "supplier_name": "Test Supplier",
        "invoice_no": "TEST-001",
        "checks": []
    }
    
    line = log_line(record)
    
    # Should use Indian grouping: 1,24,500
    assert "₹1,24,500.00" in line


def test_log_line_complete_flow():
    """Test log line with all details."""
    record = {
        "decision": "PAY",
        "amount": 4200.0,
        "supplier_name": "Sharma Traders",
        "invoice_no": "INV-102",
        "decided_by": "AUTO-001",
        "checks": [
            {"check": "duplicate", "passed": True},
            {"check": "bank_details", "passed": True},
            {"check": "order_match", "passed": True, "order_id": "PO-17"},
            {"check": "budget", "passed": True},
            {"check": "auto_pay", "passed": True}
        ]
    }
    
    line = log_line(record)
    
    # Should include key facts only (not all checks)
    assert "Paid ₹4,200.00" in line
    assert "Sharma Traders" in line
    assert "INV-102" in line
    assert "matched order PO-17" in line
    assert "bank details verified" in line
    assert "auto-approved (AUTO-001)" in line
