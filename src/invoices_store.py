"""In-memory invoice store with sample data."""

from datetime import datetime, timedelta
from typing import List, Dict, Any, Optional


# Sample invoices for demo (in-memory)
_INVOICES = [
    {
        "invoice_id": "INV-1001",
        "supplier_id": "SUP-001",
        "supplier_name": "Sharma Traders",
        "invoice_no": "ST-2024-101",
        "amount": 4200.00,
        "invoice_date": "2024-12-10",
        "due_date": "2024-12-25",
        "account_no": "1234567890",
        "ifsc": "HDFC0001234",
        "upi_id": "sharma@paytm",
        "status": "paid",
        "paid_at": "2024-12-12T10:30:00",
        "decided_by": "AUTO-001",
        "reason": None,
    },
    {
        "invoice_id": "INV-1002",
        "supplier_id": "SUP-002",
        "supplier_name": "Patel & Sons",
        "invoice_no": "PS-2024-205",
        "amount": 8500.00,
        "invoice_date": "2024-12-14",
        "due_date": "2024-12-28",
        "account_no": "9876543210",
        "ifsc": "ICIC0005678",
        "upi_id": "patel@oksbi",
        "status": "pending",
        "paid_at": None,
        "decided_by": None,
        "reason": None,
    },
    {
        "invoice_id": "INV-1003",
        "supplier_id": "SUP-003",
        "supplier_name": "Kumar Electronics",
        "invoice_no": "KE-2024-078",
        "amount": 12000.00,
        "invoice_date": "2024-12-15",
        "due_date": "2024-12-30",
        "account_no": "5555666677",
        "ifsc": "SBIN0007890",
        "upi_id": None,
        "status": "held",
        "paid_at": None,
        "decided_by": "PAY-004",
        "reason": "over_budget",
    },
    {
        "invoice_id": "INV-1004",
        "supplier_id": "SUP-001",
        "supplier_name": "Sharma Traders",
        "invoice_no": "ST-2024-101",  # Duplicate invoice number
        "amount": 4200.00,
        "invoice_date": "2024-12-10",
        "due_date": "2024-12-25",
        "account_no": "1234567890",
        "ifsc": "HDFC0001234",
        "upi_id": "sharma@paytm",
        "status": "blocked",
        "paid_at": None,
        "decided_by": "PAY-002",
        "reason": "duplicate",
    },
    {
        "invoice_id": "INV-1005",
        "supplier_id": "SUP-004",
        "supplier_name": "Gupta Wholesale",
        "invoice_no": "GW-2024-312",
        "amount": 3500.00,
        "invoice_date": "2024-12-15",
        "due_date": "2024-12-29",
        "account_no": "1122334455",
        "ifsc": "HDFC0002345",
        "upi_id": "gupta@paytm",
        "status": "held",
        "paid_at": None,
        "decided_by": "PAY-006",
        "reason": "bank_changed",
    },
    {
        "invoice_id": "INV-1006",
        "supplier_id": "SUP-002",
        "supplier_name": "Patel & Sons",
        "invoice_no": "PS-2024-206",
        "amount": 2800.00,
        "invoice_date": "2024-12-16",
        "due_date": "2024-12-30",
        "account_no": "9876543210",
        "ifsc": "ICIC0005678",
        "upi_id": "patel@oksbi",
        "status": "pending",
        "paid_at": None,
        "decided_by": None,
        "reason": None,
    },
]


def mask_account_no(account_no: str) -> str:
    """Mask account number: show last 4 digits only."""
    if not account_no or len(account_no) < 4:
        return "****"
    return "XXXXXX" + account_no[-4:]


def mask_upi_id(upi_id: Optional[str]) -> Optional[str]:
    """Mask UPI ID: show first 2 chars and domain."""
    if not upi_id:
        return None
    parts = upi_id.split("@")
    if len(parts) != 2:
        return "XX@unknown"
    return parts[0][:2] + "***@" + parts[1]


def status_words(invoice: Dict[str, Any]) -> str:
    """
    Convert status to plain language for the AI.
    
    Examples:
    - "Waiting for review"
    - "Paid on 2024-12-12"
    - "Blocked: duplicate"
    - "Held: over_budget"
    """
    status = invoice["status"]
    
    if status == "pending":
        return "Waiting for review"
    elif status == "paid":
        paid_at = invoice.get("paid_at")
        if paid_at:
            # Format date nicely
            try:
                dt = datetime.fromisoformat(paid_at)
                date_str = dt.strftime("%Y-%m-%d")
                return f"Paid on {date_str}"
            except (ValueError, TypeError):
                return "Paid"
        return "Paid"
    elif status == "blocked":
        reason = invoice.get("reason", "unknown")
        return f"Blocked: {reason}"
    elif status == "held":
        reason = invoice.get("reason", "review_needed")
        return f"Held: {reason}"
    elif status == "failed":
        reason = invoice.get("reason", "payment_error")
        return f"Failed: {reason}"
    else:
        return status


def get_all_invoices(asker: Optional[str] = None) -> List[Dict[str, Any]]:
    """
    Get all invoices with bank details masked, newest first.
    
    Args:
        asker: Email of the authenticated user (required for security)
    
    Returns:
        List of invoices with masked bank details, ordered newest first
    
    Raises:
        ValueError: If asker is not provided
    """
    if not asker:
        raise ValueError("Missing asker: authentication required to view invoices")
    
    # Return invoices newest first (by invoice_date, then invoice_id)
    sorted_invoices = sorted(
        _INVOICES,
        key=lambda inv: (inv["invoice_date"], inv["invoice_id"]),
        reverse=True
    )
    
    # Mask sensitive data
    result = []
    for inv in sorted_invoices:
        masked = {
            "invoice_id": inv["invoice_id"],
            "supplier_id": inv["supplier_id"],
            "supplier_name": inv["supplier_name"],
            "invoice_no": inv["invoice_no"],
            "amount": inv["amount"],
            "invoice_date": inv["invoice_date"],
            "due_date": inv["due_date"],
            "account_no": mask_account_no(inv["account_no"]),
            "ifsc": inv["ifsc"],  # IFSC is not sensitive (public routing code)
            "upi_id": mask_upi_id(inv["upi_id"]),
            "status": inv["status"],
            "status_words": status_words(inv),
            "decided_by": inv.get("decided_by"),
        }
        result.append(masked)
    
    return result


def add_invoice(invoice: Dict[str, Any]) -> str:
    """
    Add a new invoice to the store (for future modules).
    
    Args:
        invoice: Invoice data
    
    Returns:
        invoice_id of the added invoice
    """
    # Generate new invoice ID
    max_id = max([int(inv["invoice_id"].split("-")[1]) for inv in _INVOICES])
    new_id = f"INV-{max_id + 1:04d}"
    
    invoice["invoice_id"] = new_id
    _INVOICES.append(invoice)
    
    return new_id


if __name__ == "__main__":
    # Quick test
    print("Sample Invoices (newest first):")
    print("=" * 60)
    
    try:
        # Test without asker (should fail)
        get_all_invoices()
    except ValueError as e:
        print(f"✓ Security check passed: {e}\n")
    
    # Test with asker
    invoices = get_all_invoices(asker="meera@gupta-stores.test")
    
    for inv in invoices:
        print(f"{inv['invoice_id']}: {inv['supplier_name']} - ₹{inv['amount']:,.2f}")
        print(f"  Account: {inv['account_no']} (masked)")
        print(f"  UPI: {inv['upi_id'] or 'None'} (masked)")
        print(f"  Status: {inv['status_words']}")
        print()
