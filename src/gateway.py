"""
The test gateway: it plays the part of a payment company. No real money moves.

There is no network code here. A payment is one row in a file of its own, next to the
database. It is a separate file because a real payment company also keeps its own
records: if the app stops after paying and before saving, the gateway still knows
that the bill was paid.

Each payment has a key, built from the bill. The gateway pays a key once and never again.
"""

import sqlite3
from contextlib import contextmanager
from datetime import datetime
from typing import Any, Dict, Iterator, List, Optional, Set
from uuid import uuid4

from src.db import LOCK_WAIT, get_gateway_path

# A test can set this to True. Then pay() fails before it saves anything.
fail_payments = False


class GatewayError(Exception):
    """The gateway did not make this payment."""


class KeyAlreadyUsed(GatewayError):
    """This key was paid before."""


@contextmanager
def _records() -> Iterator[sqlite3.Connection]:
    conn = sqlite3.connect(str(get_gateway_path()), timeout=LOCK_WAIT)
    conn.row_factory = sqlite3.Row
    try:
        yield conn
    finally:
        conn.close()


def pay(payee: str, amount: float, key: str) -> str:
    """
    Make one test payment and return its ID, such as TEST-3F2A9C01B7D4.

    Args:
        payee: The supplier number. Never a bank account number.
        amount: Rupees, more than zero
        key: The payment key of the bill

    Raises:
        KeyAlreadyUsed: this key was paid before. Nothing is paid.
        GatewayError: the payment failed. Nothing is paid.
    """
    if fail_payments:
        raise GatewayError("The gateway was told to fail.")
    if not payee or not key or amount is None or not 0 < amount < float("inf"):
        raise GatewayError("A payment needs a payee, a key and an amount above zero.")

    transaction_id = "TEST-" + uuid4().hex[:12].upper()
    with _records() as conn:
        conn.execute("""
            CREATE TABLE IF NOT EXISTS test_payments (
                key TEXT PRIMARY KEY, transaction_id TEXT NOT NULL, payee TEXT NOT NULL,
                amount REAL NOT NULL, paid_at TEXT NOT NULL
            )
        """)
        try:
            conn.execute("INSERT INTO test_payments VALUES (?, ?, ?, ?, ?)",
                         (key, transaction_id, payee, float(amount), datetime.utcnow().isoformat()))
        except sqlite3.IntegrityError:
            raise KeyAlreadyUsed("This bill was paid before.") from None
        conn.commit()
    return transaction_id


def known_keys(keys: List[Optional[str]]) -> Set[str]:
    """Which of these keys were paid. Looking never creates the file."""
    if not any(keys) or not get_gateway_path().exists():
        return set()
    with _records() as conn:
        if not conn.execute("SELECT 1 FROM sqlite_master WHERE name = 'test_payments'").fetchone():
            return set()
        return {key for key in keys if key and conn.execute("SELECT 1 FROM test_payments WHERE key = ?", (key,)).fetchone()}


def find(key: str) -> Optional[Dict[str, Any]]:
    """The payment with this key, or None. Looking never creates the file."""
    if not get_gateway_path().exists():
        return None
    with _records() as conn:
        if not conn.execute("SELECT 1 FROM sqlite_master WHERE name = 'test_payments'").fetchone():
            return None
        row = conn.execute("SELECT * FROM test_payments WHERE key = ?", (key,)).fetchone()
        return dict(row) if row else None
