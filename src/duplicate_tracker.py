"""Duplicate invoice detection and tracking."""

from datetime import datetime
from typing import Optional, Dict, Any
from zoneinfo import ZoneInfo


def log_duplicate_detection(
    duplicate_invoice_id: int,
    duplicate_invoice_no: str,
    original_invoice_id: Optional[int],
    original_invoice_no: Optional[str],
    supplier_id: str,
    supplier_name: Optional[str],
    amount: float,
    match_reason: str
) -> None:
    """
    Log a duplicate detection to the database.
    
    Args:
        duplicate_invoice_id: ID of the duplicate invoice being blocked
        duplicate_invoice_no: Invoice number of the duplicate
        original_invoice_id: ID of the original invoice (if from invoices table)
        original_invoice_no: Invoice number of the original
        supplier_id: Supplier ID
        supplier_name: Supplier name
        amount: Invoice amount
        match_reason: Why it was detected as duplicate (e.g., "Same invoice number: INV-001")
    """
    from src.db import get_connection
    
    conn = get_connection()
    cursor = conn.cursor()
    
    detected_at = datetime.now(ZoneInfo("Asia/Kolkata")).isoformat()
    
    cursor.execute("""
        INSERT INTO duplicate_detections (
            detected_at,
            duplicate_invoice_id,
            duplicate_invoice_no,
            original_invoice_id,
            original_invoice_no,
            supplier_id,
            supplier_name,
            amount,
            match_reason
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
    """, (
        detected_at,
        duplicate_invoice_id,
        duplicate_invoice_no,
        original_invoice_id,
        original_invoice_no,
        supplier_id,
        supplier_name,
        amount,
        match_reason
    ))
    
    conn.commit()
    conn.close()


def get_duplicate_count() -> int:
    """
    Get the total number of duplicate invoices detected.
    
    Returns:
        Total count of duplicate detections
    """
    from src.db import get_connection
    
    conn = get_connection()
    cursor = conn.cursor()
    
    cursor.execute("SELECT COUNT(*) as count FROM duplicate_detections")
    result = cursor.fetchone()
    count = result[0] if result else 0
    
    conn.close()
    return count


def get_recent_duplicates(limit: int = 10) -> list[Dict[str, Any]]:
    """
    Get recent duplicate detections.
    
    Args:
        limit: Maximum number of records to return
    
    Returns:
        List of duplicate detection records
    """
    from src.db import get_connection
    
    conn = get_connection()
    cursor = conn.cursor()
    
    cursor.execute("""
        SELECT 
            id,
            detected_at,
            duplicate_invoice_no,
            original_invoice_no,
            supplier_name,
            amount,
            match_reason
        FROM duplicate_detections
        ORDER BY detected_at DESC
        LIMIT ?
    """, (limit,))
    
    rows = cursor.fetchall()
    conn.close()
    
    return [dict(row) for row in rows]


def get_duplicate_stats() -> Dict[str, Any]:
    """
    Get statistics about duplicate detections.
    
    Returns:
        Dictionary with duplicate statistics:
        - total_count: Total duplicates detected
        - total_amount_blocked: Total amount blocked from duplicates
        - today_count: Duplicates detected today
        - this_week_count: Duplicates detected this week
    """
    from src.db import get_connection
    from datetime import datetime, timedelta
    from zoneinfo import ZoneInfo
    
    conn = get_connection()
    cursor = conn.cursor()
    
    # Total count and amount
    cursor.execute("""
        SELECT 
            COUNT(*) as total_count,
            COALESCE(SUM(amount), 0) as total_amount
        FROM duplicate_detections
    """)
    result = cursor.fetchone()
    total_count = result[0] if result else 0
    total_amount = result[1] if result else 0
    
    # Today's count
    ist = ZoneInfo("Asia/Kolkata")
    today = datetime.now(ist).replace(hour=0, minute=0, second=0, microsecond=0)
    today_str = today.isoformat()
    
    cursor.execute("""
        SELECT COUNT(*) as today_count
        FROM duplicate_detections
        WHERE detected_at >= ?
    """, (today_str,))
    result = cursor.fetchone()
    today_count = result[0] if result else 0
    
    # This week's count (Monday to now)
    days_since_monday = today.weekday()
    week_start = today - timedelta(days=days_since_monday)
    week_start_str = week_start.isoformat()
    
    cursor.execute("""
        SELECT COUNT(*) as week_count
        FROM duplicate_detections
        WHERE detected_at >= ?
    """, (week_start_str,))
    result = cursor.fetchone()
    week_count = result[0] if result else 0
    
    conn.close()
    
    return {
        "total_count": total_count,
        "total_amount_blocked": total_amount,
        "today_count": today_count,
        "this_week_count": week_count
    }
