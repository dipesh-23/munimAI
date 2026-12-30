"""
Payment processor for invoices (Phase 3).
Integrates confirmed invoices with the payment decision engine.
"""

import json
import logging
from datetime import datetime
from typing import Dict, Optional
from src.db import get_connection
from src.decide_payment import decide_payment
from src.order_matcher import choose_order

logger = logging.getLogger(__name__)


def get_invoice(invoice_id: int) -> Optional[Dict]:
    """
    Get invoice details by ID.
    
    Args:
        invoice_id: Invoice ID
    
    Returns:
        Invoice dict or None if not found
    """
    conn = get_connection()
    cursor = conn.cursor()
    
    try:
        cursor.execute("""
            SELECT *
            FROM invoices
            WHERE invoice_id = ?
        """, (invoice_id,))
        
        row = cursor.fetchone()
        return dict(row) if row else None
    
    finally:
        conn.close()


def order_matches(checks: Optional[str]) -> bool:
    """
    True if the saved checks say that the order fits (PAY-003 passed).
    
    A held invoice may be saved with an order that is only the closest one, so
    having an order is not enough to call it matched.
    """
    try:
        return any(check["rule"] == "PAY-003" and check["passed"] for check in json.loads(checks))
    except (TypeError, ValueError, KeyError):
        return False


def process_confirmed_invoice(invoice_id: int) -> Dict:
    """
    Process confirmed invoice through payment decision engine.
    
    Args:
        invoice_id: Confirmed invoice ID
    
    Returns:
        {
            "success": bool,
            "decision": "autopaid" | "waiting_for_review" | "blocked",
            "decided_by": str,
            "reason": str,
            "checks": list of the seven saved checks,
            "matched_order_id": str or None,
            "approval_links": dict or None (if waiting_for_review),
            "error": str (if failed)
        }
    """
    result = {
        "success": False,
        "decision": None,
        "decided_by": None,
        "reason": None,
        "checks": [],
        "matched_order_id": None,
        "approval_links": None,
        "error": None
    }
    
    try:
        # Step 1: Get invoice details
        invoice = get_invoice(invoice_id)
        
        if not invoice:
            result["error"] = "Invoice not found"
            return result
        
        if not invoice["owner_confirmed"]:
            result["error"] = "Invoice not confirmed by owner"
            return result
        
        # Step 2: Find the supplier. An unknown supplier stays None, and the
        # engine holds the invoice (PAY-001).
        supplier = None
        if invoice.get("supplier_id"):
            conn = get_connection()
            try:
                row = conn.execute(
                    "SELECT * FROM suppliers WHERE supplier_id = ?", (invoice["supplier_id"],)
                ).fetchone()
                supplier = dict(row) if row else None
            finally:
                conn.close()
        
        # Step 3: Choose a purchase order. It may be only the closest one, or one
        # that is already billed. The engine then holds the invoice (PAY-003).
        matched_order = None
        if supplier:
            matched_order = choose_order(
                supplier_id=invoice["supplier_id"],
                amount=invoice["amount"],
                invoice_date=invoice["invoice_date"]
            )
        
        # Step 4: Get earlier payments, for the duplicate and "paid before" checks
        conn = get_connection()
        cursor = conn.cursor()
        try:
            cursor.execute("""
                SELECT *
                FROM payments
                WHERE status = 'paid'
                ORDER BY paid_at DESC
            """)
            earlier_payments = [dict(row) for row in cursor.fetchall()]
        finally:
            conn.close()
        
        # Step 5: Get week spent
        from src.dashboard import get_this_week_payments
        from zoneinfo import ZoneInfo
        
        ist = ZoneInfo("Asia/Kolkata")
        today = datetime.now(ist)
        this_week_payments = get_this_week_payments(today)
        amounts = [p["amount"] for p in this_week_payments]
        # If a paid amount is unknown, so is the total, and the engine holds the invoice.
        week_spent = None if None in amounts else sum(amounts)
        
        # Step 6: Get the limits. If the shop row is missing, the engine holds the invoice.
        conn = get_connection()
        cursor = conn.cursor()
        try:
            cursor.execute("SELECT * FROM shop LIMIT 1")
            config_row = cursor.fetchone()
            config = dict(config_row) if config_row else None
        finally:
            conn.close()
        
        # Step 7: Prepare invoice data for decision engine
        invoice_data = {
            "invoice_id": invoice["invoice_id"],
            "supplier_id": invoice.get("supplier_id"),
            "supplier_name": invoice["supplier_name"],
            "invoice_no": invoice["invoice_no"],
            "invoice_date": invoice["invoice_date"],
            "amount": invoice["amount"],
            "account_no": invoice.get("account_no"),
            "ifsc": invoice.get("ifsc"),
            "upi_id": invoice.get("upi_id"),
            "confidence": invoice.get("confidence"),
            "notes": invoice.get("notes"),
        }
        
        # Step 8: Call decision engine
        logger.info(f"Processing invoice {invoice_id} through decision engine...")
        
        decision_result = decide_payment(
            invoice=invoice_data,
            supplier=supplier,
            order=matched_order,
            earlier_payments=earlier_payments,
            week_spent=week_spent,
            config=config,
            today=today.date().isoformat()
        )
        
        # Step 9: Save decision to database
        conn = get_connection()
        cursor = conn.cursor()
        
        try:
            cursor.execute("""
                UPDATE invoices
                SET decision = ?,
                    decided_by = ?,
                    reason = ?,
                    checks = ?,
                    decided_at = ?,
                    matched_supplier_id = ?,
                    matched_order_id = ?
                WHERE invoice_id = ?
            """, (
                decision_result["decision"],
                decision_result["decided_by"],
                decision_result["reason"],
                json.dumps(decision_result["checks"], ensure_ascii=False),
                datetime.utcnow().isoformat(),
                invoice.get("supplier_id"),
                matched_order["order_id"] if matched_order else None,
                invoice_id
            ))
            
            conn.commit()
            logger.info(f"Saved decision for invoice {invoice_id}: {decision_result['decision']}")
            
        finally:
            conn.close()
        
        # Step 10: Return result
        result["success"] = True
        result["decision"] = decision_result["decision"]
        result["decided_by"] = decision_result["decided_by"]
        result["reason"] = decision_result["reason"]
        result["checks"] = decision_result["checks"]
        result["matched_order_id"] = matched_order["order_id"] if matched_order else None
        result["approval_links"] = None  # No longer using approval links
        
        return result
        
    except Exception as e:
        logger.error(f"Failed to process invoice {invoice_id}: {e}", exc_info=True)
        result["error"] = str(e)
        return result


def execute_payment(invoice_id: int) -> Dict:
    """
    Execute payment for an approved invoice (PAY decision).
    
    Args:
        invoice_id: Invoice ID
    
    Returns:
        {
            "success": bool,
            "transaction_id": str,
            "message": str,
            "error": str (if failed)
        }
    """
    result = {
        "success": False,
        "transaction_id": None,
        "message": None,
        "error": None
    }
    
    try:
        invoice = get_invoice(invoice_id)
        
        if not invoice:
            result["error"] = "Invoice not found"
            return result
        
        if invoice["decision"] != "autopaid":
            result["error"] = f"Invoice decision is {invoice['decision']}, not autopaid"
            return result
        
        # TODO: Integrate with actual payment gateway
        # For now, simulate payment
        import uuid
        transaction_id = f"TXN-{uuid.uuid4().hex[:12].upper()}"
        
        # Update invoice
        conn = get_connection()
        cursor = conn.cursor()
        
        try:
            cursor.execute("""
                UPDATE invoices
                SET payment_status = 'completed',
                    transaction_id = ?,
                    paid_at = ?
                WHERE invoice_id = ?
            """, (
                transaction_id,
                datetime.utcnow().isoformat(),
                invoice_id
            ))
            
            conn.commit()
            
            result["success"] = True
            result["transaction_id"] = transaction_id
            result["message"] = f"Payment of ₹{invoice['amount']} processed successfully"
            
            logger.info(f"Payment executed for invoice {invoice_id}: {transaction_id}")
            
            return result
            
        finally:
            conn.close()
        
    except Exception as e:
        logger.error(f"Failed to execute payment for invoice {invoice_id}: {e}", exc_info=True)
        result["error"] = str(e)
        return result
