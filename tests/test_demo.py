"""
Tests for the demo prototype: the screens, what leaves the server, the assistant and the demo kit.

All names, bank details and amounts here are invented. Nothing is sent to Gemini.
"""

import html
import json
import re
from datetime import datetime
from pathlib import Path

import pytest

from src.auth import hash_password
from src.explain import REASONS, RULE_TITLES, money
from tests.test_module2 import (  # the helpers, the stand-in for Gemini and three fixtures
    HOLD, PASSWORD, approve, bill, gemini, invoices, only_orders, owner, run_sql, sample_database,
    save_record, told, upload, upload_bill, visible_text)

PROJECT = Path(__file__).resolve().parent.parent
NEW_SUPPLIER = {"name": "Joshi Spices", "account_no": "FAKE0000088888", "ifsc": "TEST0001299", "upi_id": "joshi@okbank"}
NEW_ORDER = {"supplier_id": "SUP001", "item": "Sugar 50 kg", "qty": "2", "unit_price": "1200.50",
             "order_date": "2024-01-20", "due_date": "2024-01-30"}


@pytest.fixture
def password(owner):
    """A known password for the owner."""
    run_sql("UPDATE users SET password_hash = ?", (hash_password(PASSWORD),))
    return PASSWORD


def page(owner, address):
    reply = owner.get(address)
    assert reply.status_code == 200, f"{address} answered HTTP {reply.status_code}"
    return html.unescape(visible_text(reply.get_data(as_text=True)))


# ============================================================
# Part 1: the upload page and one bill
# ============================================================

def test_the_upload_page_needs_a_login_and_uses_the_one_upload_route(owner):
    from app import app
    assert app.test_client().get("/upload-invoice").status_code == 302
    source = owner.get("/upload-invoice").get_data(as_text=True)
    assert "fetch('/api/chat-upload-invoice'" in source
    assert 'href="/upload-invoice"' in owner.get("/invoices").get_data(as_text=True)


@pytest.mark.parametrize("address", ["/invoice/{}", "/invoice/{}/result"])
def test_a_paid_bill_shows_the_reading_seven_checks_order_and_test_id(owner, gemini, address):
    row = upload_bill(owner, gemini, language="hindi")
    text = page(owner, address.format(row["invoice_id"]))
    for words in ["Autopaid", "TEST-", "Sharma Traders", "T-100", "2024-01-17", "₹5,400", "Hindi", "95%",
                  "Matched Purchase Order", "PO-006", "All seven checks passed", *RULE_TITLES.values(), *RULE_TITLES]:
        assert words in text, words
    assert text.count("✓") == 7 and "✗" not in text


def test_a_wrong_amount_is_explained_in_one_sentence(owner, gemini):
    row = upload_bill(owner, gemini, "SUP002", amount=5400, invoice_date="2024-01-23")
    for address in ["/invoice/1", "/invoice/1/result", "/invoice/1/failed-checks", "/invoices", "/dashboard"]:
        assert "Order PO-017 is Rs 4,800. This bill is Rs 600 more." in page(owner, address), address
    assert row["decision"] == HOLD and "Waiting for you" in page(owner, "/invoice/1")


def test_the_upload_reply_has_the_same_view_and_no_bank_details(owner, gemini):
    reply = upload(owner, gemini, bill(account_no="FAKE0000099999"))
    data = reply.get_json()
    assert (data["bill"]["decision_label"], len(data["bill"]["checks"])) == ("Waiting for you", 7)
    assert data["matched_supplier"] == {"supplier_id": "SUP001", "name": "Sharma Traders"}
    for secret in ["FAKE0000099999", "FAKE0000012345", "TEST0001234", "sharma"]:
        assert secret not in reply.get_data(as_text=True).replace("Sharma Traders", ""), secret


def test_the_approve_box_lists_every_failed_check_before_the_password(owner, gemini):
    upload_bill(owner, gemini, "SUP002", amount=5400, invoice_date="2024-01-23", account_no="FAKE0000099999", confidence=0.5)
    text = page(owner, "/invoice/1/failed-checks")
    for rule in ["PAY-006", "PAY-003", "AUTO-001"]:
        assert rule in text
    assert text.count("✗") == 3 and "✓" not in text


def test_every_reason_word_of_the_engine_has_a_sentence():
    source = "".join((PROJECT / "src" / name).read_text(encoding="utf-8") for name in ("decide_payment.py", "payment_processor.py"))
    used = set(re.findall(r'_failed\(rule, "(\w+)"|problems\.append\(\("(\w+)"', source))
    words = {word for pair in used for word in pair if word} | {"not_checked", "payment_failed", "payment_mismatch"}
    assert words <= set(REASONS), words - set(REASONS)


@pytest.mark.parametrize("amount, written", [(125000, "₹1,25,000"), (99.5, "₹99.50"), (0, "₹0"), (None, "Not read"), (5400.0, "₹5,400")])
def test_amounts_are_written_the_indian_way(amount, written):
    assert money(amount) == written


# ============================================================
# Part 1: the lists and the dashboard
# ============================================================

@pytest.fixture
def one_of_each(owner, gemini, password):
    """Two paid (one by the owner), one waiting, one blocked and one rejected bill."""
    upload_bill(owner, gemini)  # Rs 5,400, Autopaid
    upload(owner, gemini, bill())  # a copy, Blocked
    upload_bill(owner, gemini, "SUP002", invoice_no="A-1", amount=2500, invoice_date="2024-01-15", confidence=0.5)
    assert approve(owner, 3).status_code == 200
    upload_bill(owner, gemini, "SUP003", invoice_no="A-2", amount=3500, invoice_date="2024-01-18", confidence=0.5)
    upload_bill(owner, gemini, "SUP004", invoice_no="A-3", amount=1100, invoice_date="2024-01-24", confidence=0.5)
    assert owner.post("/api/invoices/5/reject", json={"password": PASSWORD}).status_code == 200
    assert [row["decision"] for row in invoices()] == ["autopaid", "blocked", "autopaid", HOLD, "rejected"]


def test_the_tabs_count_the_bills(owner, one_of_each):
    text = page(owner, "/invoices")
    for tab in ["All (5)", "Paid (2)", "Waiting (1)", "Blocked (1)", "Rejected (1)"]:
        assert tab in text
    source = owner.get("/invoices").get_data(as_text=True)
    assert re.findall(r"openBox\('approve', (\d+)\)", source) == ["4"]  # only the waiting bill has buttons


def test_the_dashboard_shows_the_values_worked_out_by_hand(owner, one_of_each):
    """Paid 5,400 + 2,500. Waiting 3,500. Stopped: 5,400 blocked + 3,500 waiting + 1,100 rejected."""
    text = page(owner, "/dashboard")
    for words in ["Weekly budget: ₹60,000", "Paid: ₹7,900", "Waiting: ₹3,500", "Left: ₹48,600", "₹10,000",
                  "40%", "2 of 5 bills"]:
        assert words in text, words


def test_an_empty_dashboard_says_no_data_yet(owner):
    text = page(owner, "/dashboard")
    assert text.count("No data yet") == 3
    assert "%" not in text


# ============================================================
# Part 1: suppliers and orders
# ============================================================

def add_supplier(owner, **changes):
    return owner.post("/api/suppliers", json={**NEW_SUPPLIER, "password": PASSWORD, **changes})


def test_a_supplier_can_be_added_and_gets_the_next_number(owner, password):
    reply = add_supplier(owner)
    assert (reply.status_code, reply.get_json()["supplier_id"]) == (200, "SUP009")
    listed = next(s for s in owner.get("/api/suppliers").get_json()["suppliers"] if s["supplier_id"] == "SUP009")
    assert listed["name"] == "Joshi Spices" and "88888" not in json.dumps(listed)
    assert "Joshi Spices" in page(owner, "/audit")


@pytest.mark.parametrize("changes, status", [
    ({"name": "   "}, 400), ({"name": None}, 400), ({"name": "sharma traders "}, 400), ({"account_no": "12"}, 400),
    ({"account_no": "FAKE 1234"}, 400), ({"ifsc": "TEST1001234"}, 400), ({"ifsc": "TES0001234"}, 400),
    ({"upi_id": "nobank"}, 400), ({"password": ""}, 400), ({"password": "wrong"}, 401)])
def test_a_wrong_supplier_is_refused(owner, password, changes, status):
    before = run_sql("SELECT * FROM suppliers")
    reply = add_supplier(owner, **changes)
    assert (reply.status_code, bool(reply.get_json()["error"])) == (status, True)
    assert run_sql("SELECT * FROM suppliers") == before


def test_an_order_can_be_added_and_gets_the_next_number(owner):
    reply = owner.post("/api/orders", json=NEW_ORDER)
    assert (reply.status_code, reply.get_json()) == (200, {"success": True, "order_id": "PO-025", "total": 2401.0})
    assert run_sql("SELECT total FROM orders WHERE order_id = 'PO-025'") == [{"total": 2401.0}]


@pytest.mark.parametrize("changes", [
    {"supplier_id": "SUP999"}, {"supplier_id": ""}, {"item": "  "}, {"qty": "0"}, {"qty": "1.5"}, {"qty": "NaN"}, {"qty": None},
    {"unit_price": "-1"}, {"unit_price": "NaN"}, {"unit_price": "Infinity"}, {"unit_price": "0.0001"}, {"unit_price": "ten"},
    {"order_date": "soon"}, {"due_date": "2024-01-01"}])
def test_a_wrong_order_is_refused(owner, changes):
    before = run_sql("SELECT * FROM orders")
    for reply in [owner.post("/api/orders", json={**NEW_ORDER, **changes}), owner.put("/api/orders/PO-006", json={**NEW_ORDER, **changes})]:
        assert (reply.status_code, bool(reply.get_json()["error"])) == (400, True)
    assert run_sql("SELECT * FROM orders") == before
