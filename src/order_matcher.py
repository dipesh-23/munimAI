"""
Choosing the purchase order for an invoice, and collecting the earlier bills to compare it with.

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


def closed_order_ids(conn: sqlite3.Connection, except_invoice_id: Optional[int] = None,
                     supplier_id: Optional[str] = None, order_id: Optional[str] = None) -> Set[str]:
    """
    The orders that an accepted invoice has already billed.
    
    An invoice is accepted when it was Autopaid or the owner approved it. Both are
    saved as 'autopaid'. This is worked out from the invoices each time, so there
    is no second record that could disagree with them.
    
    With a supplier_id or an order_id, only that supplier's orders or that one order are
    looked at. That is faster, and the result for these orders is the same.
    """
    rows = conn.execute("""
        SELECT DISTINCT matched_order_id
        FROM invoices
        WHERE decision = 'autopaid' AND matched_order_id IS NOT NULL AND invoice_id IS NOT ?
          AND (? IS NULL OR matched_order_id IN (SELECT order_id FROM orders WHERE supplier_id = ?))
          AND (? IS NULL OR matched_order_id = ?)
    """, (except_invoice_id, supplier_id, supplier_id, order_id, order_id)).fetchall()
    return {row[0] for row in rows}


def _days_apart(first: Any, second: Any) -> float:
    """Days between two dates, or infinity if one of them is missing or unreadable."""
    try:
        return abs((date.fromisoformat(str(first)) - date.fromisoformat(str(second))).days)
    except ValueError:
        return math.inf


def choose_order(
    supplier_id: str,
    amount: Optional[float],
    invoice_date: Optional[str],
    conn: Optional[sqlite3.Connection] = None,
) -> Optional[Dict]:
    """
    Choose the purchase order that belongs to an invoice.
    
    Only the supplier's own orders are considered. The first of these that exists wins:
    1. an open order that fits the amount
    2. a closed order that fits (the bill is then held as already_billed)
    3. the closest open order (the bill is then held as amount_mismatch)
    
    Within each group: the closest total, then the nearest date, then the lower
    order number. Whether an order fits is asked from the engine's own PAY-003
    check, so there is one tolerance rule in the project.
    
    conn is the caller's connection, when the choice is part of a locked step.
    
    Returns:
        The order, with "fits" and "already_billed" added, or None
    """
    if not supplier_id or amount is None or not math.isfinite(amount):
        return None
    
    own_conn = get_connection() if conn is None else None
    conn = conn or own_conn
    try:
        rows = conn.execute("SELECT * FROM orders WHERE supplier_id = ?", (supplier_id,)).fetchall()
        shop = conn.execute("SELECT * FROM shop LIMIT 1").fetchone()
        closed = closed_order_ids(conn, supplier_id=supplier_id)
    finally:
        if own_conn:
            own_conn.close()
    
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


def earlier_bills(conn: sqlite3.Connection, except_invoice_id: Optional[int] = None,
                  supplier_id: Optional[str] = None) -> List[Dict]:
    """
    The bills on file that a new bill must be compared with, the oldest first.
    
    Each has a status: "accepted", "waiting" or "rejected". A record with no number,
    no date or no amount could not be read properly. It counts only if it was
    accepted all the same, so that a clearer copy of it can be uploaded.
    
    With a supplier_id, only the bills of this supplier are read, and those whose supplier
    is unknown: they are compared by name. A bill of another known supplier never counts.
    """
    rows = conn.execute("""
        SELECT invoice_id, supplier_id, supplier_name, invoice_no, invoice_date, amount, decision
        FROM invoices
        WHERE invoice_id IS NOT ?
          AND (decision = 'autopaid'
               OR (decision IN ('waiting_for_review', 'flagged', 'rejected')
                   AND COALESCE(invoice_no, '') <> '' AND COALESCE(invoice_date, '') <> '' AND amount IS NOT NULL))
          AND (? IS NULL OR supplier_id = ? OR COALESCE(supplier_id, '') = '')
        ORDER BY invoice_id
    """, (except_invoice_id, supplier_id or None, supplier_id)).fetchall()
    status = {"autopaid": "accepted", "rejected": "rejected"}
    return [{**dict(row), "status": status.get(row["decision"], "waiting")} for row in rows]
