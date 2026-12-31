"""
Bills in plain words. This file only describes what was saved. It never decides anything.

bill_view() is what every page, the upload reply and the assistant show for a bill. Bank
details are masked here, so a full number has no way to a page.
"""

import json
import re
import sqlite3
from typing import Any, Dict, List, Optional

from src.dashboard import format_indian_number, india_time
from src.masking import mask_account, mask_ifsc, mask_text, mask_upi
from src.payment_processor import sentence_for

# The seven checks in the order in which the engine uses them
RULE_TITLES = {
    "FAIL_SAFE": "All details can be read",
    "PAY-002": "Not billed before",
    "PAY-001": "Known supplier",
    "PAY-006": "Bank details are unchanged",
    "PAY-003": "Matches a purchase order",
    "PAY-004": "Within this week's budget",
    "AUTO-001": "Safe to pay without you",
}

# Every reason word that a bill can be held or blocked for
REASONS = {
    "missing_data": "A needed detail could not be read.",
    "invalid_amount": "The amount is not a number above zero.",
    "invalid_date": "The date could not be read.",
    "future_date": "The bill is dated in the future.",
    "invalid_setting": "A shop setting is missing or not usable.",
    "duplicate": "This bill was already paid, or is already on file.",
    "rejected_before": "You rejected this bill before.",
    "unknown_supplier": "The supplier is not in your supplier list.",
    "supplier_suspended": "The supplier is not active.",
    "bank_changed": "The bank details differ from the ones on file.",
    "no_order": "No open purchase order was found for this bill.",
    "amount_mismatch": "The amount differs from the purchase order.",
    "already_billed": "Another bill was already accepted for this order.",
    "over_budget": "Paying this bill would go over this week's budget.",
    "over_limit": "The amount is over the auto-pay limit.",
    "new_supplier": "This supplier was never paid before.",
    "suspicious_text": "The bill contains words that push for a quick payment.",
    "low_confidence": "The AI was not sure enough about its reading.",
    "not_checked": "The checks could not be finished.",
    "payment_mismatch": "The gateway already paid another amount for this bill.",
    "payment_failed": "The payment did not go through.",
}

DECISIONS = {
    "autopaid": ("Autopaid", "paid"),
    "waiting_for_review": ("Waiting for you", "waiting"),
    "flagged": ("Waiting for you", "waiting"),
    "blocked": ("Blocked", "blocked"),
    "rejected": ("Rejected", "rejected"),
}


def money(amount: Optional[float], sign: str = "₹") -> str:
    """An amount as people write it: ₹1,25,000 or ₹99.50. "Not read" if it is missing."""
    if amount is None:
        return "Not read"
    return sign + format_indian_number(float(amount)).removesuffix(".00")


def when(saved: Optional[str]) -> str:
    """A saved time as a time in India, such as 31 Dec 2026, 16:29."""
    moment = india_time(saved)
    return moment.strftime("%d %b %Y, %H:%M") if moment else ""


def reason_words(reason: Optional[str]) -> str:
    """A reason word as a sentence."""
    return REASONS.get(reason or "", "")


def _sentence(check: Dict[str, Any], bill: Dict[str, Any], order: Optional[Dict[str, Any]]) -> str:
    """One plain sentence for one check."""
    if check["reason"] == "amount_mismatch" and order and bill["amount"] is not None:
        difference = bill["amount"] - order["total"]
        return (f"Order {order['order_id']} is {money(order['total'], 'Rs ')}. "
                f"This bill is {money(abs(difference), 'Rs ')} {'more' if difference > 0 else 'less'}.")
    text = re.sub(r"Rs (\d+\.\d\d)", lambda found: money(float(found.group(1)), "Rs "), check["detail"])
    return f"Not checked. {text}" if check["reason"] == "not_checked" else text


def explain_checks(bill: Dict[str, Any], order: Optional[Dict[str, Any]] = None) -> List[Dict[str, Any]]:
    """The saved checks of a bill, each with a title, passed or not, and one sentence."""
    try:
        checks = json.loads(bill.get("checks") or "[]")
        return [{
            "rule": check["rule"],
            "title": RULE_TITLES.get(check["rule"], check["rule"]),
            "passed": bool(check["passed"]),
            "reason": check["reason"],
            "sentence": _sentence(check, bill, order),
        } for check in checks]
    except (TypeError, ValueError, KeyError):
        return []


def _bank_lines(bill: Dict[str, Any], supplier: Optional[sqlite3.Row]) -> List[Dict[str, Any]]:
    """The bank details on the bill next to the ones on file, both masked."""
    lines = []
    for field, label, mask in [("account_no", "Account", mask_account), ("ifsc", "IFSC", mask_ifsc), ("upi_id", "UPI ID", mask_upi)]:
        on_bill, on_file = bill.get(field), supplier[field] if supplier else None
        if on_bill or on_file:
            lines.append({"label": label, "on_bill": mask(on_bill) if on_bill else "Not read",
                          "on_file": mask(on_file) if on_file else "nothing"})
    return lines


def bill_view(conn: sqlite3.Connection, bill: Dict[str, Any]) -> Dict[str, Any]:
    """Everything that may be shown for one bill. bill is the whole invoice row."""
    order = conn.execute("SELECT * FROM orders WHERE order_id = ?", (bill["matched_order_id"],)).fetchone()
    order = dict(order) if order else None
    supplier = conn.execute("SELECT * FROM suppliers WHERE supplier_id = ?", (bill["supplier_id"],)).fetchone()
    checks = explain_checks(bill, order)
    label, style = DECISIONS.get(bill["decision"], ("Not decided yet", "waiting"))
    approved = bill["decision"] == "autopaid" and bill["decided_by"] == "manual_confirmation"

    deciding = next((c["sentence"] for c in checks if c["reason"] and c["reason"] == bill["reason"]), None)
    if bill["reason"] in ("payment_mismatch", "payment_failed"):
        deciding = sentence_for(bill)

    return {
        "invoice_id": bill["invoice_id"],
        "supplier_id": bill["supplier_id"],
        "supplier_name": mask_text(bill["supplier_name"]),
        "invoice_no": mask_text(bill["invoice_no"]),
        "invoice_date": bill["invoice_date"],
        "amount": bill["amount"],
        "language": (bill["language"] or "").capitalize() or None,
        "confidence": bill["confidence"],
        "bank": _bank_lines(bill, supplier),
        "decision": bill["decision"],
        "decision_label": "Approved by you and paid" if approved else label,
        "style": style,
        "rule": bill["decided_by"] if bill["decided_by"] in RULE_TITLES else None,
        "reason": bill["reason"] if bill["reason"] in REASONS else None,
        "reason_title": reason_words(bill["reason"]),
        "reason_sentence": deciding or reason_words(bill["reason"]),
        "checks": checks,
        "failed_checks": [check for check in checks if not check["passed"]],
        "order": order,
        "order_matches": any(check["rule"] == "PAY-003" and check["passed"] for check in checks),
        "transaction_id": bill["transaction_id"],
        "uploaded_at": when(bill["uploaded_at"]),
        "decided_at": when(bill["decided_at"]),
        "paid_at": when(bill["paid_at"]),
    }


def bill_counts(conn: sqlite3.Connection) -> Dict[str, Any]:
    """
    How many bills are paid, waiting, blocked and rejected, and all of them.

    Also "stopped", the amounts of the bills that were not paid, and "without_owner", the
    number of bills that the rules alone paid or blocked.
    """
    counts: Dict[str, Any] = {"all": 0, "paid": 0, "waiting": 0, "blocked": 0, "rejected": 0, "stopped": 0, "without_owner": 0}
    for row in conn.execute("""SELECT decision, decided_by, COUNT(*) AS bills, COALESCE(SUM(amount), 0) AS amount
                               FROM invoices GROUP BY decision, decided_by"""):
        style = DECISIONS.get(row["decision"], ("", "waiting"))[1]
        counts["all"] += row["bills"]
        counts[style] += row["bills"]
        if style != "paid":
            counts["stopped"] += row["amount"]
        if style == "blocked" or (style == "paid" and row["decided_by"] == "AUTO-001"):
            counts["without_owner"] += row["bills"]
    return counts


def latest_bills(conn: sqlite3.Connection, limit: int) -> List[Dict[str, Any]]:
    """The newest bills, each as bill_view() shows it."""
    rows = conn.execute("SELECT * FROM invoices ORDER BY invoice_id DESC LIMIT ?", (limit,)).fetchall()
    return [bill_view(conn, dict(row)) for row in rows]
