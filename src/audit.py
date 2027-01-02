"""
The audit trail: who did what, and when.

record() is the only function that writes an entry. An entry can never be changed or
deleted (src/db.py has the rules), so it must never contain a secret:

- Each allowed field is a named input. Python refuses any other name, so a password or
  the free text on a bill has no way in.
- Bank details are masked here, whatever the caller sends.
- Our own names and numbers are saved as they are, so that an entry can be followed up:
  the user's e-mail, record, supplier and order numbers, and the TEST- ID.

record() does not save by itself. It joins the caller's transaction, so a change and its
entry are saved together or not at all.
"""

import re
import sqlite3
from datetime import datetime
from typing import Any, Dict, List, Optional

from src.dashboard import india_time
from src.masking import mask_account, mask_ifsc, mask_text, mask_upi

# The actor of everything that no person did
APP = "MunimAI"

EVENTS = [
    "login", "login_failed", "logout", "password_refused",
    "upload", "extraction", "decision", "duplicate",
    "approval", "rejection", "payment_failed", "payment_mismatch", "payment_recovered",
    "supplier_change", "bank_details_viewed", "order_change", "settings_change",
    "payment_imported", "import_skipped",
]

_CODE_WORD = re.compile(r"[a-z_]{1,40}")
_RULE = re.compile(r"[A-Z_]{1,20}(-\d{3})?")
_TEST_ID = re.compile(r"TEST-[0-9A-Z]+")

_MASKS = {"account_no": mask_account, "ifsc": mask_ifsc, "upi_id": mask_upi}


def _checked(name: str, value: Optional[str], pattern: re.Pattern) -> Optional[str]:
    """The value, if it has the expected form. Free text does not."""
    if value is not None and not pattern.fullmatch(value):
        raise ValueError(f"An audit entry cannot have this {name}.")
    return value


def _masked(field: Optional[str], value: Optional[str]) -> Optional[str]:
    """The old or new value of a changed detail, masked."""
    return value if not value else _MASKS.get(field, mask_text)(str(value))


def record(
    conn: sqlite3.Connection,
    event: str,
    *,
    at: Optional[str] = None,
    actor: Optional[str] = None,
    invoice_id: Optional[int] = None,
    earlier_invoice_id: Optional[int] = None,
    supplier_id: Optional[str] = None,
    order_id: Optional[str] = None,
    invoice_no: Optional[str] = None,
    amount: Optional[float] = None,
    earlier_amount: Optional[float] = None,
    decision: Optional[str] = None,
    rule: Optional[str] = None,
    reason: Optional[str] = None,
    field: Optional[str] = None,
    old_value: Optional[str] = None,
    new_value: Optional[str] = None,
    transaction_id: Optional[str] = None,
) -> None:
    """
    Add one entry. The caller saves it, together with the change it describes.

    Args:
        event: One of EVENTS
        at: The time in UTC. Now, if it is left out.
        actor: The user's e-mail, APP, or None if nobody is known
        earlier_amount: The old limit, the order's old total, or what the gateway paid
        reason: One short code word, such as over_budget. Never a sentence.
    """
    if event not in EVENTS:
        raise ValueError("This is not an audit event.")

    values = {
        "at": at or datetime.utcnow().isoformat(),
        "event": event,
        "actor": actor,
        "invoice_id": invoice_id,
        "earlier_invoice_id": earlier_invoice_id,
        "supplier_id": supplier_id,
        "order_id": order_id,
        "invoice_no": mask_text(invoice_no),
        "amount": None if amount is None else float(amount),
        "earlier_amount": None if earlier_amount is None else float(earlier_amount),
        "decision": _checked("decision", decision, _CODE_WORD),
        "rule": _checked("rule", rule, _RULE),
        "reason": _checked("reason", reason, _CODE_WORD),
        "field": _checked("field", field, _CODE_WORD),
        "old_value": _masked(field, old_value),
        "new_value": _masked(field, new_value),
        "transaction_id": _checked("payment ID", transaction_id, _TEST_ID),
    }
    conn.execute(
        f"INSERT INTO audit_log ({', '.join(values)}) VALUES ({', '.join('?' * len(values))})",
        tuple(values.values()),
    )


def entries(conn: sqlite3.Connection) -> List[Dict[str, Any]]:
    """Every entry, the newest first, with its time in India."""
    rows = [dict(row) for row in conn.execute("SELECT * FROM audit_log ORDER BY at DESC, entry_id DESC")]
    for row in rows:
        moment = india_time(row["at"])
        row["at"] = moment.strftime("%Y-%m-%d %H:%M:%S") if moment else row["at"]
    return rows
