"""
Invoice list and filtering functions for dashboard.
"""

import logging
from typing import List, Dict, Optional
from src.db import get_connection

logger = logging.getLogger(__name__)


def get_all_invoices(limit: int = 100) -> List[Dict]:
    """
    Get all invoices ordered by upload date (newest first).
    
    Args:
        limit: Maximum number of invoices to return
    
    Returns:
        List of invoice dicts
    """
    conn = get_connection()
    cursor = conn.cursor()
    
    try:
        cursor.execute("""
            SELECT 
                invoice_id,
                file_name,
                uploaded_at,
                supplier_id,
                supplier_name,
                invoice_no,
                invoice_date,
                amount,
                owner_confirmed,
                confirmed_at,
                decision,
                decided_by,
                reason,
                payment_status,
                paid_at
            FROM invoices
            ORDER BY uploaded_at DESC
            LIMIT ?
        """, (limit,))
        
        return [dict(row) for row in cursor.fetchall()]
    
    finally:
        conn.close()


def get_pending_invoices() -> List[Dict]:
    """
    Get invoices awaiting owner confirmation.
    
    Returns:
        List of unconfirmed invoice dicts
    """
    conn = get_connection()
    cursor = conn.cursor()
    
    try:
        cursor.execute("""
            SELECT 
                invoice_id,
                file_name,
                uploaded_at,
                supplier_name,
                invoice_no,
                invoice_date,
                amount
            FROM invoices
            WHERE owner_confirmed = 0
            ORDER BY uploaded_at DESC
        """)
        
        return [dict(row) for row in cursor.fetchall()]
    
    finally:
        conn.close()


def get_held_invoices_from_upload() -> List[Dict]:
    """
    Get invoices that are waiting for review (require manager approval).
    
    Returns:
        List of waiting_for_review invoice dicts
    """
    conn = get_connection()
    cursor = conn.cursor()
    
    try:
        cursor.execute("""
            SELECT 
                invoice_id,
                supplier_name,
                invoice_no,
                invoice_date,
                amount,
                decision,
                decided_by,
                reason,
                decided_at
            FROM invoices
            WHERE decision = 'waiting_for_review' AND owner_decision IS NULL
            ORDER BY decided_at DESC
        """)
        
        return [dict(row) for row in cursor.fetchall()]
    
    finally:
        conn.close()


def get_paid_invoices() -> List[Dict]:
    """
    Get invoices that have been autopaid or matched with orders.
    
    Returns:
        List of paid/done invoice dicts
    """
    conn = get_connection()
    cursor = conn.cursor()
    
    try:
        cursor.execute("""
            SELECT 
                invoice_id,
                supplier_name,
                invoice_no,
                invoice_date,
                amount,
                decision,
                matched_order_id,
                payment_status,
                paid_at,
                transaction_id,
                decided_at
            FROM invoices
            WHERE decision = 'autopaid' OR payment_status = 'completed'
            ORDER BY COALESCE(paid_at, decided_at) DESC
        """)
        
        return [dict(row) for row in cursor.fetchall()]
    
    finally:
        conn.close()


def get_blocked_invoices_from_upload() -> List[Dict]:
    """
    Get invoices that were blocked.
    
    Returns:
        List of blocked invoice dicts
    """
    conn = get_connection()
    cursor = conn.cursor()
    
    try:
        cursor.execute("""
            SELECT 
                invoice_id,
                supplier_name,
                invoice_no,
                invoice_date,
                amount,
                decision,
                decided_by,
                reason,
                decided_at
            FROM invoices
            WHERE decision = 'blocked'
            ORDER BY decided_at DESC
        """)
        
        return [dict(row) for row in cursor.fetchall()]
    
    finally:
        conn.close()


def get_flagged_invoices() -> List[Dict]:
    """
    Get invoices that were flagged (bank detail mismatches, etc.).
    
    Returns:
        List of flagged invoice dicts
    """
    conn = get_connection()
    cursor = conn.cursor()
    
    try:
        cursor.execute("""
            SELECT 
                invoice_id,
                supplier_name,
                invoice_no,
                invoice_date,
                amount,
                decision,
                decided_by,
                reason,
                decided_at
            FROM invoices
            WHERE decision = 'flagged'
            ORDER BY decided_at DESC
        """)
        
        return [dict(row) for row in cursor.fetchall()]
    
    finally:
        conn.close()


def get_invoice_stats() -> Dict:
    """
    Get invoice statistics for dashboard.
    
    Returns:
        {
            "total": int,
            "pending_confirmation": int,
            "confirmed": int,
            "paid": int,
            "held": int,
            "blocked": int,
            "total_amount": float,
            "paid_amount": float
        }
    """
    conn = get_connection()
    cursor = conn.cursor()
    
    try:
        # Total invoices
        cursor.execute("SELECT COUNT(*) FROM invoices")
        total = cursor.fetchone()[0]
        
        # Pending confirmation
        cursor.execute("SELECT COUNT(*) FROM invoices WHERE owner_confirmed = 0")
        pending = cursor.fetchone()[0]
        
        # Confirmed
        cursor.execute("SELECT COUNT(*) FROM invoices WHERE owner_confirmed = 1")
        confirmed = cursor.fetchone()[0]
        
        # Paid
        cursor.execute("SELECT COUNT(*), COALESCE(SUM(amount), 0) FROM invoices WHERE decision = 'autopaid' OR payment_status = 'completed'")
        row = cursor.fetchone()
        paid_count = row[0]
        paid_amount = row[1]
        
        # Held
        cursor.execute("SELECT COUNT(*) FROM invoices WHERE decision = 'waiting_for_review'")
        held = cursor.fetchone()[0]
        
        # Blocked
        cursor.execute("SELECT COUNT(*) FROM invoices WHERE decision = 'blocked'")
        blocked = cursor.fetchone()[0]
        
        # Flagged
        cursor.execute("SELECT COUNT(*) FROM invoices WHERE decision = 'flagged'")
        flagged = cursor.fetchone()[0]
        
        # Total amount
        cursor.execute("SELECT COALESCE(SUM(amount), 0) FROM invoices WHERE owner_confirmed = 1")
        total_amount = cursor.fetchone()[0]
        
        return {
            "total": total,
            "pending_confirmation": pending,
            "confirmed": confirmed,
            "paid": paid_count,
            "held": held,
            "blocked": blocked,
            "flagged": flagged,
            "total_amount": total_amount,
            "paid_amount": paid_amount
        }
    
    finally:
        conn.close()
