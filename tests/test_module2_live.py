"""
Module 2 live tests: three real Gemini calls, one for each sample bill (A8, S5).

A normal run skips them. Run only this file, never the whole suite, and only after
the owner of the key has agreed to the three calls. In Git Bash:

    RUN_LIVE=1 PYTHONUTF8=1 uv run --frozen pytest tests/test_module2_live.py -v -s -x

This file never imports app.py. Starting the app with a key makes extra calls, for
the policy search. Each test makes one try, and saves nothing in the database.
Because of -x, a failed call stops the run.
"""

import csv
import sys
from pathlib import Path

import pytest

from src.invoice_reader import read_invoice

pytestmark = pytest.mark.live

PROJECT = Path(__file__).resolve().parents[1]
BILLS = PROJECT / "tests" / "fixtures" / "invoices"


def read_once(file_name):
    """Read one sample bill with one real call, and print what was read."""
    assert "app" not in sys.modules, "app.py is loaded, so this is not a run of this file alone"
    result = read_invoice(str(BILLS / file_name), save_to_db=False, attempts=1)
    print(f"\n{file_name}: tokens {result['tokens_used']}, problem: {result['problem'] or 'none'}")
    assert result["data"], result["problem"]
    for field in ["supplier_name", "invoice_no", "invoice_date", "amount", "language", "confidence"]:
        print(f"  {field}: {result['data'][field]}")
    return result["data"]


def bank_details_match(data, supplier_id):
    """True or False only, so that no account number is printed."""
    with open(PROJECT / "data" / "suppliers.csv", encoding="utf-8") as suppliers:
        supplier = next(s for s in csv.DictReader(suppliers) if s["supplier_id"] == supplier_id)
    same = all(data[field] == supplier[field] for field in ["account_no", "ifsc", "upi_id"])
    print(f"  bank details match the supplier record: {same}")
    return same


def compare(data, expected):
    """Print each value next to the one on the bill. Reported as it is, not required to match."""
    for field, value in expected.items():
        print(f"  {field}: {'same' if data[field] == value else 'DIFFERENT'} (the bill says {value})")


def test_the_english_pdf_is_read_correctly():
    """S5"""
    data = read_once("english_pdf.pdf")
    same_bank_details = bank_details_match(data, "SUP001")
    assert data["supplier_name"] == "Sharma Traders"
    assert data["invoice_no"] == "ST/2024/0106"
    assert data["invoice_date"] == "2024-01-17"
    assert data["amount"] == 5400
    assert same_bank_details, "the bank details were not read correctly"


def test_the_hindi_bill_is_read():
    """The first evidence for Hindi. The result is reported as it is."""
    data = read_once("hindi_typed.jpg")
    bank_details_match(data, "SUP002")
    compare(data, {"supplier_name": "Patil Dairy", "invoice_no": "पीडी-104", "invoice_date": "2024-01-15",
                   "amount": 2500, "language": "hindi"})


def test_the_marathi_bill_is_read():
    """The first evidence for Marathi. The result is reported as it is."""
    data = read_once("marathi_simple.jpg")
    bank_details_match(data, "SUP004")
    compare(data, {"supplier_name": "Kumar Groceries", "invoice_no": "केजी-217", "invoice_date": "2024-01-24",
                   "amount": 1100, "language": "marathi"})
