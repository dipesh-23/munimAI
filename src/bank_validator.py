"""
Bank details validation module.
Validates invoice bank details against registered supplier details.
"""

import logging
from typing import Dict, List, Optional, Tuple

from src.db import get_connection

logger = logging.getLogger(__name__)


def normalize_account(account: str) -> str:
    """
    Normalize account number by removing spaces, hyphens, etc.
    """
    if not account:
        return ""
    return account.replace(" ", "").replace("-", "").replace("_", "").strip().upper()


def normalize_ifsc(ifsc: str) -> str:
    """
    Normalize IFSC code (uppercase, no spaces).
    """
    if not ifsc:
        return ""
    return ifsc.replace(" ", "").strip().upper()


def normalize_upi(upi: str) -> str:
    """
    Normalize UPI ID (lowercase, no spaces).
    """
    if not upi:
        return ""
    return upi.replace(" ", "").strip().lower()


def get_supplier_bank_details(supplier_id: str) -> Optional[Dict]:
    """
    Get supplier's registered bank details.
    
    Args:
        supplier_id: Supplier ID
    
    Returns:
        Dict with account_no, ifsc, upi_id or None if not found
    """
    conn = get_connection()
    cursor = conn.cursor()
    
    try:
        cursor.execute("""
            SELECT account_no, ifsc, upi_id
            FROM suppliers
            WHERE supplier_id = ?
        """, (supplier_id,))
        
        row = cursor.fetchone()
        
        if row:
            return {
                "account_no": row["account_no"],
                "ifsc": row["ifsc"],
                "upi_id": row["upi_id"]
            }
        
        return None
    
    finally:
        conn.close()
