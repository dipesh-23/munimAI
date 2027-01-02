"""
Dashboard logic for MunimAI (Module 6).
Pure functions for weekly budget summary and payment log formatting.
"""

from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo
from typing import Any, Optional

INDIA = ZoneInfo("Asia/Kolkata")

# What every page and export shows for a value that could not be read
NOT_READ = "Not read"


def shown(value: Any) -> str:
    """A saved value as text, or "Not read" if it is missing."""
    return NOT_READ if value is None or str(value).strip() == "" else str(value)


def rupees(amount: Optional[float], decimals: int = 2, sign: str = "₹") -> str:
    """An amount with its sign, such as ₹5400.00, or "Not read" if it is missing."""
    return NOT_READ if amount is None else f"{sign}{amount:.{decimals}f}"


def india_time(saved: Any) -> Optional[datetime]:
    """
    A saved time as a time in India, or None if it is missing or unreadable.
    
    Times are saved in UTC, without saying so. India is five and a half hours ahead:
    Sunday 20:30 in UTC is already Monday 02:00 there. This is the only function that
    makes this change.
    """
    try:
        moment = datetime.fromisoformat(str(saved))
    except ValueError:
        return None
    if moment.tzinfo is None:
        moment = moment.replace(tzinfo=timezone.utc)
    return moment.astimezone(INDIA)


def week_bounds(today: datetime) -> tuple[datetime, datetime]:
    """
    Calculate Monday 00:00:00 to Sunday 23:59:59 for the week containing 'today'.
    Uses IST (Indian Standard Time).
    
    Args:
        today: A datetime in IST
    
    Returns:
        (week_start, week_end) as datetime objects in IST
    
    Examples:
        >>> # If today is Wednesday 2025-01-15
        >>> week_bounds(datetime(2025, 1, 15, 14, 30, tzinfo=ZoneInfo("Asia/Kolkata")))
        (datetime(2025, 1, 13, 0, 0, tzinfo=ZoneInfo("Asia/Kolkata")),
         datetime(2025, 1, 19, 23, 59, 59, tzinfo=ZoneInfo("Asia/Kolkata")))
    """
    # Ensure we're working in IST
    ist = ZoneInfo("Asia/Kolkata")
    if today.tzinfo is None:
        today = today.replace(tzinfo=ist)
    else:
        today = today.astimezone(ist)
    
    # Monday is 0, Sunday is 6
    days_since_monday = today.weekday()
    
    # Start of week: Monday 00:00:00
    week_start = (today - timedelta(days=days_since_monday)).replace(
        hour=0, minute=0, second=0, microsecond=0
    )
    
    # End of week: Sunday 23:59:59
    days_until_sunday = 6 - days_since_monday
    week_end = (today + timedelta(days=days_until_sunday)).replace(
        hour=23, minute=59, second=59, microsecond=999999
    )
    
    return week_start, week_end


def weekly_summary(payments: list[dict], held: list[dict], config: dict, today: datetime) -> dict:
    """
    Calculate weekly budget summary.
    
    Args:
        payments: List of payment records with 'amount', 'decision', 'payment_status', 'paid_at'
        held: List of held invoices with 'amount', 'decision'
        config: Shop config with 'weekly_budget'
        today: Current datetime in IST
    
    Returns:
        {
            "week_start": "2025-01-13",
            "week_end": "2025-01-19",
            "budget": 10000.0,
            "paid": 6500.0,
            "pending": 2000.0,
            "remaining": 1500.0,
            "over_budget": False
        }
    
    Rules:
        - Week: Monday 00:00 to Sunday 23:59 IST
        - Paid: decision='PAY' and payment_status='paid' and paid_at in this week
        - Pending: decision='HOLD' (held invoices awaiting approval)
        - Remaining: budget - (paid + pending)
        - Over budget: (paid + pending) > budget
        - An amount that could not be read is left out of every total
    """
    week_start, week_end = week_bounds(today)
    
    budget = float(config.get("weekly_budget", 0))
    
    # Calculate paid amount (only autopaid/completed invoices this week)
    paid = 0.0
    for p in payments:
        # Exclude failed payments
        payment_status = p.get("payment_status", "")
        if payment_status == "failed" or p.get("amount") is None:
            continue
            
        # Check both old and new decision values
        is_paid = (
            p.get("decision") == "autopaid" or 
            p.get("decision") == "PAY" or 
            payment_status == "completed" or
            payment_status == "paid"
        )
        
        if is_paid:
            # Check if decided_at or paid_at is in this week
            moment = india_time(p.get("paid_at") or p.get("decided_at"))
            if moment and week_start <= moment <= week_end:
                paid += float(p.get("amount", 0))
    
    # Calculate pending amount (flagged invoices: waiting_for_review, flagged, blocked, or HOLD)
    pending = 0.0
    for h in held:
        decision = h.get("decision")
        if decision in ["waiting_for_review", "flagged", "blocked", "HOLD"] and h.get("amount") is not None:
            pending += float(h.get("amount", 0))
    
    # Calculate remaining and check if over budget
    remaining = budget - (paid + pending)
    over_budget = (paid + pending) > budget
    
    return {
        "week_start": week_start.date().isoformat(),
        "week_end": week_end.date().isoformat(),
        "budget": budget,
        "paid": paid,
        "pending": pending,
        "remaining": remaining,
        "over_budget": over_budget
    }


def format_indian_number(amount: float) -> str:
    """
    Format number with Indian grouping (lakhs/crores).
    
    Args:
        amount: Number to format
    
    Returns:
        Formatted string with Indian grouping
    
    Examples:
        >>> format_indian_number(1000)
        '1,000'
        >>> format_indian_number(100000)
        '1,00,000'
        >>> format_indian_number(10000000)
        '1,00,00,000'
    """
    # Handle negative numbers
    is_negative = amount < 0
    amount = abs(amount)
    
    # Split into integer and decimal parts
    if '.' in f"{amount:.2f}":
        int_part, dec_part = f"{amount:.2f}".split('.')
    else:
        int_part = str(int(amount))
        dec_part = "00"
    
    # Remove any existing commas
    int_part = int_part.replace(',', '')
    
    # Indian grouping: last 3 digits, then groups of 2
    if len(int_part) <= 3:
        formatted = int_part
    else:
        # Last 3 digits
        last_three = int_part[-3:]
        # Remaining digits in groups of 2 from right to left
        remaining = int_part[:-3]
        
        groups = []
        while remaining:
            groups.append(remaining[-2:])
            remaining = remaining[:-2]
        
        groups.reverse()
        formatted = ','.join(groups) + ',' + last_three
    
    result = f"{formatted}.{dec_part}"
    
    if is_negative:
        result = '-' + result
    
    return result


def log_line(record: dict) -> str:
    """
    Generate one plain-language sentence for a payment record.
    
    Args:
        record: Payment record with decision, decided_by, reason, checks, amount, supplier_name, invoice_no
    
    Returns:
        One sentence describing the payment decision
    
    Examples:
        >>> log_line({
        ...     "decision": "PAY",
        ...     "decided_by": "AUTO-001",
        ...     "amount": 4200.0,
        ...     "supplier_name": "Sharma Traders",
        ...     "invoice_no": "INV-102",
        ...     "checks": [
        ...         {"check": "duplicate", "passed": True},
        ...         {"check": "bank_details", "passed": True},
        ...         {"check": "order_match", "passed": True, "order_id": "PO-17"}
        ...     ]
        ... })
        'Paid ₹4,200.00 to Sharma Traders for invoice INV-102: matched order PO-17, bank details verified.'
    """
    decision = record.get("decision", "").lower()
    supplier = record.get("supplier_name") or f"a supplier ({NOT_READ})"
    invoice_no = record.get("invoice_no") or f"({NOT_READ})"
    reason = record.get("reason", "")
    checks = record.get("checks", [])
    
    # Format amount with Indian grouping
    amount = record.get("amount")
    amount_text = f"an amount ({NOT_READ})" if amount is None else f"₹{format_indian_number(float(amount))}"
    
    # Build base sentence
    if decision in ["autopaid", "pay"]:
        base = f"Paid {amount_text} to {supplier} for invoice {invoice_no}"
        
        # Add why it was paid (key facts)
        details = []
        
        # Check for order match
        for check in checks:
            if check.get("check") == "order_match" and check.get("passed"):
                order_id = check.get("order_id")
                if order_id:
                    details.append(f"matched order {order_id}")
        
        # Check for bank verification
        for check in checks:
            if check.get("check") == "bank_details" and check.get("passed"):
                details.append("bank details verified")
        
        # Add decided_by rule
        decided_by = record.get("decided_by")
        if decided_by:
            details.append(f"auto-approved ({decided_by})")
        
        if details:
            return base + ": " + ", ".join(details) + "."
        else:
            return base + "."
    
    elif decision in ["waiting_for_review", "flagged", "hold"]:
        base = f"Held {amount_text} from {supplier} for invoice {invoice_no}"
        
        # Add reason for hold
        if reason:
            return base + f": {reason}."
        else:
            return base + "."
    
    elif decision in ["blocked", "block"]:
        base = f"Blocked {amount_text} from {supplier} for invoice {invoice_no}"
        
        # Add reason for block
        if reason:
            return base + f": {reason}."
        else:
            return base + "."
    
    else:
        # Unknown decision
        return f"Invoice {invoice_no} from {supplier} for {amount_text}: status {decision}."


def get_recent_payments(limit: int = 50) -> list[dict]:
    """
    Get recent payment records for the log.
    
    Args:
        limit: Maximum number of records to return
    
    Returns:
        List of payment records, newest first
    """
    from src.db import get_connection
    
    conn = get_connection()
    cursor = conn.cursor()
    
    cursor.execute("""
        SELECT 
            invoice_id,
            invoice_no,
            supplier_name,
            amount,
            decision,
            decided_by,
            reason,
            checks,
            decided_at,
            payment_status,
            paid_at
        FROM invoices
        WHERE decision IS NOT NULL
        ORDER BY decided_at DESC
        LIMIT ?
    """, (limit,))
    
    rows = cursor.fetchall()
    conn.close()
    
    # Convert rows to dicts and parse checks JSON
    import json
    records = []
    for row in rows:
        record = dict(row)
        if record.get("checks"):
            try:
                record["checks"] = json.loads(record["checks"])
            except (json.JSONDecodeError, TypeError):
                record["checks"] = []
        else:
            record["checks"] = []
        records.append(record)
    
    return records


def get_held_invoices() -> list[dict]:
    """
    Get invoices that are held (flagged for review).
    Includes waiting_for_review, flagged, AND blocked invoices.
    
    Returns:
        List of flagged invoice records
    """
    from src.db import get_connection
    
    conn = get_connection()
    cursor = conn.cursor()
    
    cursor.execute("""
        SELECT 
            invoice_id,
            invoice_no,
            supplier_name,
            amount,
            decision,
            reason,
            decided_at
        FROM invoices
        WHERE decision IN ('waiting_for_review', 'flagged', 'blocked')
        ORDER BY decided_at DESC
    """)
    
    rows = cursor.fetchall()
    conn.close()
    
    return [dict(row) for row in rows]


def get_blocked_invoices() -> list[dict]:
    """
    Get invoices that are blocked (duplicates, etc.).
    
    Returns:
        List of blocked invoice records
    """
    from src.db import get_connection
    
    conn = get_connection()
    cursor = conn.cursor()
    
    cursor.execute("""
        SELECT 
            invoice_id,
            invoice_no,
            supplier_name,
            amount,
            decision,
            reason,
            decided_at
        FROM invoices
        WHERE decision = 'blocked'
        ORDER BY decided_at DESC
    """)
    
    rows = cursor.fetchall()
    conn.close()
    
    return [dict(row) for row in rows]


def get_this_week_payments(today: datetime, conn=None) -> list[dict]:
    """
    Get this week's payments (Monday 00:00 to Sunday 23:59 in India), the newest first.
    
    These are the payment rows, not the invoices, so each payment counts once, in the
    week in which it was made.
    
    Args:
        today: Current datetime in IST
        conn: The caller's connection, when this is part of a locked step
    
    Returns:
        List of payment records. paid_at is the time in India.
    """
    from src.db import get_connection
    
    week_start, week_end = week_bounds(today)
    
    # Leave out payments that are days away from this week, to be faster. The exact
    # comparison is below, in India time. A time in an unusual form is always read.
    days_around = [(moment + timedelta(days=days)).strftime("%Y-%m-%d") for moment, days in [(week_start, -2), (week_end, 2)]]
    
    own_conn = get_connection() if conn is None else None
    try:
        rows = (conn or own_conn).execute("""
            SELECT 
                p.invoice_id,
                p.invoice_no,
                COALESCE(i.supplier_name, s.name) AS supplier_name,
                p.amount,
                p.paid_at,
                p.transaction_id,
                COALESCE(i.decision, '') AS decision,
                'completed' AS payment_status
            FROM payments p
            LEFT JOIN invoices i ON i.invoice_id = p.invoice_id
            LEFT JOIN suppliers s ON s.supplier_id = p.supplier_id
            WHERE p.status = 'paid'
              AND (p.paid_at NOT GLOB '[0-9][0-9][0-9][0-9]-[0-9][0-9]-[0-9][0-9]*'
                   OR substr(p.paid_at, 1, 10) BETWEEN ? AND ?)
        """, days_around).fetchall()
    finally:
        if own_conn:
            own_conn.close()
    
    payments = []
    for row in rows:
        moment = india_time(row["paid_at"])
        if moment and week_start <= moment <= week_end:
            payments.append({**dict(row), "paid_at": moment.isoformat()})
    return sorted(payments, key=lambda payment: payment["paid_at"], reverse=True)
