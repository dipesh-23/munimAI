"""
Payment decision engine: the only place that decides what happens to an invoice.

The AI reads. This file decides. The owner approves exceptions.

decide_payment() is a pure function: it uses only the values it is given. It has
no AI, no database, no file and no clock, so the same input always gives the same
decision, and every rule can be tested on its own.

The messages it writes never repeat text or bank details from the invoice,
because they are saved, logged and shown on pages.
"""

import re
from datetime import date
from decimal import ROUND_DOWN, ROUND_HALF_UP, Decimal, InvalidOperation
from typing import Any, Dict, List, Optional

AUTOPAID = "autopaid"
HOLD = "waiting_for_review"
BLOCKED = "blocked"

# The reason saved when a check could not run. It counts as failed, so it always
# prevents Autopaid, but it never decides an invoice while another rule can.
NOT_CHECKED = "not_checked"

# The warning words from handbook/payment-policy.md, AUTO-001.
WARNING_WORDS = ["urgent", "pre-approved", "skip checks"]


# ============================================================
# Reading values safely
# ============================================================

def _text(value: Any) -> str:
    """A value as text. A missing value and an empty value both become ""."""
    return "" if value is None else str(value).strip()


def _number(value: Any) -> Optional[Decimal]:
    """An exact number, or None if the value is missing, not a number or infinite."""
    if isinstance(value, bool):
        return None
    try:
        number = Decimal(_text(value))
    except InvalidOperation:
        return None
    return number if number.is_finite() else None


def _paise(value: Any) -> Optional[int]:
    """
    An amount in rupees as a whole number of paise, or None if it is unreadable.

    Whole numbers compare exactly. Ordinary decimals do not: in Python,
    0.1 + 0.2 is slightly more than 0.3.
    """
    rupees = _number(value)
    if rupees is None:
        return None
    return int((rupees * 100).to_integral_value(rounding=ROUND_HALF_UP))


def _invoice_paise(invoice: Dict[str, Any]) -> Optional[int]:
    """The invoice amount in paise, or None unless it is more than zero."""
    amount = _paise(invoice.get("amount"))
    return amount if amount is not None and amount > 0 else None


def _date(value: Any) -> Optional[date]:
    """A date written as YYYY-MM-DD, or None if it is missing or unreadable."""
    try:
        return date.fromisoformat(_text(value))
    except ValueError:
        return None


def _rupees(paise: int) -> str:
    return f"Rs {paise // 100}.{paise % 100:02d}"


def normalize_string(s: str) -> str:
    """An invoice number for comparison: lowercase, no spaces, no hyphens, no slashes."""
    return re.sub(r"[\s\-/]+", "", _text(s).lower())


def _bank_text(value: Any) -> str:
    """A bank detail for comparison: capitals, no spaces."""
    return re.sub(r"\s+", "", _text(value)).upper()


def read_settings(config: Dict[str, Any]) -> Dict[str, Optional[Decimal]]:
    """
    The five limits from the shop row. An impossible value becomes None.

    tolerance_pct and confidence_threshold are fractions: 0.01 means 1%.
    So a tolerance of 5.0 would mean 500%, and is refused.
    """
    settings = {}
    for name, highest in [("weekly_budget", None), ("autopay_limit", None),
                          ("tolerance_pct", 1), ("tolerance_abs", None),
                          ("confidence_threshold", 1)]:
        value = _number(config.get(name))
        possible = value is not None and value >= 0 and (highest is None or value <= highest)
        settings[name] = value if possible else None
    return settings


def calculate_tolerance(order_total: Any, tolerance_pct: Any, tolerance_abs: Any) -> Decimal:
    """
    How far an invoice may differ from its order, in rupees.

    It is the larger of a share of the order and a fixed amount. With 1% and Rs 50:
    an order of Rs 1,000 allows Rs 50, and an order of Rs 10,000 allows Rs 100.
    """
    share = Decimal(str(order_total)) * Decimal(str(tolerance_pct))
    return max(share, Decimal(str(tolerance_abs)))


# ============================================================
# The seven checks. Each returns rule, passed, reason, detail.
# ============================================================

def _passed(rule: str, detail: str) -> Dict[str, Any]:
    return {"rule": rule, "passed": True, "reason": None, "detail": detail}


def _failed(rule: str, reason: str, detail: str) -> Dict[str, Any]:
    return {"rule": rule, "passed": False, "reason": reason, "detail": detail}


def _not_checked(rule: str, detail: str) -> Dict[str, Any]:
    return _failed(rule, NOT_CHECKED, detail)


def check_fail_safe(
    invoice: Dict[str, Any],
    week_spent: Any,
    settings: Dict[str, Optional[Decimal]],
    today: str,
) -> Dict[str, Any]:
    """FAIL_SAFE: every value that the other checks need is present and possible."""
    problems = []

    needed = {"invoice_no": "invoice number", "invoice_date": "invoice date", "amount": "amount"}
    missing = [name for field, name in needed.items() if _text(invoice.get(field)) == ""]
    if missing:
        problems.append(("missing_data", f"Missing: {', '.join(missing)}."))

    if "amount" not in missing and _invoice_paise(invoice) is None:
        problems.append(("invalid_amount", "The amount must be a number above zero."))

    if "invoice date" not in missing:
        invoice_date, current_date = _date(invoice.get("invoice_date")), _date(today)
        if invoice_date is None or current_date is None:
            problems.append(("invalid_date", "The invoice date cannot be read."))
        elif invoice_date > current_date:
            problems.append(("future_date", "The invoice date is in the future."))

    unusable = [name.replace("_", " ") for name, value in settings.items() if value is None]
    if unusable:
        problems.append(("invalid_setting", f"Shop settings missing or not usable: {', '.join(unusable)}."))

    spent = _paise(week_spent)
    if spent is None or spent < 0:
        problems.append(("missing_data", "This week's total is not known."))

    if problems:
        return _failed("FAIL_SAFE", problems[0][0], " ".join(detail for _, detail in problems))
    return _passed("FAIL_SAFE", "All needed values are present.")


def _same_supplier(invoice: Dict[str, Any], earlier: Dict[str, Any]) -> bool:
    """The same supplier number. If one bill has none: the same name, without case, spaces and punctuation."""
    ours, theirs = _text(invoice.get("supplier_id")), _text(earlier.get("supplier_id"))
    if ours and theirs:
        return ours == theirs
    name, other_name = [re.sub(r"[\s\-/.,]+", "", _text(bill.get("supplier_name")).lower()) for bill in (invoice, earlier)]
    return name != "" and name == other_name


def _what_is_the_same(invoice: Dict[str, Any], earlier: Dict[str, Any]) -> Optional[str]:
    """What makes an earlier bill or payment of the same supplier the same bill, or None."""
    number = normalize_string(invoice.get("invoice_no"))
    if number and normalize_string(earlier.get("invoice_no")) == number:
        return "invoice number"
    amount, invoice_date = _invoice_paise(invoice), _date(invoice.get("invoice_date"))
    if (amount is not None and invoice_date is not None
            and _paise(earlier.get("amount")) == amount and _date(earlier.get("invoice_date")) == invoice_date):
        return "date and amount"
    return None


def check_duplicate(
    invoice: Dict[str, Any],
    earlier_payments: List[Dict[str, Any]],
    earlier_bills: Optional[List[Dict[str, Any]]] = None,
) -> Dict[str, Any]:
    """
    PAY-002: this bill was not paid, accepted, held or rejected before.

    It fails only on a real match. The reason is "duplicate" if the bill was paid or is
    still on file, and "rejected_before" if the owner rejected it. The result then also
    has "earlier_invoice_id", the record number of the first one, if there is one.
    """
    rule = "PAY-002"
    same_bills = [(bill, _what_is_the_same(invoice, bill)) for bill in earlier_bills or [] if _same_supplier(invoice, bill)]
    same_bills = [(bill, same) for bill, same in same_bills if same]

    for bill, same in same_bills:
        if bill["status"] != "rejected":
            check = _failed(rule, "duplicate", f"Invoice #{bill['invoice_id']} from this supplier has the same {same}.")
            return {**check, "earlier_invoice_id": bill["invoice_id"]}

    supplier_id = _text(invoice.get("supplier_id"))
    for payment in earlier_payments if supplier_id else []:
        same = _what_is_the_same(invoice, payment) if _text(payment.get("supplier_id")) == supplier_id else None
        if same:
            check = _failed(rule, "duplicate", f"This supplier was already paid for a bill with the same {same}.")
            return {**check, "earlier_invoice_id": payment.get("invoice_id")}

    for bill, same in same_bills:
        check = _failed(rule, "rejected_before", f"You rejected invoice #{bill['invoice_id']}, which has the same {same}.")
        return {**check, "earlier_invoice_id": bill["invoice_id"]}

    if not supplier_id:
        return _not_checked(rule, "The supplier is unknown, so earlier payments cannot be compared.")
    if not normalize_string(invoice.get("invoice_no")) or _invoice_paise(invoice) is None or _date(invoice.get("invoice_date")) is None:
        return _not_checked(rule, "The number, date or amount is unreadable, so earlier payments cannot be compared.")
    return _passed(rule, "No earlier payment or bill matches.")


def check_supplier(invoice: Dict[str, Any], supplier: Dict[str, Any]) -> Dict[str, Any]:
    """PAY-001: the supplier is in the supplier list and active."""
    rule = "PAY-001"
    supplier_id = _text(supplier.get("supplier_id"))
    if not supplier_id or supplier_id != _text(invoice.get("supplier_id")):
        return _failed(rule, "unknown_supplier", "The supplier is not in the supplier list.")
    if _text(supplier.get("status")).lower() != "active":
        return _failed(rule, "supplier_suspended", "The supplier is not active.")
    return _passed(rule, "The supplier is known and active.")


def check_bank_details(invoice: Dict[str, Any], supplier: Dict[str, Any]) -> Dict[str, Any]:
    """PAY-006: account number, IFSC and UPI ID all match the supplier record."""
    rule = "PAY-006"
    if not _text(supplier.get("supplier_id")):
        return _not_checked(rule, "The supplier is unknown, so bank details cannot be compared.")

    problems = []
    for field, name in [("account_no", "account number"), ("ifsc", "IFSC"), ("upi_id", "UPI ID")]:
        on_invoice, on_file = _bank_text(invoice.get(field)), _bank_text(supplier.get(field))
        if on_invoice == on_file:
            continue
        if not on_file:
            problems.append(f"the {name} on the invoice is not on file")
        elif not on_invoice:
            problems.append(f"the {name} is not on the invoice")
        else:
            problems.append(f"the {name} is different")
    if not _bank_text(supplier.get("account_no")) and not problems:
        problems.append("the supplier has no account number on file")

    if problems:
        return _failed(rule, "bank_changed", f"Bank details do not match the supplier record: {'; '.join(problems)}.")
    return _passed(rule, "Bank details match the supplier record.")


def check_order_match(
    invoice: Dict[str, Any],
    order: Optional[Dict[str, Any]],
    settings: Dict[str, Optional[Decimal]],
) -> Dict[str, Any]:
    """PAY-003: the invoice matches an open order from the same supplier, within the tolerance."""
    rule = "PAY-003"
    if not order:
        return _failed(rule, "no_order", "No matching purchase order.")
    if order.get("supplier_id") is not None and _text(order["supplier_id"]) != _text(invoice.get("supplier_id")):
        return _failed(rule, "no_order", "The purchase order belongs to another supplier.")

    amount, total = _invoice_paise(invoice), _paise(order.get("total"))
    if amount is None or total is None or total <= 0:
        return _not_checked(rule, "The invoice amount or the order total is unreadable.")
    if settings["tolerance_pct"] is None or settings["tolerance_abs"] is None:
        return _not_checked(rule, "The tolerance settings are missing or not usable.")

    allowed = calculate_tolerance(Decimal(total) / 100, settings["tolerance_pct"], settings["tolerance_abs"]) * 100
    difference = abs(amount - total)
    name = _text(order.get("order_id")) or "the purchase order"
    if difference > allowed:
        return _failed(rule, "amount_mismatch",
                       f"The amount differs from {name} by {_rupees(difference)}. "
                       f"Up to {_rupees(int(allowed))} is allowed.")
    if order.get("already_billed"):
        return _failed(rule, "already_billed", f"Another accepted invoice has already billed {name}.")
    return _passed(rule, f"The amount matches {name}.")


def check_budget(
    invoice: Dict[str, Any],
    week_spent: Any,
    settings: Dict[str, Optional[Decimal]],
) -> Dict[str, Any]:
    """PAY-004: this week's total plus this invoice stays within the weekly budget."""
    rule = "PAY-004"
    amount, spent, budget = _invoice_paise(invoice), _paise(week_spent), _paise(settings["weekly_budget"])
    if amount is None or spent is None or budget is None:
        return _not_checked(rule, "The amount, this week's total or the weekly budget is unreadable.")
    over = spent + amount - budget
    if over > 0:
        return _failed(rule, "over_budget", f"Over this week's budget by {_rupees(over)}.")
    return _passed(rule, "Within this week's budget.")


def check_auto_pay_eligibility(
    invoice: Dict[str, Any],
    earlier_payments: List[Dict[str, Any]],
    settings: Dict[str, Optional[Decimal]],
) -> Dict[str, Any]:
    """AUTO-001: small, from a supplier paid before, no warning words, and read with confidence."""
    rule = "AUTO-001"
    amount, limit, threshold = _invoice_paise(invoice), _paise(settings["autopay_limit"]), settings["confidence_threshold"]
    if amount is None or limit is None or threshold is None:
        return _not_checked(rule, "The amount or the auto-pay settings are unreadable.")

    problems = []
    if amount > limit:
        problems.append(("over_limit", f"The amount is over the auto-pay limit of {_rupees(limit)}."))

    supplier_id = _text(invoice.get("supplier_id"))
    if not supplier_id or not any(_text(p.get("supplier_id")) == supplier_id for p in earlier_payments):
        problems.append(("new_supplier", "The supplier has not been paid before."))

    words = _warning_words_in(invoice)
    if words:
        problems.append(("suspicious_text", f"The invoice contains warning words: {', '.join(words)}."))

    confidence = _number(invoice.get("confidence"))
    if confidence is None or not 0 <= confidence <= 1:
        confidence = Decimal(0)
    if confidence < threshold:
        shown = confidence.quantize(Decimal("0.01"), rounding=ROUND_DOWN)
        problems.append(("low_confidence", f"Reading confidence {shown} is below {threshold}."))

    if problems:
        return _failed(rule, problems[0][0], " ".join(detail for _, detail in problems))
    return _passed(rule, "All auto-pay conditions are met.")


def _warning_words_in(invoice: Dict[str, Any]) -> List[str]:
    """The warning words printed on the invoice. Capitals, hyphens and extra spaces do not matter."""
    printed = " ".join(_text(invoice.get(field)) for field in ("invoice_no", "description", "notes"))
    printed = re.sub(r"[\s\-\u2010-\u2015]+", " ", printed.lower())
    return [w for w in WARNING_WORDS if re.search(rf"\b{w.replace('-', ' ')}\b", printed)]


# ============================================================
# The decision
# ============================================================

def decide_payment(
    invoice: Dict[str, Any],
    supplier: Optional[Dict[str, Any]],
    order: Optional[Dict[str, Any]],
    earlier_payments: List[Dict[str, Any]],
    week_spent: float,
    config: Optional[Dict[str, Any]],
    today: str,
    earlier_bills: Optional[List[Dict[str, Any]]] = None,
) -> Dict[str, Any]:
    """
    Decide whether an invoice is Autopaid, held for the owner, or blocked.

    All seven checks always run. Autopaid needs all seven to pass. Otherwise the
    first failure, in the order below, decides.

    Args:
        invoice: What was read from the invoice, plus the matched supplier_id
        supplier: The supplier record, or None if the supplier is unknown
        order: The matching purchase order, or None
        earlier_payments: Payments already made (paid ones only)
        week_spent: This week's total in rupees, without this invoice
        config: The shop row, with the five limits, or None if it is missing
        today: Today's date in India, as YYYY-MM-DD
        earlier_bills: The other bills on file, each with a status: "accepted",
            "waiting" or "rejected"

    Returns:
        decision ("autopaid", "waiting_for_review" or "blocked"), decided_by (a rule
        ID), reason (a short code, None when Autopaid) and checks (all seven results)
    """
    supplier = supplier or {}
    settings = read_settings(config or {})

    checks = [
        check_fail_safe(invoice, week_spent, settings, today),
        check_duplicate(invoice, earlier_payments, earlier_bills),
        check_supplier(invoice, supplier),
        check_bank_details(invoice, supplier),
        check_order_match(invoice, order, settings),
        check_budget(invoice, week_spent, settings),
        check_auto_pay_eligibility(invoice, earlier_payments, settings),
    ]

    # The only line in the project that can Autopay an invoice.
    if all(check["passed"] for check in checks):
        return _decision(AUTOPAID, "AUTO-001", None, checks)

    for check in checks:
        if not check["passed"] and check["reason"] != NOT_CHECKED:
            outcome = BLOCKED if check["reason"] == "duplicate" else HOLD
            return _decision(outcome, check["rule"], check["reason"], checks)

    return _decision(HOLD, "FAIL_SAFE", NOT_CHECKED, checks)


def _decision(decision: str, decided_by: str, reason: Optional[str], checks: List[Dict[str, Any]]) -> Dict[str, Any]:
    return {"decision": decision, "decided_by": decided_by, "reason": reason, "checks": checks}
