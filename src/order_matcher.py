"""
Order matching module for invoices.
Matches uploaded invoices against existing purchase orders.
"""

import logging
from typing import List, Dict, Optional
from datetime import datetime, timedelta
from difflib import SequenceMatcher

from src.db import get_connection

logger = logging.getLogger(__name__)


def calculate_string_similarity(str1: str, str2: str) -> float:
    """
    Calculate similarity between two strings (0.0 to 1.0).
    Uses SequenceMatcher for fuzzy matching.
    """
    if not str1 or not str2:
        return 0.0
    
    # Normalize strings: lowercase, strip whitespace
    s1 = str1.lower().strip()
    s2 = str2.lower().strip()
    
    return SequenceMatcher(None, s1, s2).ratio()


def calculate_amount_similarity(invoice_amount: float, order_total: float, tolerance: float = 0.05) -> float:
    """
    Calculate how close invoice amount matches order total.
    
    Args:
        invoice_amount: Amount from invoice
        order_total: Total from order
        tolerance: Acceptable percentage difference (default 5%)
    
    Returns:
        Similarity score (0.0 to 1.0)
    """
    if invoice_amount <= 0 or order_total <= 0:
        return 0.0
    
    # Calculate percentage difference
    diff = abs(invoice_amount - order_total) / max(invoice_amount, order_total)
    
    if diff <= tolerance:
        # Perfect match or within tolerance
        return 1.0 - (diff / tolerance) * 0.3  # Score 0.7 to 1.0
    else:
        # Outside tolerance - penalize more
        return max(0.0, 0.7 - (diff - tolerance) * 2)


def calculate_date_similarity(invoice_date: str, order_date: str, due_date: str) -> float:
    """
    Check if invoice date falls within reasonable range of order dates.
    
    Args:
        invoice_date: Invoice date (YYYY-MM-DD)
        order_date: Order date (YYYY-MM-DD)
        due_date: Due date (YYYY-MM-DD)
    
    Returns:
        Similarity score (0.0 to 1.0)
    """
    try:
        inv_dt = datetime.fromisoformat(invoice_date)
        ord_dt = datetime.fromisoformat(order_date)
        due_dt = datetime.fromisoformat(due_date)
        
        # Invoice should ideally be between order date and due date
        # Allow some flexibility (7 days before order, 30 days after due)
        
        earliest = ord_dt - timedelta(days=7)
        latest = due_dt + timedelta(days=30)
        
        if earliest <= inv_dt <= latest:
            # Within acceptable range
            # Score higher if closer to due date
            if ord_dt <= inv_dt <= due_dt:
                return 1.0  # Perfect - within order and due date
            elif inv_dt < ord_dt:
                # Before order date but within 7 days
                days_diff = (ord_dt - inv_dt).days
                return max(0.7, 1.0 - (days_diff / 7) * 0.3)
            else:
                # After due date but within 30 days
                days_diff = (inv_dt - due_dt).days
                return max(0.5, 0.9 - (days_diff / 30) * 0.4)
        else:
            # Outside acceptable range
            return 0.0
    
    except (ValueError, TypeError) as e:
        logger.warning(f"Date parsing error: {e}")
        return 0.0


def find_matching_orders(
    supplier_name: str,
    invoice_amount: float,
    invoice_date: str,
    invoice_account: Optional[str] = None,
    invoice_ifsc: Optional[str] = None,
    invoice_upi: Optional[str] = None,
    item_description: Optional[str] = None,
    supplier_id: Optional[str] = None,
    threshold: float = 0.6,
    strict_mode: bool = True
) -> List[Dict]:
    """
    Find purchase orders that match the invoice details.
    
    Args:
        supplier_name: Supplier name from invoice
        invoice_amount: Total amount from invoice
        invoice_date: Invoice date (YYYY-MM-DD)
        invoice_account: Account number from invoice (optional)
        invoice_ifsc: IFSC code from invoice (optional)
        invoice_upi: UPI ID from invoice (optional)
        item_description: Item description from invoice (optional)
        supplier_id: Pre-matched supplier ID (optional, for more accurate matching)
        threshold: Minimum similarity score (0.0 to 1.0)
        strict_mode: If True, also validate bank details match (default: True)
    
    Returns:
        List of matching orders with similarity scores, sorted by score descending
        [
            {
                "order_id": str,
                "supplier_id": str,
                "supplier_name": str,
                "item": str,
                "qty": int,
                "unit_price": float,
                "total": float,
                "order_date": str,
                "due_date": str,
                "similarity": float,
                "bank_match": bool,
                "similarity_breakdown": {
                    "supplier": float,
                    "amount": float,
                    "date": float,
                    "item": float (if item_description provided),
                    "bank": float (if strict_mode)
                }
            },
            ...
        ]
    """
    logger.info(f"Matching order for supplier: {supplier_name}, amount: {invoice_amount}, date: {invoice_date}, strict_mode: {strict_mode}")
    
    conn = get_connection()
    cursor = conn.cursor()
    
    try:
        # Fetch all orders (can optimize later with date filters)
        query = """
            SELECT o.order_id, o.supplier_id, s.name as supplier_name, 
                   o.item, o.qty, o.unit_price, o.total, o.order_date, o.due_date,
                   s.account_no, s.ifsc, s.upi_id
            FROM orders o
            JOIN suppliers s ON o.supplier_id = s.supplier_id
        """
        
        # If supplier_id is provided, filter by it
        if supplier_id:
            query += " WHERE o.supplier_id = ?"
            cursor.execute(query, (supplier_id,))
        else:
            cursor.execute(query)
        
        rows = cursor.fetchall()
        
        if not rows:
            logger.info("No orders found in database")
            return []
        
        matches = []
        
        for row in rows:
            order = dict(row)
            
            # Calculate similarity scores for each dimension
            supplier_sim = calculate_string_similarity(supplier_name, order["supplier_name"])
            amount_sim = calculate_amount_similarity(invoice_amount, float(order["total"]))
            date_sim = calculate_date_similarity(invoice_date, order["order_date"], order["due_date"])
            
            # Calculate item similarity if item description provided
            item_sim = 0.0
            if item_description and order["item"]:
                item_sim = calculate_string_similarity(item_description, order["item"])
            
            # Calculate bank details match if strict mode
            bank_match = True
            bank_sim = 1.0
            
            if strict_mode and (invoice_account or invoice_ifsc or invoice_upi):
                from src.bank_validator import normalize_account, normalize_ifsc, normalize_upi
                
                # Check account match
                account_match = True
                if invoice_account and order["account_no"]:
                    inv_acc = normalize_account(invoice_account)
                    ord_acc = normalize_account(order["account_no"])
                    account_match = (inv_acc == ord_acc)
                
                # Check IFSC match
                ifsc_match = True
                if invoice_ifsc and order["ifsc"]:
                    inv_ifsc = normalize_ifsc(invoice_ifsc)
                    ord_ifsc = normalize_ifsc(order["ifsc"])
                    ifsc_match = (inv_ifsc == ord_ifsc)
                
                # Check UPI match (optional)
                upi_match = True
                if invoice_upi and order["upi_id"]:
                    inv_upi = normalize_upi(invoice_upi)
                    ord_upi = normalize_upi(order["upi_id"])
                    upi_match = (inv_upi == ord_upi)
                
                # Bank must match account AND IFSC (UPI is optional)
                bank_match = account_match and ifsc_match
                
                # Calculate bank similarity score
                matches_count = sum([account_match, ifsc_match, upi_match])
                total_checks = 3 if invoice_upi and order["upi_id"] else 2
                bank_sim = matches_count / total_checks if total_checks > 0 else 1.0
                
                # In strict mode, skip if bank doesn't match
                if not bank_match:
                    logger.debug(f"Order {order['order_id']} skipped - bank details don't match (account={account_match}, ifsc={ifsc_match})")
                    continue
            
            # Calculate weighted overall similarity
            # Weights: supplier (0.25), amount (0.35), date (0.15), bank (0.20), item (0.05)
            if strict_mode:
                if item_description:
                    overall_sim = (
                        supplier_sim * 0.25 +
                        amount_sim * 0.35 +
                        date_sim * 0.15 +
                        bank_sim * 0.20 +
                        item_sim * 0.05
                    )
                else:
                    # Without item, redistribute weight
                    overall_sim = (
                        supplier_sim * 0.25 +
                        amount_sim * 0.40 +
                        date_sim * 0.15 +
                        bank_sim * 0.20
                    )
            else:
                # Non-strict mode (original logic)
                if item_description:
                    overall_sim = (
                        supplier_sim * 0.3 +
                        amount_sim * 0.4 +
                        date_sim * 0.2 +
                        item_sim * 0.1
                    )
                else:
                    overall_sim = (
                        supplier_sim * 0.35 +
                        amount_sim * 0.45 +
                        date_sim * 0.20
                    )
            
            # Only include if above threshold
            if overall_sim >= threshold:
                match_data = {
                    "order_id": order["order_id"],
                    "supplier_id": order["supplier_id"],
                    "supplier_name": order["supplier_name"],
                    "item": order["item"],
                    "qty": order["qty"],
                    "unit_price": float(order["unit_price"]),
                    "total": float(order["total"]),
                    "order_date": order["order_date"],
                    "due_date": order["due_date"],
                    "similarity": round(overall_sim, 3),
                    "bank_match": bank_match,
                    "similarity_breakdown": {
                        "supplier": round(supplier_sim, 3),
                        "amount": round(amount_sim, 3),
                        "date": round(date_sim, 3),
                        "item": round(item_sim, 3) if item_description else None,
                        "bank": round(bank_sim, 3) if strict_mode else None
                    }
                }
                matches.append(match_data)
        
        # Sort by similarity (highest first)
        matches.sort(key=lambda x: x["similarity"], reverse=True)
        
        logger.info(f"Found {len(matches)} matching orders (threshold: {threshold}, strict_mode: {strict_mode})")
        
        return matches
    
    finally:
        conn.close()


def get_order_by_id(order_id: str) -> Optional[Dict]:
    """
    Get order details by order ID.
    
    Args:
        order_id: Order ID
    
    Returns:
        Order dict or None if not found
    """
    conn = get_connection()
    cursor = conn.cursor()
    
    try:
        cursor.execute("""
            SELECT o.order_id, o.supplier_id, s.name as supplier_name,
                   o.item, o.qty, o.unit_price, o.total, o.order_date, o.due_date
            FROM orders o
            JOIN suppliers s ON o.supplier_id = s.supplier_id
            WHERE o.order_id = ?
        """, (order_id,))
        
        row = cursor.fetchone()
        
        if row:
            return dict(row)
        return None
    
    finally:
        conn.close()


def link_invoice_to_order(invoice_id: int, order_id: str) -> bool:
    """
    Link an invoice to a purchase order.
    Updates the invoice record with the matched order_id.
    
    Args:
        invoice_id: Invoice ID
        order_id: Order ID to link
    
    Returns:
        True if successful, False otherwise
    """
    conn = get_connection()
    cursor = conn.cursor()
    
    try:
        # Verify order exists
        order = get_order_by_id(order_id)
        if not order:
            logger.error(f"Order {order_id} not found")
            return False
        
        # Update invoice with order link
        cursor.execute("""
            UPDATE invoices
            SET matched_order_id = ?,
                updated_at = ?
            WHERE invoice_id = ?
        """, (order_id, datetime.utcnow().isoformat(), invoice_id))
        
        conn.commit()
        
        logger.info(f"Linked invoice {invoice_id} to order {order_id}")
        return True
    
    except Exception as e:
        logger.error(f"Failed to link invoice to order: {e}")
        conn.rollback()
        return False
    
    finally:
        conn.close()


def check_duplicate_invoice(supplier_id: str, invoice_no: str, amount: float, invoice_date: str) -> Optional[Dict]:
    """
    Check if an invoice with similar details already exists.
    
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
        """, (supplier_id, invoice_no))
        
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
        """, (supplier_id, amount, invoice_date))
        
        similar_match = cursor.fetchone()
        if similar_match:
            logger.warning(f"Similar invoice detected for {supplier_id}: amount={amount}, date={invoice_date}")
            return dict(similar_match)
        
        return None
    
    finally:
        conn.close()
