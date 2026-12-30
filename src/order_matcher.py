"""
Choosing the purchase order for an invoice, and noticing a bill that was uploaded before.

There is one matching function, choose_order(). It only chooses. Whether the
invoice may be paid is decided by the engine, in src/decide_payment.py.
"""

import logging
import math
import sqlite3
from datetime import date
from decimal import Decimal
from typing import Any, Dict, List, Optional, Set

from src.db import get_connection
from src.decide_payment import check_order_match, read_settings

logger = logging.getLogger(__name__)


def closed_order_ids(conn: sqlite3.Connection, except_invoice_id: Optional[int] = None) -> Set[str]:
    """
    The orders that an accepted invoice has already billed.
    
    An invoice is accepted when it was Autopaid or the owner approved it. Both are
    saved as 'autopaid'. This is worked out from the invoices each time, so there
    is no second record that could disagree with them.
    """
    rows = conn.execute("""
        SELECT DISTINCT matched_order_id
        FROM invoices
        WHERE decision = 'autopaid' AND matched_order_id IS NOT NULL AND invoice_id IS NOT ?
    """, (except_invoice_id,)).fetchall()
    return {row[0] for row in rows}


def _days_apart(first: Any, second: Any) -> float:
    """Days between two dates, or infinity if one of them is missing or unreadable."""
    try:
        return abs((date.fromisoformat(str(first)) - date.fromisoformat(str(second))).days)
    except ValueError:
        return math.inf


def choose_order(supplier_id: str, amount: Optional[float], invoice_date: Optional[str]) -> Optional[Dict]:
    """
    Choose the purchase order that belongs to an invoice.
    
    Only the supplier's own orders are considered. The first of these that exists wins:
    1. an open order that fits the amount
    2. a closed order that fits (the bill is then held as already_billed)
    3. the closest open order (the bill is then held as amount_mismatch)
    
    Within each group: the closest total, then the nearest date, then the lower
    order number. Whether an order fits is asked from the engine's own PAY-003
    check, so there is one tolerance rule in the project.
    
    Returns:
        The order, with "fits" and "already_billed" added, or None
    """
    if not supplier_id or amount is None or not math.isfinite(amount):
        return None
    
    conn = get_connection()
    try:
        rows = conn.execute("SELECT * FROM orders WHERE supplier_id = ?", (supplier_id,)).fetchall()
        shop = conn.execute("SELECT * FROM shop LIMIT 1").fetchone()
        closed = closed_order_ids(conn)
    finally:
        conn.close()
    
    settings = read_settings(dict(shop) if shop else {})
    invoice = {"supplier_id": supplier_id, "amount": amount}
    
    orders: List[Dict] = [dict(row) for row in rows if row["total"] is not None]
    for order in orders:
        order["fits"] = check_order_match(invoice, order, settings)["passed"]
        order["already_billed"] = order["order_id"] in closed
    
    # Decimal compares exactly what is written, to the paisa.
    orders.sort(key=lambda order: (
        abs(Decimal(str(amount)) - Decimal(str(order["total"]))),
        _days_apart(order["order_date"], invoice_date),
        len(order["order_id"]), order["order_id"],  # PO-999 comes before PO-1000
    ))
    
    groups = [
        [o for o in orders if o["fits"] and not o["already_billed"]],
        [o for o in orders if o["fits"]],
        [o for o in orders if not o["already_billed"]],
    ]
    chosen = next((group[0] for group in groups if group), None)
    logger.info("Order for supplier %s: %s", supplier_id, chosen["order_id"] if chosen else "none")
    return chosen


# A record with no number, no date or no amount could not be read properly. It does
# not count as an earlier bill, so that a clearer copy can be uploaded. If it was
# accepted all the same, it does count.
_COUNTS_AS_EARLIER = """
    (decision = 'autopaid'
     OR (COALESCE(invoice_no, '') <> '' AND COALESCE(invoice_date, '') <> '' AND amount IS NOT NULL))
"""


def check_duplicate_invoice(supplier_id: str, invoice_no: str, amount: float, invoice_date: str) -> Optional[Dict]:
    """
    Check if an invoice with similar details already exists.
    A record that could not be read properly does not count, unless it was accepted.
    
    Args:
        supplier_id: Supplier ID
        invoice_no: Invoice number
        amount: Invoice amount
        invoice_date: Invoice date
    
    Returns:
        Existing invoice dict if duplicate found, None otherwise
    """
    conn = get_connection()
    cursor = conn.cursor()
    
    try:
        # Check for exact invoice number match from same supplier
        cursor.execute("""
            SELECT invoice_id, invoice_no, supplier_name, amount, invoice_date, uploaded_at, decision
            FROM invoices
            WHERE supplier_id = ? AND invoice_no = ?
            AND """ + _COUNTS_AS_EARLIER, (supplier_id, invoice_no))
        
        exact_match = cursor.fetchone()
        if exact_match:
            logger.warning(f"Duplicate invoice detected: {invoice_no} from {supplier_id}")
            return dict(exact_match)
        
        # Check for similar amount and date (within 1 day) from same supplier
        cursor.execute("""
            SELECT invoice_id, invoice_no, supplier_name, amount, invoice_date, uploaded_at, decision
            FROM invoices
            WHERE supplier_id = ? 
            AND ABS(amount - ?) < 1.0
            AND ABS(JULIANDAY(invoice_date) - JULIANDAY(?)) <= 1
            AND """ + _COUNTS_AS_EARLIER, (supplier_id, amount, invoice_date))
        
        similar_match = cursor.fetchone()
        if similar_match:
            logger.warning(f"Similar invoice detected for {supplier_id}: amount={amount}, date={invoice_date}")
            return dict(similar_match)
        
        return None
    
    finally:
        conn.close()
