"""Payment decision engine - pure function with priority rules."""

from typing import Dict, List, Any, Optional, Tuple
from datetime import datetime
import re


def normalize_string(s: str) -> str:
    """Normalize string for comparison: lowercase, no spaces, no hyphens."""
    if not s:
        return ""
    # Remove spaces and hyphens, convert to lowercase
    s = s.lower()
    s = re.sub(r'[\s\-]+', '', s)
    return s


def calculate_tolerance(amount: float) -> float:
    """
    Calculate tolerance for amount matching.
    
    Returns the GREATER of:
    - 1% of amount
    - ₹50
    
    Examples:
    - ₹1,000: max(10, 50) = ₹50 (5% tolerance)
    - ₹10,000: max(100, 50) = ₹100 (1% tolerance)
    """
    percent_tolerance = amount * 0.01  # 1%
    fixed_tolerance = 50.0  # ₹50
    return max(percent_tolerance, fixed_tolerance)


def check_duplicate(
    invoice: Dict[str, Any],
    supplier: Dict[str, Any],
    earlier_payments: List[Dict[str, Any]]
) -> Dict[str, Any]:
    """
    PAY-002: Check for duplicates.
    
    Two patterns:
    1. Same supplier + invoice_no (normalized)
    2. Same supplier + amount + date
    
    Returns:
        {"passed": bool, "reason": str | None}
    """
    supplier_id = invoice.get("supplier_id")
    invoice_no = normalize_string(invoice.get("invoice_no", ""))
    amount = invoice.get("amount")
    invoice_date = invoice.get("invoice_date")
    
    for payment in earlier_payments:
        # Pattern 1: Same supplier + invoice_no
        if payment.get("supplier_id") == supplier_id:
            payment_invoice_no = normalize_string(payment.get("invoice_no", ""))
            if invoice_no and payment_invoice_no == invoice_no:
                return {
                    "passed": False,
                    "reason": "duplicate",
                    "detail": f"Same invoice number: {payment.get('invoice_no')}"
                }
        
        # Pattern 2: Same supplier + amount + date
        if (payment.get("supplier_id") == supplier_id and
            payment.get("amount") == amount and
            payment.get("invoice_date") == invoice_date):
            return {
                "passed": False,
                "reason": "duplicate",
                "detail": f"Same amount (₹{amount}) and date ({invoice_date})"
            }
    
    return {"passed": True, "reason": None}


def check_bank_details(
    invoice: Dict[str, Any],
    supplier: Dict[str, Any]
) -> Dict[str, Any]:
    """
    PAY-006: Verify bank details match supplier master.
    
    All three must match:
    - account_no
    - ifsc
    - upi_id (can both be None)
    
    Returns:
        {"passed": bool, "reason": str | None}
    """
    # Check account number
    if invoice.get("account_no") != supplier.get("account_no"):
        return {
            "passed": False,
            "reason": "bank_changed",
            "detail": "Account number differs from supplier master"
        }
    
    # Check IFSC
    if invoice.get("ifsc") != supplier.get("ifsc"):
        return {
            "passed": False,
            "reason": "bank_changed",
            "detail": "IFSC code differs from supplier master"
        }
    
    # Check UPI (both None is OK)
    invoice_upi = invoice.get("upi_id")
    supplier_upi = supplier.get("upi_id")
    if invoice_upi != supplier_upi:
        return {
            "passed": False,
            "reason": "bank_changed",
            "detail": "UPI ID differs from supplier master"
        }
    
    return {"passed": True, "reason": None}


def check_order_match(
    invoice: Dict[str, Any],
    order: Optional[Dict[str, Any]]
) -> Dict[str, Any]:
    """
    PAY-003: Check if invoice matches a purchase order.
    
    Requirements:
    - Order exists
    - Amount within tolerance (1% OR ₹50, whichever is greater)
    
    Returns:
        {"passed": bool, "reason": str | None}
    """
    if not order:
        return {
            "passed": False,
            "reason": "no_order",
            "detail": "No matching purchase order found"
        }
    
    invoice_amount = invoice.get("amount", 0)
    order_total = order.get("total", 0)
    
    # Calculate tolerance
    tolerance = calculate_tolerance(order_total)
    difference = abs(invoice_amount - order_total)
    
    if difference > tolerance:
        return {
            "passed": False,
            "reason": "amount_mismatch",
            "detail": f"Invoice ₹{invoice_amount} differs from order ₹{order_total} by ₹{difference:.2f} (tolerance: ₹{tolerance:.2f})"
        }
    
    return {"passed": True, "reason": None}


def check_budget(
    invoice: Dict[str, Any],
    week_spent: float,
    config: Dict[str, Any]
) -> Dict[str, Any]:
    """
    PAY-004: Check weekly budget.
    
    week_spent + this invoice must be <= weekly_budget
    
    Returns:
        {"passed": bool, "reason": str | None}
    """
    weekly_budget = config.get("weekly_budget", 0)
    invoice_amount = invoice.get("amount", 0)
    
    total_would_be = week_spent + invoice_amount
    
    if total_would_be > weekly_budget:
        return {
            "passed": False,
            "reason": "over_budget",
            "detail": f"Would spend ₹{total_would_be:.2f}, budget is ₹{weekly_budget:.2f}"
        }
    
    return {"passed": True, "reason": None}


def check_auto_pay_eligibility(
    invoice: Dict[str, Any],
    supplier: Dict[str, Any],
    earlier_payments: List[Dict[str, Any]],
    config: Dict[str, Any]
) -> Dict[str, Any]:
    """
    AUTO-001: Check auto-pay eligibility.
    
    All 4 conditions must pass:
    1. Amount <= auto_pay_limit
    2. Supplier has been paid before (not new)
    3. No suspicious text (order-like patterns)
    4. Confidence >= threshold
    
    Returns:
        {"passed": bool, "reason": str | None}
    """
    auto_pay_limit = config.get("auto_pay_limit", 0)
    confidence_threshold = config.get("confidence_threshold", 0.8)
    
    # Condition 1: Amount check
    invoice_amount = invoice.get("amount", 0)
    if invoice_amount > auto_pay_limit:
        return {
            "passed": False,
            "reason": "over_limit",
            "detail": f"Amount ₹{invoice_amount} exceeds auto-pay limit ₹{auto_pay_limit}"
        }
    
    # Condition 2: Supplier history
    supplier_id = supplier.get("supplier_id")
    has_history = any(p.get("supplier_id") == supplier_id for p in earlier_payments)
    if not has_history:
        return {
            "passed": False,
            "reason": "new_supplier",
            "detail": "Supplier has not been paid before"
        }
    
    # Condition 3: No order-like text
    # Look for patterns like "PO-", "Order", "Purchase"
    text_to_check = " ".join([
        str(invoice.get("invoice_no", "")),
        str(invoice.get("description", "")),
        str(invoice.get("notes", ""))
    ]).lower()
    
    suspicious_patterns = [r'\bpo-\d+', r'\border\s+\d+', r'\bpurchase\s+order']
    for pattern in suspicious_patterns:
        if re.search(pattern, text_to_check):
            return {
                "passed": False,
                "reason": "suspicious_text",
                "detail": "Invoice contains order-like references"
            }
    
    # Condition 4: Confidence check
    confidence = invoice.get("confidence", 0.0)
    if confidence < confidence_threshold:
        return {
            "passed": False,
            "reason": "low_confidence",
            "detail": f"Confidence {confidence:.2f} below threshold {confidence_threshold:.2f}"
        }
    
    return {"passed": True, "reason": None}


def decide_payment(
    invoice: Dict[str, Any],
    supplier: Dict[str, Any],
    order: Optional[Dict[str, Any]],
    earlier_payments: List[Dict[str, Any]],
    week_spent: float,
    config: Dict[str, Any],
    today: str
) -> Dict[str, Any]:
    """
    Decide whether to pay, hold, or block an invoice.
    
    Pure function - no I/O, no database, no clock.
    
    Priority order:
    1. PAY-002: Check for duplicates → BLOCKED if fails
    2. PAY-006: Check bank details → WAITING_FOR_REVIEW if fails
    3. PAY-004: Check budget → WAITING_FOR_REVIEW if fails
    4. AUTO-001: Check auto-pay eligibility → WAITING_FOR_REVIEW if fails
    5. All pass → AUTOPAID
    
    Args:
        invoice: Invoice data (amount, supplier_id, invoice_no, etc.)
        supplier: Supplier master data (account_no, ifsc, upi_id)
        order: Purchase order if exists (can be None)
        earlier_payments: List of already-paid invoices
        week_spent: Amount already spent this week (paid only, not pending)
        config: Configuration (weekly_budget, auto_pay_limit, etc.)
        today: Current date as ISO string (for future use)
    
    Returns:
        {
            "decision": "autopaid" | "waiting_for_review" | "blocked",
            "decided_by": "PAY-002" | "PAY-006" | etc,
            "reason": "duplicate" | "bank_changed" | None,
            "checks": [
                {"rule": "PAY-002", "passed": bool, "reason": str | None},
                ...
            ]
        }
    """
    # Fail-safe: check for required fields
    required_invoice_fields = ["supplier_id", "invoice_no", "amount", "invoice_date"]
    for field in required_invoice_fields:
        if field not in invoice or invoice[field] is None:
            return {
                "decision": "waiting_for_review",
                "decided_by": "FAIL_SAFE",
                "reason": "missing_data",
                "checks": [{
                    "rule": "FAIL_SAFE",
                    "passed": False,
                    "reason": f"Missing required field: {field}"
                }]
            }
    
    # Run checks in priority order
    checks = []
    
    # 1. PAY-002: Duplicates (BLOCK if fails)
    dup_check = check_duplicate(invoice, supplier, earlier_payments)
    checks.append({"rule": "PAY-002", **dup_check})
    if not dup_check["passed"]:
        return {
            "decision": "blocked",
            "decided_by": "PAY-002",
            "reason": dup_check["reason"],
            "checks": checks
        }
    
    # 2. PAY-006: Bank details (WAITING_FOR_REVIEW if fails)
    bank_check = check_bank_details(invoice, supplier)
    checks.append({"rule": "PAY-006", **bank_check})
    if not bank_check["passed"]:
        return {
            "decision": "waiting_for_review",
            "decided_by": "PAY-006",
            "reason": bank_check["reason"],
            "checks": checks
        }
    
    # 3. PAY-003: Order match - If order exists and matches, AUTO-APPROVE
    if order:
        order_check = check_order_match(invoice, order)
        checks.append({"rule": "PAY-003", **order_check})
        if order_check["passed"]:
            # Order exists and matches - AUTOPAY immediately
            return {
                "decision": "autopaid",
                "decided_by": "PAY-003",
                "reason": f"Matched with purchase order {order.get('order_id')}",
                "checks": checks
            }
    
    # 4. PAY-004: Budget (WAITING_FOR_REVIEW if fails)
    budget_check = check_budget(invoice, week_spent, config)
    checks.append({"rule": "PAY-004", **budget_check})
    if not budget_check["passed"]:
        return {
            "decision": "waiting_for_review",
            "decided_by": "PAY-004",
            "reason": budget_check["reason"],
            "checks": checks
        }
    
    # 5. AUTO-001: Auto-pay eligibility (WAITING_FOR_REVIEW if fails)
    auto_check = check_auto_pay_eligibility(invoice, supplier, earlier_payments, config)
    checks.append({"rule": "AUTO-001", **auto_check})
    if not auto_check["passed"]:
        return {
            "decision": "waiting_for_review",
            "decided_by": "AUTO-001",
            "reason": auto_check["reason"],
            "checks": checks
        }
    
    # All checks passed - AUTOPAID
    return {
        "decision": "autopaid",
        "decided_by": "AUTO-001",
        "reason": None,
        "checks": checks
    }


if __name__ == "__main__":
    # Quick smoke test
    print("decide_payment() - Smoke Test")
    print("=" * 70)
    
    # Test 1: Clean invoice (should pay)
    result = decide_payment(
        invoice={
            "supplier_id": "SUP-001",
            "invoice_no": "INV-100",
            "amount": 1000.0,
            "invoice_date": "2024-12-15",
            "account_no": "1234567890",
            "ifsc": "HDFC0001234",
            "upi_id": "test@paytm",
            "confidence": 0.95,
        },
        supplier={
            "supplier_id": "SUP-001",
            "account_no": "1234567890",
            "ifsc": "HDFC0001234",
            "upi_id": "test@paytm",
        },
        order={"total": 1000.0},
        earlier_payments=[
            {"supplier_id": "SUP-001", "invoice_no": "INV-099", "amount": 500.0, "invoice_date": "2024-12-01"}
        ],
        week_spent=2000.0,
        config={"weekly_budget": 10000.0, "auto_pay_limit": 5000.0, "confidence_threshold": 0.8},
        today="2024-12-15"
    )
    print(f"Test 1 (clean): {result['decision']} by {result['decided_by']}")
    
    # Test 2: Duplicate (should block)
    result = decide_payment(
        invoice={
            "supplier_id": "SUP-001",
            "invoice_no": "INV-099",  # Same as earlier payment
            "amount": 1000.0,
            "invoice_date": "2024-12-15",
            "account_no": "1234567890",
            "ifsc": "HDFC0001234",
            "upi_id": "test@paytm",
            "confidence": 0.95,
        },
        supplier={
            "supplier_id": "SUP-001",
            "account_no": "1234567890",
            "ifsc": "HDFC0001234",
            "upi_id": "test@paytm",
        },
        order={"total": 1000.0},
        earlier_payments=[
            {"supplier_id": "SUP-001", "invoice_no": "INV-099", "amount": 500.0, "invoice_date": "2024-12-01"}
        ],
        week_spent=2000.0,
        config={"weekly_budget": 10000.0, "auto_pay_limit": 5000.0, "confidence_threshold": 0.8},
        today="2024-12-15"
    )
    print(f"Test 2 (duplicate): {result['decision']} by {result['decided_by']} - {result['reason']}")
    
    # Test 3: Bank changed (should hold)
    result = decide_payment(
        invoice={
            "supplier_id": "SUP-001",
            "invoice_no": "INV-100",
            "amount": 1000.0,
            "invoice_date": "2024-12-15",
            "account_no": "9999999999",  # Different account
            "ifsc": "HDFC0001234",
            "upi_id": "test@paytm",
            "confidence": 0.95,
        },
        supplier={
            "supplier_id": "SUP-001",
            "account_no": "1234567890",
            "ifsc": "HDFC0001234",
            "upi_id": "test@paytm",
        },
        order={"total": 1000.0},
        earlier_payments=[
            {"supplier_id": "SUP-001", "invoice_no": "INV-099", "amount": 500.0, "invoice_date": "2024-12-01"}
        ],
        week_spent=2000.0,
        config={"weekly_budget": 10000.0, "auto_pay_limit": 5000.0, "confidence_threshold": 0.8},
        today="2024-12-15"
    )
    print(f"Test 3 (bank changed): {result['decision']} by {result['decided_by']} - {result['reason']}")
    
    print("\n✅ Smoke tests complete!")
