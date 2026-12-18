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


def validate_bank_details(
    invoice_account: Optional[str],
    invoice_ifsc: Optional[str],
    invoice_upi: Optional[str],
    supplier_id: str
) -> Dict:
    """
    Validate invoice bank details against supplier's registered details.
    
    Args:
        invoice_account: Account number from invoice
        invoice_ifsc: IFSC code from invoice
        invoice_upi: UPI ID from invoice
        supplier_id: Supplier ID to validate against
    
    Returns:
        {
            "valid": bool,
            "flags": list of flag messages,
            "mismatches": {
                "account": bool,
                "ifsc": bool,
                "upi": bool
            },
            "severity": "none" | "warning" | "critical"
        }
    """
    result = {
        "valid": True,
        "flags": [],
        "mismatches": {
            "account": False,
            "ifsc": False,
            "upi": False
        },
        "severity": "none"
    }
    
    # Get supplier's registered details
    conn = get_connection()
    cursor = conn.cursor()
    
    try:
        cursor.execute("""
            SELECT account_no, ifsc, upi_id
            FROM suppliers
            WHERE supplier_id = ?
        """, (supplier_id,))
        
        row = cursor.fetchone()
        
        if not row:
            result["valid"] = False
            result["flags"].append("Supplier not found in system")
            result["severity"] = "critical"
            return result
        
        supplier_account = row["account_no"]
        supplier_ifsc = row["ifsc"]
        supplier_upi = row["upi_id"]
        
        # Check if invoice has any bank details
        has_invoice_details = bool(invoice_account or invoice_ifsc or invoice_upi)
        
        if not has_invoice_details:
            result["flags"].append("No bank details found in invoice")
            result["severity"] = "warning"
            return result
        
        # Normalize all values
        inv_acc_norm = normalize_account(invoice_account or "")
        sup_acc_norm = normalize_account(supplier_account or "")
        
        inv_ifsc_norm = normalize_ifsc(invoice_ifsc or "")
        sup_ifsc_norm = normalize_ifsc(supplier_ifsc or "")
        
        inv_upi_norm = normalize_upi(invoice_upi or "")
        sup_upi_norm = normalize_upi(supplier_upi or "")
        
        # Validate account number
        if inv_acc_norm and sup_acc_norm:
            if inv_acc_norm != sup_acc_norm:
                result["valid"] = False
                result["mismatches"]["account"] = True
                result["flags"].append(
                    f"Account number mismatch: Invoice has {invoice_account}, "
                    f"but supplier's registered account is {supplier_account}"
                )
                result["severity"] = "critical"
        
        # Validate IFSC
        if inv_ifsc_norm and sup_ifsc_norm:
            if inv_ifsc_norm != sup_ifsc_norm:
                result["valid"] = False
                result["mismatches"]["ifsc"] = True
                result["flags"].append(
                    f"IFSC code mismatch: Invoice has {invoice_ifsc}, "
                    f"but supplier's registered IFSC is {supplier_ifsc}"
                )
                result["severity"] = "critical"
        
        # Validate UPI (if both present)
        if inv_upi_norm and sup_upi_norm:
            if inv_upi_norm != sup_upi_norm:
                result["valid"] = False
                result["mismatches"]["upi"] = True
                result["flags"].append(
                    f"UPI ID mismatch: Invoice has {invoice_upi}, "
                    f"but supplier's registered UPI is {supplier_upi}"
                )
                # UPI mismatch is warning, not critical (can still use account)
                if result["severity"] == "none":
                    result["severity"] = "warning"
        
        # If account matches but IFSC doesn't (or vice versa)
        if (inv_acc_norm and sup_acc_norm and inv_acc_norm == sup_acc_norm and
            inv_ifsc_norm and sup_ifsc_norm and inv_ifsc_norm != sup_ifsc_norm):
            result["flags"].append("Account number matches but IFSC differs - verify bank branch")
        
        return result
    
    finally:
        conn.close()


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


def flag_invoice_mismatch(invoice_id: int, flags: List[str], severity: str) -> bool:
    """
    Flag an invoice with bank detail mismatches.
    
    Args:
        invoice_id: Invoice ID
        flags: List of flag messages
        severity: "warning" or "critical"
    
    Returns:
        True if successful
    """
    conn = get_connection()
    cursor = conn.cursor()
    
    try:
        # Store flags as JSON string
        import json
        flags_json = json.dumps(flags)
        
        cursor.execute("""
            UPDATE invoices
            SET decision = ?,
                decided_by = 'bank_validator',
                reason = ?,
                decided_at = datetime('now')
            WHERE invoice_id = ?
        """, ("flagged", flags_json, invoice_id))
        
        conn.commit()
        
        logger.info(f"Flagged invoice {invoice_id} with severity {severity}")
        return True
    
    except Exception as e:
        logger.error(f"Failed to flag invoice: {e}")
        conn.rollback()
        return False
    
    finally:
        conn.close()
