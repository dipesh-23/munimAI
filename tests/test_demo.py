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


# ============================================================
# Part 2: what leaves the server
# ============================================================

ACCOUNT, UPI, IFSC = "FAKE0077665544", "hiddenperson@okbank", "ZZZZ0987654"
SCRIPT = "<img src=x onerror=alert(1)>"
PLACES = ["/dashboard", "/invoices", "/invoice/{0}", "/invoice/{0}/result", "/invoice/{0}/failed-checks", "/upload-invoice", "/chat",
          "/orders", "/suppliers", "/settings", "/audit", "/api/invoices", "/api/invoices/audit", "/api/audit-log",
          "/api/suppliers", "/api/suppliers/audit", "/api/orders", "/api/orders/PO-006/invoices", "/api/metrics/duplicates",
          "/api/settings", "/api/dashboard/export?format=csv", "/api/dashboard/export?format=excel", "/api/dashboard/export?format=pdf"]


def read_everything(owner, number):
    from tests.test_module2 import export_text
    texts = {}
    for place in PLACES:
        if "export" in place:
            texts[place] = export_text(owner, place.split("=")[1])
        else:
            reply = owner.get(place.format(number))
            assert reply.status_code == 200, place
            texts[place] = reply.get_data(as_text=True)
    return texts


def test_no_full_bank_detail_leaves_the_server(owner, gemini, caplog):
    caplog.set_level("DEBUG")
    run_sql("UPDATE suppliers SET account_no = ?, ifsc = ?, upi_id = ? WHERE supplier_id = 'SUP001'", (ACCOUNT, IFSC, UPI))
    upload_bill(owner, gemini)  # paid
    changed = {"account_no": "FAKE0099887766", "ifsc": "YYYY0123456", "upi_id": "otherperson@okbank"}
    reply = upload(owner, gemini, bill(invoice_no=f"7 {ACCOUNT}", supplier_name="Sharma Traders", **changed), name=f"{ACCOUNT}.png")
    texts = {**read_everything(owner, 2), "the upload reply": reply.get_data(as_text=True), "the log": caplog.text}
    on_file = [value for s in run_sql("SELECT * FROM suppliers") for value in (s["account_no"], s["ifsc"], s["upi_id"]) if value]
    leaks = [(place, secret[:4]) for place, text in texts.items() for secret in [*on_file, *changed.values(), "77665544"] if secret in text]
    assert leaks == []
    assert "XXXXXX5544" in texts["/invoice/{0}"] and "XXXXXX7766" in texts["/invoice/{0}"]


def test_data_goes_into_pages_as_text(owner, gemini, password):
    row = upload_bill(owner, gemini, supplier_name=SCRIPT, invoice_no=SCRIPT + "1")
    assert add_supplier(owner, name=SCRIPT).status_code == 200
    assert owner.post("/api/orders", json={**NEW_ORDER, "item": SCRIPT}).status_code == 200
    run_sql("UPDATE invoices SET matched_order_id = 'PO-025'")
    for place, text in read_everything(owner, row["invoice_id"]).items():
        if not place.startswith("/api"):
            assert SCRIPT not in text, place


def test_no_template_puts_stored_data_into_a_page_as_code():
    """innerHTML is used only for parts that the server wrote, or for a fixed text."""
    allowed = {"_approve_box.html": 1, "upload_invoice.html": 1, "chat.html": 1}
    found = {}
    for path in (PROJECT / "templates").glob("*.html"):
        text = path.read_text(encoding="utf-8")
        assert "|safe" not in text and "| safe" not in text, path.name
        if "innerHTML" in text and path.name != "invoice_result.html":  # this file is not used any more
            found[path.name] = text.count("innerHTML")
    assert found == allowed
    assert "invoice_result.html" not in (PROJECT / "app.py").read_text(encoding="utf-8")


@pytest.mark.parametrize("start", ["=", "+", "-", "@", " ="])
def test_a_name_is_never_a_formula_in_an_export(owner, start):
    import io
    import openpyxl
    save_record(supplier_name=start + "1+1", invoice_no=start + "2+2")
    text = owner.get("/api/dashboard/export?format=csv").get_data(as_text=True)
    if start != "@":  # a text with @ is masked like a UPI ID
        assert f"'{start}1+1" in text
    assert f",{start}1+1" not in text and f"\n{start}2+2" not in text
    book = openpyxl.load_workbook(io.BytesIO(owner.get("/api/dashboard/export?format=excel").data))
    cells = [c for sheet in book for row in sheet.iter_rows() for c in row if c.value is not None]
    assert not [c.value for c in cells if c.data_type == "f" or str(c.value).lstrip()[:1] in tuple("=+-@")]


def test_the_pdf_export_copes_with_signs_in_a_name(owner):
    save_record(supplier_name="<b>A & Sons", invoice_no="1<2")
    assert owner.get("/api/dashboard/export?format=pdf").status_code == 200


# ============================================================
# Part 2: what enters the server
# ============================================================

@pytest.mark.parametrize("address, field", [("/api/settings/budget", "weekly_budget"), ("/api/settings/autopay", "autopay_limit")])
def test_a_limit_changes_only_with_the_password_and_a_real_number(owner, password, address, field):
    before = run_sql("SELECT * FROM shop")
    for value in ["5000", "text", None, -1, True, [], 1e400]:
        assert owner.post(address, json={field: value, "password": password}).status_code == 400, value
    for body in ['{"%s": NaN, "password": "x"}' % field, "NaN", "[]", "not json", ""]:
        assert owner.post(address, data=body, content_type="application/json").status_code == 400, body
    assert owner.post(address, json={field: 5000}).status_code == 400
    assert owner.post(address, json={field: 5000, "password": "wrong"}).status_code == 401
    assert run_sql("SELECT * FROM shop") == before
    assert owner.post(address, json={field: 5000, "password": password}).status_code == 200
    assert run_sql(f"SELECT {field} FROM shop") == [{field: 5000}]


def test_a_file_over_ten_megabytes_is_refused_with_a_clear_message(owner, gemini):
    reply = upload(owner, gemini, bill(), content=b"x" * (10 * 1024 * 1024 + 1))
    assert (reply.status_code, "larger than 10 MB" in reply.get_json()["error"]) == (413, True)
    assert invoices() == [] and gemini.calls == []


def test_the_login_cookie_is_protected(owner, password):
    client = __import__("app").app.test_client()
    details = {"email": "meera@gupta-stores.test", "password": password}
    cookie = client.post("/api/login", json=details).headers["Set-Cookie"]
    assert "HttpOnly" in cookie and "SameSite=Lax" in cookie and "Secure" not in cookie
    assert "Secure" in client.post("/api/login", json=details, base_url="https://127.0.0.1").headers["Set-Cookie"]


def test_the_test_page_is_gone_and_debug_mode_is_off(owner):
    assert owner.get("/test-api").status_code == 404
    assert "debug=True" not in (PROJECT / "app.py").read_text(encoding="utf-8")


def test_broken_requests_never_crash_the_app(owner):
    from app import app
    addresses = [rule.rule.replace("<int:invoice_id>", "1").replace("<order_id>", "PO-006").replace("<supplier_id>", "SUP001")
                 for rule in app.url_map.iter_rules() if {"POST", "PUT"} & rule.methods and "logout" not in rule.rule]
    assert len(addresses) >= 10
    for address in addresses:
        for body in ["", "not json", "[]", "null", '{"message": 5, "password": 5, "email": [], "supplier_id": 7, "order_date": {}}']:
            for method in (owner.post, owner.put):
                status = method(address, data=body, content_type="application/json").status_code
                assert status in (400, 401, 404, 405, 415), (address, body, status)
