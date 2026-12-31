"""
What happens to a bill after it was read: decide, approve, reject, pay.

The rules are not here. src/decide_payment.py decides, and src/gateway.py makes the test
payment. This file does each action in one locked step, so nobody can come in between:

1. Finish old business: save a payment that the gateway made but that was not saved here.
2. Check.
3. Write the bill and its payment row. The database can still refuse here.
4. Pay, and add the TEST- ID and the audit entry.
5. Save everything together.

If any part fails, everything in the database is undone. The gateway keeps its own
records, so the next step finds a payment that was made and not saved.
"""

import json
import logging
import sqlite3
from datetime import datetime
from typing import Any, Dict, List, Optional
from zoneinfo import ZoneInfo

from src import gateway, order_matcher
from src.audit import APP, record
from src.dashboard import format_indian_number, get_this_week_payments
from src.db import get_connection, locked
from src.decide_payment import AUTOPAID, BLOCKED, HOLD, check_duplicate, decide_payment, normalize_string
from src.duplicate_tracker import log_duplicate_detection

logger = logging.getLogger(__name__)

REJECTED = "rejected"
WAITING = (HOLD, "flagged")  # "flagged" is an older word for a held bill

# Fixed sentences. The text of an error is never shown, because it may contain a detail of a bill.
NOT_SAVED = "This could not be saved. Nothing was changed in your records, and the bill is still waiting. Please try again."
PAYMENT_FAILED = "The payment did not go through. No new payment was made, and the bill is still waiting for you."
REJECTED_BEFORE = "You rejected this bill before. Find out why it came back before you approve it."
NOT_DECIDED = "The decision could not be saved, so nothing was decided."


# ============================================================
# Small helpers
# ============================================================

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


def payment_key(supplier_id: Optional[str], invoice_no: Optional[str], invoice_date: Optional[str],
                amount: Optional[float]) -> Optional[str]:
    """
    The key that makes sure the gateway pays a bill only once.

    It is built from the supplier and the cleaned number. A bill without a number uses its
    date and amount. With neither a number nor a date there is no key, and so no payment.
    """
    number = normalize_string(invoice_no)
    if supplier_id and number:
        return f"{supplier_id}|number|{number}"
    if supplier_id and invoice_date and amount is not None:
        return f"{supplier_id}|date|{invoice_date}|{round(amount * 100)}"
    return None


def _key_of(bill: Dict[str, Any]) -> Optional[str]:
    return payment_key(bill["supplier_id"], bill["invoice_no"], bill["invoice_date"], bill["amount"])


def _read_bill(conn: sqlite3.Connection, invoice_id: int) -> Optional[Dict[str, Any]]:
    row = conn.execute("SELECT * FROM invoices WHERE invoice_id = ?", (invoice_id,)).fetchone()
    return dict(row) if row else None


def _change_bill(conn: sqlite3.Connection, invoice_id: int, **values: Any) -> None:
    columns = ", ".join(f"{name} = ?" for name in values)
    conn.execute(f"UPDATE invoices SET {columns} WHERE invoice_id = ?", (*values.values(), invoice_id))


def _earlier_payments(conn: sqlite3.Connection, supplier_id: Optional[str]) -> List[Dict[str, Any]]:
    """The payments to one supplier. The engine compares a bill with no others."""
    return [dict(row) for row in conn.execute(
        "SELECT * FROM payments WHERE status = 'paid' AND supplier_id = ? ORDER BY paid_at DESC", (supplier_id,))]


def _amount_text(amount: float) -> str:
    return f"Rs {format_indian_number(float(amount))}"


def sentence_for(bill: Dict[str, Any]) -> Optional[str]:
    """
    The reason of a bill for the owner. Three reasons of this file become a plain sentence.
    (Every reason gets one in Module 5.)
    """
    if bill["reason"] == "payment_mismatch":
        paid = gateway.find(_key_of(bill) or "")
        paid_text = _amount_text(paid["amount"]) if paid else "another amount"
        return (f"The gateway already paid {paid_text} for this bill, but the bill says {_amount_text(bill['amount'])}. "
                "It cannot be approved. Reject it, and upload a clearer copy if the amount was read wrongly.")
    return {"payment_failed": PAYMENT_FAILED, "rejected_before": REJECTED_BEFORE}.get(bill["reason"], bill["reason"])


# ============================================================
# Which bills can be approved, and the week's total
# ============================================================

def reason_not_to_approve(conn: sqlite3.Connection, bill: Dict[str, Any]) -> Optional[str]:
    """
    Why the owner cannot approve this bill, or None if they can.

    Each case would leave a way to pay for the same goods twice. The weekly total uses the
    same function, so a bill that can never be paid does not use up the budget.
    """
    amount = bill["amount"]
    if amount is None or not 0 < amount < float("inf"):
        return "This bill has no readable amount, so it cannot be approved. Reject it and upload a clearer copy."

    if not conn.execute("SELECT 1 FROM suppliers WHERE supplier_id = ?", (bill["supplier_id"],)).fetchone():
        return "The supplier on this bill is not in your supplier list, so it cannot be approved."

    if _key_of(bill) is None:
        return ("This bill has no readable number and no readable date, so it cannot be approved. "
                "Reject it and upload a clearer copy.")

    if bill["reason"] == "payment_mismatch":
        return sentence_for(bill)

    order_id = bill["matched_order_id"]
    if order_id in order_matcher.closed_order_ids(conn, except_invoice_id=bill["invoice_id"], order_id=order_id):
        return f"Another accepted invoice has already billed {order_id}, so this bill cannot be approved."

    same = check_duplicate(bill, _earlier_payments(conn, bill["supplier_id"]),
                           order_matcher.earlier_bills(conn, bill["invoice_id"], bill["supplier_id"]))
    if same["reason"] == "duplicate":
        return f"{same['detail']} So this bill cannot be approved."

    return None


def week_total(conn: sqlite3.Connection, today: datetime, except_invoice_id: Optional[int] = None) -> Dict[str, Any]:
    """
    What this week's budget is used for. The engine, the Dashboard and the exports all use this.

    Returns:
        "payments": this week's payment rows
        "held": the waiting bills that the owner could still approve
        "total": the sum of both, in rupees
    """
    payments = get_this_week_payments(today, conn)
    waiting = conn.execute("SELECT * FROM invoices WHERE decision IN (?, ?) AND invoice_id IS NOT ?",
                           (*WAITING, except_invoice_id)).fetchall()
    held = [dict(row) for row in waiting if reason_not_to_approve(conn, dict(row)) is None]
    return {"payments": payments, "held": held, "total": sum(row["amount"] for row in payments + held)}


# ============================================================
# Paying
# ============================================================

def _accept(conn: sqlite3.Connection, bill: Dict[str, Any], event: str, actor: str, decided_by: str,
            reason: Optional[str], order_id: Optional[str], checks: Optional[str],
            receipt: Optional[Dict[str, Any]] = None, rule: Optional[str] = None) -> None:
    """
    Mark a bill as paid, and pay it. With a receipt, the gateway has already paid it.

    The rows are written first. If the database refuses them, the gateway is never asked.
    """
    key, now = _key_of(bill), datetime.utcnow().isoformat()
    _change_bill(conn, bill["invoice_id"], decision=AUTOPAID, decided_by=decided_by, reason=reason, decided_at=now,
                 checks=checks, matched_supplier_id=bill["supplier_id"], matched_order_id=order_id,
                 payment_status="completed", paid_at=now)
    payment_id = conn.execute("""
        INSERT INTO payments (supplier_id, invoice_no, amount, invoice_date, paid_at, status, invoice_id, payment_key, source)
        VALUES (?, ?, ?, ?, ?, 'paid', ?, ?, 'gateway')
    """, (bill["supplier_id"], bill["invoice_no"] or "", bill["amount"], bill["invoice_date"] or "", now,
          bill["invoice_id"], key)).lastrowid

    if receipt is None:
        gateway.pay(bill["supplier_id"], bill["amount"], key)
        receipt = gateway.find(key)

    # From here on the gateway has paid. The ID and the time are the gateway's own.
    _change_bill(conn, bill["invoice_id"], transaction_id=receipt["transaction_id"], paid_at=receipt["paid_at"])
    conn.execute("UPDATE payments SET transaction_id = ?, paid_at = ? WHERE payment_id = ?",
                 (receipt["transaction_id"], receipt["paid_at"], payment_id))
    record(conn, event, actor=actor, invoice_id=bill["invoice_id"], supplier_id=bill["supplier_id"], order_id=order_id,
           invoice_no=bill["invoice_no"], amount=bill["amount"], decision=AUTOPAID, rule=rule,
           transaction_id=receipt["transaction_id"])


def _pay_or_hold(conn: sqlite3.Connection, bill: Dict[str, Any], **details: Any) -> bool:
    """Accept and pay a bill. If the gateway fails, undo that and keep the bill waiting. True if it was paid."""
    conn.execute("SAVEPOINT payment")
    try:
        _accept(conn, bill, **details)
        return True
    except gateway.GatewayError as problem:
        conn.execute("ROLLBACK TO payment")
        logger.warning("The payment for invoice %s failed: %s", bill["invoice_id"], type(problem).__name__)

    _change_bill(conn, bill["invoice_id"], decision=HOLD, decided_by="FAIL_SAFE", reason="payment_failed",
                 decided_at=datetime.utcnow().isoformat(), checks=details["checks"],
                 matched_supplier_id=bill["supplier_id"], matched_order_id=details["order_id"])
    record(conn, "payment_failed", actor=details["actor"], invoice_id=bill["invoice_id"], supplier_id=bill["supplier_id"],
           order_id=details["order_id"], invoice_no=bill["invoice_no"], amount=bill["amount"], decision=HOLD,
           reason="payment_failed")
    return False


def finish_old_business(conn: sqlite3.Connection) -> List[int]:
    """
    Save every payment that the gateway made but that is not in our records.

    It runs at the start of each step, before any other bill is decided. It looks before
    it writes, so an error is always a real error and stops the step.

    Returns:
        The record numbers of the bills that were finished
    """
    finished = []
    rows = conn.execute("SELECT * FROM invoices WHERE decision IS NULL OR decision IN (?, ?) ORDER BY invoice_id", WAITING)
    bills = [dict(row) for row in rows.fetchall()]
    known = gateway.known_keys([_key_of(bill) for bill in bills])
    for bill in bills:
        key = _key_of(bill)
        receipt = gateway.find(key) if key in known and bill["amount"] is not None else None
        if not receipt or conn.execute("SELECT 1 FROM payments WHERE payment_key = ?", (key,)).fetchone():
            continue

        # After an older database was restored, the bill or its order may be accepted already.
        # Then change nothing: the normal checks block this one, or refuse its approval.
        others = order_matcher.earlier_bills(conn, bill["invoice_id"], bill["supplier_id"])
        if check_duplicate(bill, _earlier_payments(conn, bill["supplier_id"]), others)["reason"] == "duplicate":
            continue

        if round(receipt["amount"] * 100) != round(bill["amount"] * 100):
            if bill["reason"] != "payment_mismatch":
                _change_bill(conn, bill["invoice_id"], decision=HOLD, decided_by="FAIL_SAFE", reason="payment_mismatch",
                             decided_at=datetime.utcnow().isoformat())
                record(conn, "payment_mismatch", actor=APP, invoice_id=bill["invoice_id"], supplier_id=bill["supplier_id"],
                       invoice_no=bill["invoice_no"], amount=bill["amount"], earlier_amount=receipt["amount"],
                       decision=HOLD, reason="payment_mismatch")
            continue

        order_id = bill["matched_order_id"]
        if not order_id:
            choice = order_matcher.choose_order(bill["supplier_id"], bill["amount"], bill["invoice_date"], conn)
            order_id = choice["order_id"] if choice and choice["fits"] else None
        if order_id in order_matcher.closed_order_ids(conn, except_invoice_id=bill["invoice_id"]):
            continue

        _accept(conn, bill, event="payment_recovered", actor=APP, decided_by="payment_recovered", reason=None,
                order_id=order_id, checks=bill["checks"], receipt=receipt)
        logger.info("Saved the earlier payment of invoice %s", bill["invoice_id"])
        finished.append(bill["invoice_id"])
    return finished


# ============================================================
# The four actions
# ============================================================

def _hold_undecided(conn: sqlite3.Connection, invoice_id: int) -> None:
    """
    Keep a bill whose decision failed as waiting. If it is a copy of a bill on file, it is
    Blocked as usual. Its order is saved, so that an approval closes the order.
    """
    bill = _read_bill(conn, invoice_id)
    if not bill or bill["decision"] is not None:
        return
    order = order_matcher.choose_order(bill["supplier_id"], bill["amount"], bill["invoice_date"], conn)
    same = check_duplicate(bill, _earlier_payments(conn, bill["supplier_id"]),
                           order_matcher.earlier_bills(conn, invoice_id, bill["supplier_id"]))
    if same["reason"] == "duplicate":
        _save_decision(conn, bill, {"decision": BLOCKED, "decided_by": "PAY-002", "reason": "duplicate", "checks": None},
                       None, same["earlier_invoice_id"])
    else:
        _save_decision(conn, bill, {"decision": HOLD, "decided_by": "FAIL_SAFE", "reason": "not_checked", "checks": None},
                       order["order_id"] if order else None)


def finish_after_restart() -> None:
    """
    When the app starts: finish old business, and hold the bills that have no decision
    because the app stopped before it made one.
    """
    with locked() as conn:
        finish_old_business(conn)
        undecided = conn.execute("SELECT invoice_id FROM invoices WHERE decision IS NULL ORDER BY invoice_id").fetchall()
    for row in undecided:  # one step for each, so that a problem with one bill does not undo the others
        with locked() as conn:
            _hold_undecided(conn, row["invoice_id"])


def _save_decision(conn: sqlite3.Connection, bill: Dict[str, Any], decision: Dict[str, Any], order_id: Optional[str],
                   earlier_invoice_id: Optional[int] = None) -> None:
    """Save a decision that pays nothing, with its audit entry. A duplicate also goes into the duplicate log."""
    _change_bill(conn, bill["invoice_id"], decision=decision["decision"], decided_by=decision["decided_by"],
                 reason=decision["reason"], checks=decision["checks"], decided_at=datetime.utcnow().isoformat(),
                 matched_supplier_id=bill["supplier_id"], matched_order_id=order_id)
    duplicate = decision["reason"] == "duplicate"
    if duplicate:
        log_duplicate_detection(conn, bill, earlier_invoice_id)
    record(conn, "duplicate" if duplicate else "decision", actor=APP, invoice_id=bill["invoice_id"],
           earlier_invoice_id=earlier_invoice_id, supplier_id=bill["supplier_id"], order_id=order_id,
           invoice_no=bill["invoice_no"], amount=bill["amount"], decision=decision["decision"],
           rule=decision["decided_by"], reason=decision["reason"])


def _decide(conn: sqlite3.Connection, bill: Dict[str, Any]) -> None:
    """Ask the engine, and save or pay. Everything it needs is read inside the locked step."""
    invoice_id, supplier_id = bill["invoice_id"], bill["supplier_id"]
    today = datetime.now(ZoneInfo("Asia/Kolkata"))

    # An unknown supplier stays None, and the engine holds the invoice (PAY-001).
    supplier = conn.execute("SELECT * FROM suppliers WHERE supplier_id = ?", (supplier_id,)).fetchone()

    # The order may be only the closest one, or one that is already billed. The engine
    # then holds the invoice (PAY-003).
    order = order_matcher.choose_order(supplier_id, bill["amount"], bill["invoice_date"], conn) if supplier else None
    order_id = order["order_id"] if order else None

    shop = conn.execute("SELECT * FROM shop LIMIT 1").fetchone()
    decision = decide_payment(
        invoice=bill,
        supplier=dict(supplier) if supplier else None,
        order=order,
        earlier_payments=_earlier_payments(conn, supplier_id),
        week_spent=week_total(conn, today, except_invoice_id=invoice_id)["total"],
        config=dict(shop) if shop else None,
        today=today.date().isoformat(),
        earlier_bills=order_matcher.earlier_bills(conn, invoice_id, supplier_id),
    )
    earlier = next((check.get("earlier_invoice_id") for check in decision["checks"] if check["rule"] == "PAY-002"), None)
    decision["checks"] = json.dumps(decision["checks"], ensure_ascii=False)

    if decision["decision"] == AUTOPAID:
        _pay_or_hold(conn, bill, event="decision", actor=APP, decided_by=decision["decided_by"], reason=decision["reason"],
                     order_id=order_id, checks=decision["checks"], rule=decision["decided_by"])
    else:
        _save_decision(conn, bill, decision, order_id, earlier)


def process_confirmed_invoice(invoice_id: int) -> Dict:
    """
    Decide a confirmed invoice, and pay it if every check passes.

    Returns:
        {
            "success": bool,
            "decision": "autopaid" | "waiting_for_review" | "blocked",
            "decided_by": str,
            "reason": str,
            "checks": list of the seven saved checks,
            "matched_order_id": str or None,
            "earlier_invoice_id": the first bill, if this one is a duplicate,
            "explanation": the reason as the owner should see it,
            "error": a fixed sentence (if failed)
        }
    """
    error = None
    try:
        with locked() as conn:
            bill = _read_bill(conn, invoice_id)
            if not bill:
                error = "Invoice not found"
            elif not bill["owner_confirmed"]:
                error = "Invoice not confirmed by owner"
            else:
                finished = finish_old_business(conn)
                bill = _read_bill(conn, invoice_id)
                undecided = bill["decision"] is None or bill["decision"] in WAITING
                if invoice_id not in finished and undecided and bill["reason"] != "payment_mismatch":
                    _decide(conn, bill)
    except Exception as problem:
        # Everything was undone. Only the type is logged: the text may contain a detail of the bill.
        logger.error("Deciding invoice %s failed: %s", invoice_id, type(problem).__name__)
        error = NOT_DECIDED
        try:
            with locked() as conn:
                _hold_undecided(conn, invoice_id)
        except Exception as second:
            logger.error("Invoice %s stays without a decision: %s", invoice_id, type(second).__name__)

    conn = get_connection()
    try:
        bill = _read_bill(conn, invoice_id) or dict.fromkeys(("decision", "decided_by", "reason", "checks", "matched_order_id"))
        first = conn.execute("""SELECT earlier_invoice_id FROM audit_log WHERE event = 'duplicate' AND invoice_id = ?""",
                             (invoice_id,)).fetchone()
    finally:
        conn.close()
    return {
        "success": error is None,
        "decision": bill["decision"],
        "decided_by": bill["decided_by"],
        "reason": bill["reason"],
        "checks": json.loads(bill["checks"] or "[]"),
        "matched_order_id": bill["matched_order_id"],
        "earlier_invoice_id": first["earlier_invoice_id"] if first else None,
        "explanation": sentence_for(bill),
        "error": error,
    }


def approve_invoice(invoice_id: int, user: str) -> Dict[str, Any]:
    """
    The owner approves a waiting bill, and it is paid. Check the password before calling this.

    Returns:
        "status": the HTTP status, and "error" or "message": a sentence for the owner
    """
    try:
        with locked() as conn:
            finished = finish_old_business(conn)
            bill = _read_bill(conn, invoice_id)
            if not bill:
                return {"status": 404, "error": "Invoice not found"}
            if invoice_id in finished:
                return {"status": 200, "message": "This bill was already paid. The payment is now in your records."}
            if bill["decision"] not in WAITING:
                return {"status": 400, "error": "Invoice is not flagged or held"}
            refusal = reason_not_to_approve(conn, bill)
            if refusal:
                logger.warning("Approval of invoice %s refused", invoice_id)
                return {"status": 400, "error": refusal}
            paid = _pay_or_hold(conn, bill, event="approval", actor=user, decided_by="manual_confirmation",
                                reason="Manually confirmed by owner after review", order_id=bill["matched_order_id"],
                                checks=bill["checks"])
    except Exception as problem:
        logger.error("Approving invoice %s failed: %s", invoice_id, type(problem).__name__)
        return {"status": 500, "error": NOT_SAVED}
    if not paid:
        return {"status": 502, "error": PAYMENT_FAILED}
    return {"status": 200, "message": "Invoice confirmed and moved to Done"}


def reject_invoice(invoice_id: int, user: str) -> Dict[str, Any]:
    """
    The owner rejects a waiting bill. The record and its file stay, so the same bill is
    noticed if it comes back. Check the password before calling this.

    Returns:
        "status": the HTTP status, and "error" or "message": a sentence for the owner
    """
    try:
        with locked() as conn:
            finished = finish_old_business(conn)
            bill = _read_bill(conn, invoice_id)
            if not bill:
                return {"status": 404, "error": "Invoice not found"}
            if invoice_id in finished:
                return {"status": 400, "error": "This bill was already paid, so it cannot be rejected."}
            if bill["decision"] not in WAITING:
                return {"status": 400, "error": "Only a bill that is waiting for you can be rejected."}
            _change_bill(conn, invoice_id, decision=REJECTED, decided_by="manual_rejection",
                         reason="Rejected by owner after review", decided_at=datetime.utcnow().isoformat())
            record(conn, "rejection", actor=user, invoice_id=invoice_id, supplier_id=bill["supplier_id"],
                   order_id=bill["matched_order_id"], invoice_no=bill["invoice_no"], amount=bill["amount"], decision=REJECTED)
    except Exception as problem:
        logger.error("Rejecting invoice %s failed: %s", invoice_id, type(problem).__name__)
        return {"status": 500, "error": NOT_SAVED}
    return {"status": 200, "message": "Invoice rejected. It stays in your list."}
