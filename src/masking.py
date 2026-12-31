"""
Hiding bank details. This is the only place that decides how a masked value looks.

A masked value shows enough to recognise it, and never the whole value.
"""

import re
from typing import Optional

HIDDEN = "****"

# What bank details look like inside a longer text, such as an invoice number
_UPI_ID = re.compile(r"\S*\s*@\s*\S*")
_IFSC = re.compile(r"\b[A-Za-z]{4}0[A-Za-z0-9]{6}\b")
_ACCOUNT = re.compile(r"[A-Za-z]*\d(?:[\s\-]?\d){8,}")  # nine digits or more, also written with spaces


def mask_account(account_no: Optional[str]) -> str:
    """The last four digits of an account number: XXXXXX2345."""
    digits = re.sub(r"[\s\-]+", "", account_no or "")
    return HIDDEN if len(digits) <= 4 else "XXXXXX" + digits[-4:]


def mask_ifsc(ifsc: Optional[str]) -> str:
    """The last four characters of a branch code: XXXXXXX1234."""
    code = re.sub(r"\s+", "", ifsc or "")
    return HIDDEN if len(code) <= 4 else "XXXXXXX" + code[-4:]


def mask_upi(upi_id: Optional[str]) -> str:
    """The first two letters and the bank of a UPI ID: sh***@okbank."""
    if not upi_id:
        return ""
    parts = re.sub(r"\s+", "", upi_id).split("@")
    if len(parts) != 2 or not all(parts):
        return HIDDEN  # not a normal UPI ID, so nothing in it is safe to show
    return parts[0][:2] + "***@" + parts[1]


def mask_text(text: Optional[str]) -> Optional[str]:
    """Mask everything in a text that looks like a UPI ID, a branch code or an account number."""
    if text is None:
        return None
    text = _UPI_ID.sub(lambda found: mask_upi(found.group()), str(text))
    text = _IFSC.sub(lambda found: mask_ifsc(found.group()), text)
    return _ACCOUNT.sub(lambda found: mask_account(found.group()), text)
