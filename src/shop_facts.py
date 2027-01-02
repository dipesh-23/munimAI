"""
What the assistant may know about the shop. Everything here only reads.

The connection is switched to read-only, so not even a mistake in this file could pay,
approve or change something. Bank details never get this far: bill_view() masks them.
"""

import re
import sqlite3
from datetime import datetime
from typing import Any, Dict, List
from zoneinfo import ZoneInfo

from src.dashboard import weekly_summary
from src.db import get_connection
from src.explain import bill_counts, bill_view, latest_bills, money
from src.masking import mask_text
from src.payment_processor import week_total

DIGITS = str.maketrans("०१२३४५६७८९", "0123456789")

# "bill 5", "invoice no. 5", "#5", "बिल 5", "बिल नंबर 5" and "5 नंबर का बिल"
_BILL = r"(?:invoices?|bills?|record|बिल|इनवॉइस|इन्वॉइस|चालान)"
_NUMBER_WORD = r"(?:no\.?|number|नंबर|नम्बर|नं\.?|क्रमांक)"
_BILL_NUMBER = re.compile(
    rf"(?:{_BILL}\s*{_NUMBER_WORD}?\s*#?|#)\s*(\d{{1,6}})(?![\d/\-])|(\d{{1,6}})\s*{_NUMBER_WORD}\s*\S{{0,3}}\s*{_BILL}", re.IGNORECASE)


def read_only_connection() -> sqlite3.Connection:
    """A connection that refuses every change."""
    conn = get_connection()
    conn.execute("PRAGMA query_only = ON")
    return conn


def _plain(text: str) -> str:
    """A number for comparison, without case, spaces, hyphens and slashes."""
    return re.sub(r"[\s\-/]+", "", text.lower())


def mentioned_bills(conn: sqlite3.Connection, question: str) -> List[Dict[str, Any]]:
    """The bills that a question names, by record number or by the number printed on the bill. At most three."""
    question = question.translate(DIGITS)
    numbers = [int(first or second) for first, second in _BILL_NUMBER.findall(question)]
    for row in conn.execute("SELECT invoice_id, invoice_no FROM invoices ORDER BY invoice_id DESC LIMIT 500"):
        printed = _plain(row["invoice_no"] or "")
        if len(printed) >= 4 and printed in _plain(question):
            numbers.append(row["invoice_id"])
    bills = []
    for number in list(dict.fromkeys(numbers))[:3]:
        row = conn.execute("SELECT * FROM invoices WHERE invoice_id = ?", (number,)).fetchone()
        if row:
            bills.append(bill_view(conn, dict(row)))
    return bills


def week_facts(conn: sqlite3.Connection) -> Dict[str, Any]:
    """This week's budget, paid, waiting and left, with the same functions as the Dashboard."""
    today = datetime.now(ZoneInfo("Asia/Kolkata"))
    config = conn.execute("SELECT * FROM shop LIMIT 1").fetchone()
    week = week_total(conn, today)
    return weekly_summary(week["payments"], week["held"], dict(config) if config else {}, today)


def one_line(bill: Dict[str, Any]) -> str:
    """A bill in one line."""
    paid = f" Test payment {bill['transaction_id']}." if bill["transaction_id"] else ""
    why = f" {bill['reason_sentence']}" if bill["reason_sentence"] else ""
    return (f"Bill #{bill['invoice_id']}: {(bill['supplier_name'] or 'Not read')[:60]}, number {(bill['invoice_no'] or 'Not read')[:40]}, "
            f"{money(bill['amount'], 'Rs ')}, dated {bill['invoice_date'] or 'Not read'}. {bill['decision_label']}.{why}{paid}")


def week_line(week: Dict[str, Any]) -> str:
    """The week's budget in one line."""
    left = f"{money(week['remaining'], 'Rs ')} is left" if week["remaining"] >= 0 else f"the week is over budget by {money(-week['remaining'], 'Rs ')}"
    return (f"This week ({week['week_start']} to {week['week_end']}): the budget is {money(week['budget'], 'Rs ')}, "
            f"{money(week['paid'], 'Rs ')} is paid, {money(week['pending'], 'Rs ')} is waiting, and {left}.")


def facts_for(question: str) -> Dict[str, Any]:
    """
    Everything the assistant may use for one question.

    Returns:
        "bills" (the bills that the question names), "short" (a short answer without any AI)
        and "text" (all facts, for the AI)
    """
    conn = read_only_connection()
    try:
        asked, week, counts = mentioned_bills(conn, question), week_facts(conn), bill_counts(conn)
        totals = (f"Bills on file: {counts['all']}. Paid {counts['paid']}, waiting {counts['waiting']}, "
                  f"blocked {counts['blocked']}, rejected {counts['rejected']}.")
        lines = [week_line(week), totals]
        for bill in asked:
            lines += ["", "The question is about this bill. " + one_line(bill)]
            lines += [f"- Check \"{c['title']}\": {'passed' if c['passed'] else 'FAILED'}. {c['sentence']}" for c in bill["checks"]]
        lines += ["", "The latest bills, newest first:"] + [one_line(bill) for bill in latest_bills(conn, 12)]
        lines += ["", "Suppliers:"] + [f"{mask_text(s['name'])[:60]} ({s['status']})"
                                       for s in conn.execute("SELECT name, status FROM suppliers ORDER BY name LIMIT 40")]
        lines += ["", "Purchase orders, newest first:"]
        lines += [f"{o['order_id']}: {mask_text(o['name'])[:60]}, {mask_text(o['item'])[:60]}, {money(o['total'], 'Rs ')}, {o['order_date']}"
                  for o in conn.execute("""SELECT o.*, s.name FROM orders o JOIN suppliers s USING (supplier_id)
                                           ORDER BY o.order_date DESC LIMIT 40""")]
    finally:
        conn.close()
    return {"bills": asked, "short": "\n".join([one_line(b) for b in asked] or [week_line(week), totals]), "text": "\n".join(lines)}


def all_bills() -> List[Dict[str, Any]]:
    """The latest bills with masked bank details, newest first."""
    conn = read_only_connection()
    try:
        return latest_bills(conn, 100)
    finally:
        conn.close()
