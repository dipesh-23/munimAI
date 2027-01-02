"""
Module 3 tests: duplicates and the audit trail (Unit A), and the simulated payment (Unit B).

The labels A1 to B7 are the requirement numbers in requirements.md, S1 to S6 are the
success criteria, and N1 to N3 and "point 1" to "point 4" are the user's additions.
All names, bank details and amounts here are invented. Nothing is sent to Gemini.

New files, such as src/gateway.py, are imported inside the tests with part(). So each
test fails for its own reason while a file does not exist yet.
"""

import ast
import csv
import html
import importlib
import io
import json
import os
import re
import sqlite3
import subprocess
import sys
import threading
from datetime import datetime, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

import pytest

from src import order_matcher
from src.auth import create_session, hash_password
from src.db import get_connection, init_db, load_all_data, reset_db
from src.invoice_reader import save_invoice_to_db
from tests.test_module2 import (  # the helpers, the stand-in for Gemini and three fixtures
    HOLD, PASSWORD, PROJECT, StandInModel, approve, assert_copy_is_blocked, backups, bill, decision_of,
    export_text, gemini, invoices, only_orders, owner, run_sql, sample_database, save_record,
    saved_invoice, stored_files, told, upload, upload_bill, visible_text)

ACCEPTED = "autopaid"
OWNER = "meera@gupta-stores.test"
INDIA = ZoneInfo("Asia/Kolkata")
RAW_ERROR = "private detail 4417"


# ============================================================
# Helpers
# ============================================================

def part(name):
    """Import a part of the app that Module 3 adds."""
    try:
        return importlib.import_module(name)
    except ModuleNotFoundError as error:
        if error.name != name:
            raise
        pytest.fail(f"{name.replace('.', '/')}.py does not exist yet", pytrace=False)


def audit_rows(event=None):
    """The audit entries, oldest first."""
    if not run_sql("SELECT 1 FROM sqlite_master WHERE name = 'audit_log'"):
        pytest.fail("there is no audit_log table yet", pytrace=False)
    rows = run_sql("SELECT * FROM audit_log ORDER BY entry_id")
    return [row for row in rows if event in (None, row["event"])]


def payments_for(invoice_id):
    """The payment rows that belong to one bill."""
    return [p for p in run_sql("SELECT * FROM payments") if p.get("invoice_id") == invoice_id]


def watch_gateway(monkeypatch):
    """A list of the payments that the gateway really makes. The real pay() still does the work."""
    made = []
    try:
        gateway = importlib.import_module("src.gateway")
    except ModuleNotFoundError:
        return made  # the test then fails because no payment was made
    real = gateway.pay

    def pay(payee, amount, key):
        transaction_id = real(payee, amount, key)
        made.append({"payee": payee, "amount": amount, "key": key, "id": transaction_id})
        return transaction_id

    monkeypatch.setattr(gateway, "pay", pay)
    return made


def key_of(supplier_id="SUP001", **changes):
    """The payment key of a bill."""
    reading = bill(supplier_id, **changes)
    return part("src.payment_processor").payment_key(
        supplier_id, reading["invoice_no"], reading["invoice_date"], reading["amount"])


def set_password(password=PASSWORD):
    run_sql("UPDATE users SET password_hash = ?", (hash_password(password),))


def reject(owner, invoice_id, password=PASSWORD):
    set_password()
    return owner.post(f"/api/invoices/{invoice_id}/reject", json={"password": password})


def another_browser(owner):
    """The same owner, logged in with a session of its own."""
    conn = get_connection()
    try:
        session_id = create_session(conn, OWNER)
    finally:
        conn.close()
    client = owner.application.test_client()
    client.set_cookie("session_id", session_id)
    return client


def page_text(owner, address):
    """The words that a person sees on a page."""
    reply = owner.get(address)
    assert reply.status_code == 200, f"{address} answered HTTP {reply.status_code}"
    return html.unescape(visible_text(reply.get_data(as_text=True)))


def audit_log(owner):
    """What the Audit page gets, newest first."""
    return owner.get("/api/audit-log").get_json()["logs"]


def totals(owner):
    """This week's paid and held totals, read from the CSV export."""
    found = {}
    for row in csv.reader(io.StringIO(export_text(owner, "csv"))):
        if len(row) == 2:
            found.setdefault(row[0], row[1])
    return tuple(float(found[name].removeprefix("Rs ")) for name in ("Total Paid", "Flagged for Review"))


# A temporary database rule that makes saving fail. It works however the code is written.
NO_ENTRY_WITH_A_TEST_ID = f"""CREATE TRIGGER saving_fails BEFORE INSERT ON audit_log WHEN NEW.transaction_id IS NOT NULL
                              BEGIN SELECT RAISE(ABORT, '{RAW_ERROR}'); END"""
NO_ENTRY = f"""CREATE TRIGGER saving_fails BEFORE INSERT ON audit_log
               BEGIN SELECT RAISE(ABORT, '{RAW_ERROR}'); END"""


def break_saving(rule):
    audit_rows()  # says so if the table does not exist yet
    run_sql(rule)


def repair_saving():
    run_sql("DROP TRIGGER saving_fails")


def run_python(code):
    """
    Run code in a process of its own, as after a restart, and return what it printed.
    The Gemini key is emptied inside that process, before anything reads .env.
    """
    start = "import os; os.environ['GEMINI_API_KEY'] = ''\n"
    done = subprocess.run([sys.executable, "-c", start + code], cwd=PROJECT, capture_output=True, text=True,
                          encoding="utf-8", timeout=90, env={**os.environ, "PYTHONIOENCODING": "utf-8"})
    assert done.returncode == 0, done.stderr[-600:]
    return done.stdout.strip()


def restart_app():
    run_python("import app")


# ============================================================
# A1: what counts as the same bill
# ============================================================

@pytest.mark.parametrize("copy", ["KG-2024-0892", "kg/2024/0892 ", "KG 2024 0892"])
def test_a_number_written_differently_is_the_same_bill(owner, gemini, copy):
    """S1. The amount and the date differ, so only the number can give it away."""
    first = upload_bill(owner, gemini, "SUP004", invoice_no="KG/2024/0892", amount=9000, invoice_date="2024-01-16")
    assert decision_of(first) == (ACCEPTED, "AUTO-001", None)
    second = upload_bill(owner, gemini, "SUP004", invoice_no=copy, amount=1100, invoice_date="2024-01-24")
    assert decision_of(second) == ("blocked", "PAY-002", "duplicate")


def test_a_bill_from_the_payment_history_is_recognised_without_its_slashes(owner, gemini):
    """data/payments.csv holds ST/2023/0871."""
    row = upload_bill(owner, gemini, invoice_no="ST-2023-0871")
    assert decision_of(row) == ("blocked", "PAY-002", "duplicate")


def test_two_dairy_bills_on_consecutive_days_are_both_paid(owner, gemini):
    """S3"""
    only_orders("SUP002", ("PO-901", 2500, "2024-01-15"), ("PO-902", 2500, "2024-01-16"))
    for number, date, order in [("PD-1", "2024-01-15", "PO-901"), ("PD-2", "2024-01-16", "PO-902")]:
        row = upload_bill(owner, gemini, "SUP002", invoice_no=number, amount=2500, invoice_date=date)
        assert (row["decision"], row["matched_order_id"]) == (ACCEPTED, order)


def test_the_same_amount_and_date_is_a_duplicate_even_with_another_number(owner, gemini):
    upload_bill(owner, gemini, invoice_no="T-1")
    assert decision_of(upload_bill(owner, gemini, invoice_no="T-2")) == ("blocked", "PAY-002", "duplicate")


@pytest.mark.parametrize("name", ["Nobody We Know", "nobody we-know."])
def test_a_second_bill_from_the_same_unknown_supplier_is_blocked(owner, gemini, name):
    first = upload_bill(owner, gemini, supplier_name="Nobody We Know")
    assert decision_of(first) == (HOLD, "PAY-001", "unknown_supplier")
    assert decision_of(upload_bill(owner, gemini, supplier_name=name)) == ("blocked", "PAY-002", "duplicate")


def test_two_different_unknown_suppliers_are_not_mixed_up(owner, gemini):
    upload_bill(owner, gemini, supplier_name="Nobody We Know")
    row = upload_bill(owner, gemini, supplier_name="Somebody Else")
    assert decision_of(row) == (HOLD, "PAY-001", "unknown_supplier")


# ============================================================
# A2: a duplicate stays as a Blocked record
# ============================================================

def test_a_copy_of_a_paid_bill_stays_as_a_blocked_record(owner, gemini):
    first = upload_bill(owner, gemini)["invoice_id"]
    payments_before = run_sql("SELECT * FROM payments")
    reply = upload(owner, gemini, bill())
    assert_copy_is_blocked(reply, first, payments_before)
    assert f"#{first}" in reply.get_json()["message"]


def duplicate_log():
    return run_sql("SELECT * FROM duplicate_detections")


def test_the_duplicate_log_gets_one_row(owner, gemini):
    """P5"""
    upload_bill(owner, gemini)
    upload(owner, gemini, bill())
    assert [(r["duplicate_invoice_id"], r["original_invoice_id"], r["supplier_id"], r["amount"])
            for r in duplicate_log()] == [(2, 1, "SUP001", 5400)]
    assert owner.get("/api/metrics/duplicates").get_json()["total_count"] == 1


def test_the_duplicate_log_works_for_an_unknown_supplier(owner, gemini):
    """P5"""
    for _ in range(2):
        upload(owner, gemini, bill(supplier_name="Nobody We Know"))
    assert [(r["duplicate_invoice_id"], r["original_invoice_id"], r["supplier_id"])
            for r in duplicate_log()] == [(2, 1, None)]


def test_the_duplicate_log_works_when_the_earlier_bill_has_no_number(owner, gemini):
    """P5"""
    save_record(decision=ACCEPTED, invoice_no=None)
    upload(owner, gemini, bill())
    assert [(r["original_invoice_id"], r["original_invoice_no"]) for r in duplicate_log()] == [(1, None)]


def test_the_dashboard_does_not_count_a_duplicate_twice(owner):
    """The page added the duplicate log to the Blocked bills. Now it uses only the Blocked bills."""
    page = owner.get("/dashboard").get_data(as_text=True)
    assert "total_amount_blocked" not in page


# ============================================================
# A3: a bill without a number
# ============================================================

def test_a_bill_without_a_number_is_paid_once_and_its_numbered_copy_is_blocked(owner, gemini, monkeypatch):
    """P3"""
    made = watch_gateway(monkeypatch)
    row = upload_bill(owner, gemini, invoice_no=None)
    assert decision_of(row) == (HOLD, "FAIL_SAFE", "missing_data")
    assert approve(owner, row["invoice_id"]).status_code == 200
    assert len(payments_for(row["invoice_id"])) == 1
    assert decision_of(upload_bill(owner, gemini)) == ("blocked", "PAY-002", "duplicate")
    assert len(made) == 1


def test_a_second_copy_without_a_number_cannot_be_approved(owner, gemini):
    """P3. The supplier has no order here, so only the same-bill check can refuse it."""
    only_orders("SUP001")
    first, second = [upload_bill(owner, gemini, invoice_no=None) for _ in range(2)]
    assert decision_of(second) == (HOLD, "FAIL_SAFE", "missing_data")
    assert approve(owner, first["invoice_id"]).status_code == 200
    reply = approve(owner, second["invoice_id"])
    assert reply.status_code == 400, told(reply)
    assert f"#{first['invoice_id']}" in reply.get_json()["error"]
    assert saved_invoice(second["invoice_id"]) == second


def test_a_bill_with_no_number_and_no_date_cannot_be_approved(owner, gemini):
    """P3"""
    row = upload_bill(owner, gemini, invoice_no=None, invoice_date=None)
    reply = approve(owner, row["invoice_id"])
    assert reply.status_code == 400, told(reply)
    assert saved_invoice(row["invoice_id"]) == row


# ============================================================
# A4: Reject never deletes
# ============================================================

def test_reject_keeps_the_bill_and_its_file(owner, gemini):
    row = upload_bill(owner, gemini, confidence=0.5)
    reply = reject(owner, row["invoice_id"])
    assert reply.status_code == 200, told(reply)
    assert saved_invoice(row["invoice_id"])["decision"] == "rejected"
    assert stored_files() == [row["file_name"]]


def test_the_old_address_that_deleted_a_bill_is_gone(owner):
    invoice_id = save_record()
    set_password()
    reply = owner.delete(f"/api/invoices/{invoice_id}/discard", json={"password": PASSWORD})
    assert reply.status_code in (404, 405), told(reply)
    assert len(invoices()) == 1


@pytest.mark.parametrize("password, status", [("wrong-password", 401), ("", 400)])
def test_reject_needs_the_password(owner, password, status):
    invoice_id = save_record()
    before = saved_invoice(invoice_id)
    assert reject(owner, invoice_id, password).status_code == status
    assert saved_invoice(invoice_id) == before


@pytest.mark.parametrize("decision", [ACCEPTED, "blocked", "rejected"])
def test_a_bill_that_is_not_waiting_cannot_be_rejected(owner, decision):
    invoice_id = save_record(decision=decision)
    before = saved_invoice(invoice_id)
    assert reject(owner, invoice_id).status_code == 400
    assert saved_invoice(invoice_id) == before


def test_a_rejected_bill_that_comes_back_is_held_and_can_be_approved(owner, gemini):
    first = upload_bill(owner, gemini, invoice_no="T-100", confidence=0.5)
    assert reject(owner, first["invoice_id"]).status_code == 200
    again = upload_bill(owner, gemini, invoice_no="t/100")
    assert decision_of(again) == (HOLD, "PAY-002", "rejected_before")
    assert approve(owner, again["invoice_id"]).status_code == 200
    assert len(payments_for(again["invoice_id"])) == 1
    assert payments_for(first["invoice_id"]) == []


@pytest.mark.parametrize("field", ["invoice_no", "invoice_date", "amount"])
def test_a_rejected_bill_that_could_not_be_read_does_not_count(owner, gemini, field):
    save_record(decision="rejected", **{field: None})
    assert decision_of(upload_bill(owner, gemini)) == (ACCEPTED, "AUTO-001", None)


def test_the_invoices_page_names_blocked_and_rejected_bills(owner):
    save_record(decision="blocked", invoice_no="T-1")
    save_record(decision="rejected", invoice_no="T-2")
    save_record(invoice_no="T-3")
    page = page_text(owner, "/invoices")
    assert "BLOCKED" in page and "REJECTED" in page and "Processing" not in page
    assert "Reject" in page and "Discard" not in page


# ============================================================
# A5: two requests at the same moment (S2, N3, P4)
# ============================================================

class OwnAnswers(StandInModel):
    """The stand-in for Gemini, with one answer for each request. A reading can be made slow."""

    def __init__(self):
        self.mine = threading.local()
        self.started, self.go_on = threading.Event(), threading.Event()
        super().__init__()

    @property
    def answer(self):
        return self.mine.answer

    @answer.setter
    def answer(self, reading):
        self.mine.answer = reading

    def generate_content(self, *args, **options):
        if '"SLOW"' in self.answer:
            self.started.set()
            assert self.go_on.wait(30), "nobody let the slow reading go on"
        return super().generate_content(*args, **options)


@pytest.fixture
def readers(gemini, monkeypatch):
    model = OwnAnswers()
    monkeypatch.setattr("src.gemini_client.genai.GenerativeModel", model)
    return model


class MeetingPoint:
    """
    Stops each request just after a check, until the other one has passed the same check.
    In the new code the second request is still waiting for the database lock, so nobody
    waits here longer than one second.
    """

    def __init__(self):
        self.barrier = None
        self.arrived = 0

    def after(self, check):
        def checked(*args, **options):
            answer = check(*args, **options)
            if self.barrier:
                self.arrived += 1
                try:
                    self.barrier.wait(timeout=1)
                except threading.BrokenBarrierError:
                    pass
            return answer
        return checked


@pytest.fixture
def meeting_point(monkeypatch):
    point = MeetingPoint()
    for name in ("check_duplicate_invoice", "closed_order_ids"):
        if hasattr(order_matcher, name):
            monkeypatch.setattr(order_matcher, name, point.after(getattr(order_matcher, name)))
    return point


def at_the_same_moment(point, *requests):
    """Send the requests together and return their answers."""
    answers, problems = [None] * len(requests), []

    def send(number, request):
        try:
            answers[number] = request()
        except BaseException as problem:
            problems.append(problem)

    point.barrier = threading.Barrier(len(requests))
    threads = [threading.Thread(target=send, args=pair) for pair in enumerate(requests)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(40)
    point.barrier = None
    assert not any(thread.is_alive() for thread in threads), "a request never finished"
    if problems:
        raise problems[0]
    assert point.arrived, "no request stopped at the meeting point, so this test proves nothing"
    return answers


def assert_one_accepted(made):
    accepted = [row["invoice_id"] for row in invoices() if row["decision"] == ACCEPTED]
    assert len(accepted) == 1, f"{len(accepted)} bills were accepted, not one"
    assert len(made) == 1 and len(payments_for(accepted[0])) == 1


def test_the_same_bill_uploaded_twice_at_the_same_moment(owner, readers, meeting_point, monkeypatch):
    """S2"""
    made, first, second = watch_gateway(monkeypatch), another_browser(owner), another_browser(owner)
    at_the_same_moment(meeting_point,
                       lambda: upload(first, readers, bill()),
                       lambda: upload(second, readers, bill()))
    assert_one_accepted(made)
    assert sorted(row["decision"] for row in invoices()) == [ACCEPTED, "blocked"]


def test_two_bills_for_one_order_at_the_same_moment(owner, readers, meeting_point, monkeypatch):
    """P4"""
    made, first, second = watch_gateway(monkeypatch), another_browser(owner), another_browser(owner)
    at_the_same_moment(meeting_point,
                       lambda: upload(first, readers, bill(invoice_no="T-1")),
                       lambda: upload(second, readers, bill(invoice_no="T-2", invoice_date="2024-01-25")))
    assert_one_accepted(made)
    assert sorted(row["reason"] or "" for row in invoices()) == ["", "already_billed"]


def test_two_approvals_for_one_order_at_the_same_moment(owner, readers, meeting_point, monkeypatch):
    """P4"""
    made, first, second = watch_gateway(monkeypatch), another_browser(owner), another_browser(owner)
    one = upload_bill(owner, readers, invoice_no="T-1", confidence=0.5)["invoice_id"]
    two = upload_bill(owner, readers, invoice_no="T-2", invoice_date="2024-01-25", confidence=0.5)["invoice_id"]
    set_password()
    replies = at_the_same_moment(
        meeting_point,
        lambda: first.post(f"/api/invoices/{one}/confirm-flagged", json={"password": PASSWORD}),
        lambda: second.post(f"/api/invoices/{two}/confirm-flagged", json={"password": PASSWORD}))
    assert_one_accepted(made)
    assert sorted(reply.status_code for reply in replies) == [200, 400]


@pytest.mark.parametrize("first, second, order_id", [
    ({"invoice_no": "KG/1"}, {"invoice_no": "kg-1 ", "amount": 700, "invoice_date": "2024-01-20"}, None),
    ({"invoice_no": "T-1"}, {"invoice_no": "T-2"}, None),
    ({"invoice_no": "T-1"}, {"invoice_no": "T-2", "invoice_date": "2024-01-25"}, "PO-006"),
], ids=["same number", "same date and amount", "same order"])
def test_the_database_itself_refuses_a_second_accepted_bill(owner, first, second, order_id):
    """Straight into the database, past the app."""
    for changes in (first, second):
        save_record(**changes, decision="blocked")
    accept = "UPDATE invoices SET decision = 'autopaid', matched_order_id = ? WHERE invoice_id = ?"
    run_sql(accept, (order_id, 1))
    with pytest.raises(sqlite3.IntegrityError):
        run_sql(accept, (order_id, 2))


def test_nothing_waits_while_a_slow_reading_is_running(owner, readers, tmp_path):
    """Point 1"""
    held = upload_bill(owner, readers, "SUP003", invoice_no="S-1", amount=4000, invoice_date="2024-01-16", confidence=0.5)
    browser = another_browser(owner)
    slow = threading.Thread(target=upload, args=(browser, readers, bill(invoice_no="SLOW", invoice_date="2024-01-25")))
    slow.start()
    try:
        assert readers.started.wait(10), "the slow reading never started"
        conn = sqlite3.connect(tmp_path / "shop.db", timeout=0)
        try:
            conn.execute("BEGIN IMMEDIATE")  # fails at once if anyone holds the lock
            conn.rollback()
        finally:
            conn.close()
        assert upload(owner, readers, bill(invoice_no="FAST")).get_json()["decision"] == ACCEPTED
        assert approve(owner, held["invoice_id"]).status_code == 200
        assert readers.go_on.is_set() is False and slow.is_alive()
    finally:
        readers.go_on.set()
        slow.join(30)


# ============================================================
# A6: every important action leaves one audit entry
# ============================================================

def nothing(owner, gemini):
    pass


def one_waiting_bill(owner, gemini):
    upload_bill(owner, gemini, confidence=0.5)


def one_paid_bill(owner, gemini):
    upload_bill(owner, gemini)


def log_in(owner, email=OWNER, password=PASSWORD):
    set_password()
    return owner.post("/api/login", json={"email": email, "password": password})


def edit_supplier(owner, password=PASSWORD, **changes):
    set_password()
    return owner.post("/api/suppliers", json={
        "supplier_id": "SUP001", "name": "Sharma Traders", "account_no": "FAKE0000012345", "ifsc": "TEST0001234",
        "upi_id": "sharma@okbank", "password": password, **changes})


def view_details(owner, password=PASSWORD):
    set_password()
    return owner.post("/api/suppliers/SUP001/details", json={"password": password})


def order(**changes):
    return {"supplier_id": "SUP001", "item": "Test item", "qty": 2, "unit_price": 100, "order_date": "2024-01-15",
            "due_date": "2024-01-20", **changes}


# name: (event, what comes first, the action, what the entry must say)
ACTIONS = {
    "login": ("login", nothing, lambda o, g: log_in(o), {"actor": OWNER}),
    "failed login": ("login_failed", nothing, lambda o, g: log_in(o, password="wrong-password"), {"actor": OWNER}),
    "logout": ("logout", nothing, lambda o, g: o.post("/api/logout"), {"actor": OWNER}),
    "upload": ("upload", nothing, one_waiting_bill, {"actor": OWNER, "invoice_id": 1}),
    "extraction": ("extraction", nothing, one_waiting_bill, {"invoice_id": 1, "invoice_no": "T-100", "amount": 5400}),
    "decision": ("decision", nothing, one_waiting_bill,
                 {"actor": "MunimAI", "invoice_id": 1, "decision": HOLD, "rule": "AUTO-001", "reason": "low_confidence"}),
    "duplicate": ("duplicate", one_paid_bill, lambda o, g: upload(o, g, bill()),
                  {"invoice_id": 2, "earlier_invoice_id": 1, "decision": "blocked", "rule": "PAY-002"}),
    "approval": ("approval", one_waiting_bill, lambda o, g: approve(o, 1),
                 {"actor": OWNER, "invoice_id": 1, "order_id": "PO-006", "amount": 5400}),
    "rejection": ("rejection", one_waiting_bill, lambda o, g: reject(o, 1), {"actor": OWNER, "invoice_id": 1}),
    "supplier changed": ("supplier_change", nothing, lambda o, g: edit_supplier(o, account_no="FAKE0000077777"),
                         {"actor": OWNER, "supplier_id": "SUP001", "field": "account_no", "new_value": "XXXXXX7777"}),
    "supplier added": ("supplier_change", nothing, lambda o, g: edit_supplier(o, supplier_id="SUP900", name="New Shop"),
                       {"actor": OWNER, "supplier_id": "SUP900", "field": "created"}),
    "bank details": ("bank_details_viewed", nothing, lambda o, g: view_details(o), {"actor": OWNER, "supplier_id": "SUP001"}),
    "order added": ("order_change", nothing, lambda o, g: o.post("/api/orders", json=order(order_id="PO-900")),
                    {"actor": OWNER, "order_id": "PO-900", "supplier_id": "SUP001", "amount": 200}),
    "order changed": ("order_change", nothing, lambda o, g: o.put("/api/orders/PO-006", json=order()),
                      {"actor": OWNER, "order_id": "PO-006", "amount": 200, "earlier_amount": 5400}),
    "budget": ("settings_change", nothing, lambda o, g: o.post("/api/settings/budget", json={"weekly_budget": 70000, "password": "demo123"}),
               {"actor": OWNER, "field": "weekly_budget", "amount": 70000, "earlier_amount": 60000}),
    "auto-pay limit": ("settings_change", nothing, lambda o, g: o.post("/api/settings/autopay", json={"autopay_limit": 9000, "password": "demo123"}),
                       {"actor": OWNER, "field": "autopay_limit", "amount": 9000, "earlier_amount": 10000}),
}


@pytest.mark.parametrize("name", ACTIONS)
def test_every_important_action_is_on_the_audit_page(owner, gemini, name):
    event, before, act, expected = ACTIONS[name]
    reader = another_browser(owner)
    before(owner, gemini)
    act(owner, gemini)
    entries = audit_rows(event)
    assert len(entries) == 1, f"{len(entries)} entries, not one"
    assert {field: entries[0][field] for field in expected} == expected
    assert event in [entry["event"] for entry in audit_log(reader)]
    assert event.replace("_", " ").capitalize() in page_text(reader, "/audit")


@pytest.mark.parametrize("action", [
    lambda o: approve(o, 1, "wrong-password"), lambda o: reject(o, 1, "wrong-password"),
    lambda o: edit_supplier(o, "wrong-password"), lambda o: view_details(o, "wrong-password"),
], ids=["approve", "reject", "change a supplier", "see bank details"])
def test_a_wrong_password_is_logged(owner, action):
    save_record()
    assert action(owner).status_code == 401
    assert [entry["actor"] for entry in audit_rows("password_refused")] == [OWNER]


@pytest.mark.parametrize("change", [
    "UPDATE audit_log SET actor = 'somebody else'",
    "DELETE FROM audit_log",
    "INSERT OR REPLACE INTO audit_log (entry_id, at, event) SELECT entry_id, at, 'logout' FROM audit_log",
], ids=["UPDATE", "DELETE", "INSERT OR REPLACE"])
def test_an_audit_entry_cannot_be_changed_or_deleted(owner, change):
    """S5"""
    log_in(owner)
    before = audit_rows()
    assert before
    with pytest.raises(sqlite3.IntegrityError):
        run_sql(change)
    assert audit_rows() == before


TABLES = ["shop", "suppliers", "orders", "invoices", "payments", "sessions"]


@pytest.mark.parametrize("name", ["login", "approval", "rejection", "supplier changed", "supplier added", "order added",
                                  "order changed", "budget", "auto-pay limit"])
def test_a_change_is_undone_if_its_audit_entry_cannot_be_saved(owner, gemini, name):
    _, before, act, _ = ACTIONS[name]
    before(owner, gemini)
    break_saving(NO_ENTRY)
    saved = {table: run_sql(f"SELECT * FROM {table}") for table in TABLES}
    assert act(owner, gemini).status_code >= 500
    assert {table: run_sql(f"SELECT * FROM {table}") for table in TABLES} == saved


def test_bank_details_are_not_shown_if_the_view_cannot_be_logged(owner):
    break_saving(NO_ENTRY)
    reply = view_details(owner)
    assert reply.status_code >= 500
    assert "FAKE0000012345" not in reply.get_data(as_text=True)


# ============================================================
# A7: no secret in the audit trail, and nothing of our own is masked
# ============================================================

SECRETS = {
    "account number": "998877665544332",
    "UPI ID": "secretperson@okbank",
    "UPI ID without @": "oddupi4417",
    "IFSC": "ZZZZ0987654",
    "password": "my-Secret-pass",
    "wrong password": "not-my-Secret-pass",
    "free text": "freetextmark",
    "printed supplier name": "MarkedNameTraders",
}


def test_no_secret_reaches_the_audit_trail(owner, gemini):
    """P1. Every action once, with marked values."""
    account, upi, odd_upi, ifsc, password, wrong, words, name = SECRETS.values()
    bank = {"account_no": account, "upi_id": upi, "ifsc": ifsc, "notes": words}
    set_password(password)

    def ask(address, method="post", **values):
        return getattr(owner, method)(address, json=values)

    ask("/api/login", email=OWNER, password=password)
    ask("/api/login", email=OWNER, password=wrong)
    ask("/api/login", email=password, password=password)  # typed in the wrong field
    upload(owner, gemini, bill(supplier_name=name, **bank))
    upload(owner, gemini, bill(invoice_no="9988 7766 5544 332", **bank))  # the account number, read as the invoice number
    upload(owner, gemini, bill(invoice_no=f"7 {upi}", invoice_date="2024-01-25", **bank))
    ask("/api/invoices/2/confirm-flagged", password=wrong)
    ask("/api/invoices/2/confirm-flagged", password=password)
    ask("/api/invoices/3/reject", password=password)
    upload(owner, gemini, bill(invoice_no="998877665544332", **bank))
    supplier = {"supplier_id": "SUP001", "name": "Sharma Traders", "account_no": account, "ifsc": ifsc}
    ask("/api/suppliers", upi_id=upi, password=password, **supplier)
    ask("/api/suppliers", upi_id=odd_upi, password=password, **supplier)
    ask("/api/suppliers", upi_id=upi, password=password, **supplier)
    ask("/api/suppliers/SUP001/details", password=password)
    ask("/api/orders", **order(order_id="PO-900", item=words))
    ask("/api/settings/budget", weekly_budget=70000, password=password)

    rows = audit_rows()
    assert {"login", "login_failed", "upload", "extraction", "decision", "duplicate", "password_refused", "approval",
            "rejection", "supplier_change", "bank_details_viewed", "order_change",
            "settings_change"} <= {row["event"] for row in rows}
    places = {"the table": json.dumps(rows, ensure_ascii=False), "the page": page_text(owner, "/audit")}
    leaks = [(secret, place) for place, text in places.items() for secret, value in SECRETS.items()
             if value in text or value in re.sub(r"\s", "", text)]
    assert leaks == []


def test_a_failed_login_saves_the_email_only_if_it_belongs_to_a_user(owner):
    log_in(owner, email="typed-by-mistake", password="x")
    assert [entry["actor"] for entry in audit_rows("login_failed")] == [None]


@pytest.mark.parametrize("extra", ["notes", "password", "supplier_name", "account_no", "details"])
def test_a_field_that_is_not_on_the_list_is_an_error(owner, extra):
    conn = get_connection()
    try:
        with pytest.raises(TypeError):
            part("src.audit").record(conn, "login", **{extra: "anything"})
    finally:
        conn.close()


@pytest.mark.parametrize("event, values", [
    ("something_else", {}),
    ("decision", {"reason": "Please pay to 998877665544332"}),
    ("decision", {"transaction_id": "PAY-0001"}),
], ids=["unknown event", "free text as the reason", "not a TEST- ID"])
def test_an_impossible_value_is_refused(owner, event, values):
    conn = get_connection()
    try:
        with pytest.raises(ValueError):
            part("src.audit").record(conn, event, **values)
    finally:
        conn.close()


def test_our_own_names_and_numbers_can_be_read_in_full(owner):
    """Change 2. Each of these has enough digits, or an @, to look like bank details."""
    ours = {"actor": OWNER, "invoice_id": 123456789012, "earlier_invoice_id": 210987654321,
            "supplier_id": "SUP-000998877665", "order_id": "PO-2026-0000012345", "transaction_id": "TEST-123456789012"}
    conn = get_connection()
    try:
        part("src.audit").record(conn, "decision", decision=ACCEPTED, rule="AUTO-001", **ours)
        conn.commit()
    finally:
        conn.close()
    shown = audit_log(owner)[0]
    assert {field: shown[field] for field in ours} == ours
    page = page_text(owner, "/audit")
    assert [field for field, value in ours.items() if str(value) not in page] == []


def test_a_real_upi_id_in_an_invoice_number_is_masked_next_to_a_readable_email(owner, gemini):
    """Change 2, through a real upload"""
    upload_bill(owner, gemini, invoice_no="T-5 sharma@okbank")
    saved = json.dumps(audit_rows())
    page = page_text(owner, "/audit")
    transaction_id = saved_invoice(1)["transaction_id"]
    for text in (saved, page):
        assert "sharma@okbank" not in text
        assert "sh***@okbank" in text
        for ours in (OWNER, "PO-006", str(transaction_id)):
            assert ours in text


@pytest.mark.parametrize("text, masked", [
    ("ST/2024/0106", "ST/2024/0106"), ("KG-2024-0892", "KG-2024-0892"), ("एसटी-104", "एसटी-104"),
    ("998877665544332", "XXXXXX4332"), ("9988 7766 5544 332", "XXXXXX4332"), ("sharma@okbank", "sh***@okbank"),
])
def test_only_what_looks_like_bank_details_is_masked(text, masked):
    assert part("src.masking").mask_text(text) == masked


def test_the_mask_functions_never_show_a_whole_value():
    masking = part("src.masking")
    assert masking.mask_upi("noatsign") == "****"
    assert masking.mask_account("1234") == "****"
    assert masking.mask_ifsc("TEST0001234") not in ("TEST0001234", "") and "TEST" not in masking.mask_ifsc("TEST0001234")


# ============================================================
# A8: the Audit page
# ============================================================

def test_a_paid_bill_and_its_copy_are_on_the_audit_page(owner, gemini):
    upload_bill(owner, gemini)
    upload(owner, gemini, bill())
    assert [entry["event"] for entry in audit_log(owner)] == [
        "duplicate", "extraction", "upload", "decision", "extraction", "upload"]  # the newest first
    transaction_id = saved_invoice(1)["transaction_id"]
    assert transaction_id and transaction_id in page_text(owner, "/audit")


def test_the_audit_page_shows_india_time(owner):
    audit_rows()
    run_sql("INSERT INTO audit_log (at, event) VALUES ('2024-01-14T20:30:00', 'login')")
    assert audit_log(owner)[0]["at"] == "2024-01-15 02:00:00"
    assert "2024-01-15 02:00:00" in page_text(owner, "/audit")


def test_the_audit_page_shows_a_value_as_text(owner):
    audit_rows()
    run_sql("""INSERT INTO audit_log (at, event, field, new_value)
               VALUES ('2024-01-14T20:30:00', 'supplier_change', 'name', '<script>alert(4417)</script>')""")
    page = owner.get("/audit").get_data(as_text=True)
    assert "<script>alert(4417)" not in page
    assert "<script>alert(4417)</script>" in html.unescape(page)


# ============================================================
# B1: the gateway
# ============================================================

def test_the_gateway_gives_a_test_id_and_refuses_a_used_key(owner, tmp_path):
    gateway = part("src.gateway")
    first = gateway.pay("SUP001", 5400, "key-1")
    assert re.fullmatch(r"TEST-[0-9A-Z]{8,}", first)
    with pytest.raises(gateway.KeyAlreadyUsed):
        gateway.pay("SUP001", 5400, "key-1")
    assert gateway.pay("SUP001", 5400, "key-2") != first
    found = gateway.find("key-1")
    assert (found["transaction_id"], found["payee"], found["amount"]) == (first, "SUP001", 5400)
    assert (tmp_path / "shop.gateway.db").exists()


def test_a_used_key_is_refused_after_a_restart(owner):
    part("src.gateway").pay("SUP001", 5400, "key-1")
    said = run_python("from src import gateway\n"
                      "try:\n    gateway.pay('SUP001', 5400, 'key-1'); print('PAID AGAIN')\n"
                      "except gateway.KeyAlreadyUsed:\n    print('REFUSED')")
    assert said == "REFUSED"


def test_the_gateway_can_be_told_to_fail(owner, monkeypatch):
    gateway = part("src.gateway")
    monkeypatch.setattr(gateway, "fail_payments", True)
    with pytest.raises(gateway.GatewayError):
        gateway.pay("SUP001", 5400, "key-1")
    assert gateway.find("key-1") is None
    monkeypatch.setattr(gateway, "fail_payments", False)
    assert gateway.pay("SUP001", 5400, "key-1").startswith("TEST-")


def test_looking_at_a_page_creates_no_gateway_file(owner, tmp_path):
    save_record()
    assert owner.get("/dashboard").status_code == 200
    assert part("src.gateway").find("key-1") is None
    assert not (tmp_path / "shop.gateway.db").exists()


def test_the_gateway_imports_nothing_that_can_reach_a_network():
    part("src.gateway")
    tree = ast.parse((PROJECT / "src" / "gateway.py").read_text(encoding="utf-8"))
    names = {alias.name for node in ast.walk(tree) if isinstance(node, ast.Import) for alias in node.names}
    names |= {node.module for node in ast.walk(tree) if isinstance(node, ast.ImportFrom)}
    assert names <= {"sqlite3", "uuid", "datetime", "pathlib", "contextlib", "typing", "decimal", "src.db"}


# ============================================================
# B2: one bill, one payment, one entry
# ============================================================

def assert_paid_once(invoice_id, made, event):
    """S4"""
    row, rows = saved_invoice(invoice_id), payments_for(invoice_id)
    assert len(rows) == 1, f"{len(rows)} payment rows for the bill, not one"
    payment = rows[0]
    assert (payment["supplier_id"], payment["amount"], payment["source"], payment["status"]) == (
        "SUP001", 5400, "gateway", "paid")
    assert row["decision"] == ACCEPTED and row["payment_status"] == "completed"
    assert [(m["payee"], m["amount"], m["id"]) for m in made] == [("SUP001", 5400, row["transaction_id"])]
    assert row["transaction_id"].startswith("TEST-") and row["transaction_id"] == payment["transaction_id"]
    assert row["paid_at"] and row["paid_at"] == payment["paid_at"]
    entries = [entry for entry in audit_rows() if entry["transaction_id"]]
    assert [(e["event"], e["invoice_id"], e["decision"], e["transaction_id"]) for e in entries] == [
        (event, invoice_id, ACCEPTED, row["transaction_id"])]


def test_an_autopaid_bill_makes_one_payment(owner, gemini, monkeypatch):
    """S4"""
    made = watch_gateway(monkeypatch)
    row = upload_bill(owner, gemini)
    assert decision_of(row) == (ACCEPTED, "AUTO-001", None)
    assert_paid_once(row["invoice_id"], made, "decision")


def test_an_approved_bill_makes_one_payment(owner, gemini, monkeypatch):
    made = watch_gateway(monkeypatch)
    row = upload_bill(owner, gemini, confidence=0.5)
    assert made == []
    assert approve(owner, row["invoice_id"]).status_code == 200
    assert_paid_once(row["invoice_id"], made, "approval")
    assert approve(owner, row["invoice_id"]).status_code == 400
    assert_paid_once(row["invoice_id"], made, "approval")


@pytest.mark.parametrize("supplier_id, changes, prepare", [
    ("SUP001", {"invoice_date": "2999-01-01"}, None),
    ("SUP001", {"invoice_no": "ST/2023/0871"}, None),
    ("SUP001", {"supplier_name": "Nobody We Know"}, None),
    ("SUP001", {"account_no": "FAKE0000077777"}, None),
    ("SUP001", {"amount": 7000}, None),
    ("SUP001", {}, "UPDATE shop SET weekly_budget = 1"),
    ("SUP001", {"amount": 12000}, None),
    ("SUP001", {"confidence": 0.5}, None),
    ("SUP007", {"amount": 2400}, None),
], ids=["future date", "duplicate", "unknown supplier", "bank details", "wrong amount", "budget", "limit",
        "confidence", "new supplier"])
def test_a_failed_check_makes_no_payment(owner, gemini, monkeypatch, tmp_path, supplier_id, changes, prepare):
    if prepare:
        run_sql(prepare)
    payments_before, made = run_sql("SELECT * FROM payments"), watch_gateway(monkeypatch)
    row = upload_bill(owner, gemini, supplier_id, **changes)
    assert row["decision"] in (HOLD, "blocked")
    assert (row["transaction_id"], row["paid_at"], row["payment_status"]) == (None, None, None)
    assert made == [] and run_sql("SELECT * FROM payments") == payments_before
    assert not (tmp_path / "shop.gateway.db").exists()


def test_a_bill_that_the_database_refuses_is_not_paid(owner, gemini, monkeypatch):
    """The rows are written before the gateway is asked."""
    part("src.gateway")
    made = watch_gateway(monkeypatch)
    run_sql(f"CREATE TRIGGER refuse BEFORE INSERT ON payments BEGIN SELECT RAISE(ABORT, '{RAW_ERROR}'); END")
    reply = upload(owner, gemini, bill())
    assert reply.status_code == 200, told(reply)
    assert RAW_ERROR not in reply.get_data(as_text=True)
    assert made == []
    row = saved_invoice(1)
    assert (row["decision"], row["reason"]) == (HOLD, "not_checked")


# ============================================================
# B3: the gateway fails
# ============================================================

def assert_not_paid(invoice_id):
    row = saved_invoice(invoice_id)
    assert (row["decision"], row["reason"]) == (HOLD, "payment_failed")
    assert (row["transaction_id"], row["paid_at"], row["payment_status"]) == (None, None, None)
    assert payments_for(invoice_id) == []
    assert [entry for entry in audit_rows() if entry["transaction_id"] or entry["decision"] == ACCEPTED] == []
    assert [entry["invoice_id"] for entry in audit_rows("payment_failed")] == [invoice_id]
    conn = get_connection()
    try:
        assert order_matcher.closed_order_ids(conn) == set()
    finally:
        conn.close()


def test_a_failed_payment_during_an_upload_holds_the_bill(owner, gemini, monkeypatch):
    """S4"""
    gateway = part("src.gateway")
    monkeypatch.setattr(gateway, "fail_payments", True)
    reply = upload(owner, gemini, bill())
    assert reply.status_code == 200 and "payment" in reply.get_json()["message"].lower()
    assert_not_paid(1)
    monkeypatch.setattr(gateway, "fail_payments", False)
    assert approve(owner, 1).status_code == 200
    assert len(payments_for(1)) == 1


def test_a_failed_payment_during_an_approval_keeps_the_bill_waiting(owner, gemini, monkeypatch):
    gateway = part("src.gateway")
    upload_bill(owner, gemini, confidence=0.5)
    monkeypatch.setattr(gateway, "fail_payments", True)
    assert approve(owner, 1).status_code == 502
    assert_not_paid(1)
    monkeypatch.setattr(gateway, "fail_payments", False)
    assert approve(owner, 1).status_code == 200
    assert len(payments_for(1)) == 1


# ============================================================
# B4: paid, but not saved (N2)
# ============================================================

def paid_but_not_saved(owner, gemini, monkeypatch):
    """A clean bill that the gateway paid while saving failed. Saving works again afterwards."""
    part("src.gateway")
    made = watch_gateway(monkeypatch)
    break_saving(NO_ENTRY_WITH_A_TEST_ID)
    reply = upload(owner, gemini, bill())
    repair_saving()
    assert reply.status_code == 200 and RAW_ERROR not in reply.get_data(as_text=True)
    row = saved_invoice(1)
    assert len(made) == 1
    assert (row["decision"], row["reason"]) == (HOLD, "not_checked")
    assert (row["transaction_id"], row["paid_at"], payments_for(1)) == (None, None, [])
    return made


def assert_finished_once(made):
    """The bill has the gateway's first ID and time, and that key was never paid again."""
    paid, row, rows = made[0], saved_invoice(1), payments_for(1)
    assert (row["decision"], row["payment_status"], row["transaction_id"]) == (ACCEPTED, "completed", paid["id"])
    assert [(p["transaction_id"], p["paid_at"], p["source"]) for p in rows] == [(paid["id"], row["paid_at"], "gateway")]
    assert row["paid_at"] == part("src.gateway").find(paid["key"])["paid_at"]
    assert [m["key"] for m in made].count(paid["key"]) == 1
    assert [(e["invoice_id"], e["transaction_id"]) for e in audit_rows("payment_recovered")] == [(1, paid["id"])]


def approve_it(owner, gemini):
    assert approve(owner, 1).status_code == 200


def upload_its_copy(owner, gemini):
    assert decision_of(upload_bill(owner, gemini)) == ("blocked", "PAY-002", "duplicate")


def upload_another_bill_for_the_order(owner, gemini):
    row = upload_bill(owner, gemini, invoice_no="T-200", invoice_date="2024-01-25")
    assert decision_of(row) == (HOLD, "PAY-003", "already_billed")


def reject_it(owner, gemini):
    assert reject(owner, 1).status_code == 400


def restart(owner, gemini):
    restart_app()


@pytest.mark.parametrize("next_step", [approve_it, upload_its_copy, upload_another_bill_for_the_order, reject_it, restart])
def test_the_next_step_finishes_the_payment_and_never_repeats_it(owner, gemini, monkeypatch, next_step):
    made = paid_but_not_saved(owner, gemini, monkeypatch)
    next_step(owner, gemini)
    assert_finished_once(made)
    assert len(made) == 1


def test_an_approval_that_was_not_saved_is_finished_by_the_next_one(owner, gemini, monkeypatch):
    part("src.gateway")
    made = watch_gateway(monkeypatch)
    row = upload_bill(owner, gemini, confidence=0.5)
    break_saving(NO_ENTRY_WITH_A_TEST_ID)
    reply = approve(owner, 1)
    repair_saving()
    assert reply.status_code == 500 and RAW_ERROR not in reply.get_data(as_text=True)
    assert saved_invoice(1) == row and payments_for(1) == [] and len(made) == 1
    assert approve(owner, 1).status_code == 200
    assert_finished_once(made)
    assert len(made) == 1


def test_no_other_bill_is_decided_until_the_old_payment_is_saved(owner, gemini, monkeypatch):
    made = paid_but_not_saved(owner, gemini, monkeypatch)
    waiting = save_record("SUP003", invoice_no="S-1", amount=4000, invoice_date="2024-01-16")
    break_saving(NO_ENTRY_WITH_A_TEST_ID)
    other = upload_bill(owner, gemini, "SUP003", invoice_no="S-2", amount=3500, invoice_date="2024-01-20")
    assert (other["decision"], other["reason"]) == (HOLD, "not_checked")
    assert approve(owner, waiting).status_code == 500
    assert saved_invoice(waiting)["decision"] == HOLD and len(made) == 1
    repair_saving()
    assert approve(owner, waiting).status_code == 200
    assert_finished_once(made)
    assert len(made) == 2 and len(payments_for(waiting)) == 1


def test_a_bill_without_a_decision_waits_for_the_owner_after_a_restart(owner):
    """The app stopped after the reading and before the decision."""
    invoice_id = save_invoice_to_db("bill.png", bill(), tokens_used=0)
    run_sql("UPDATE invoices SET supplier_id = 'SUP001', owner_confirmed = 1")
    restart_app()
    row = saved_invoice(invoice_id)
    assert (row["decision"], row["reason"]) == (HOLD, "not_checked")
    assert payments_for(invoice_id) == []


def test_a_bill_whose_saving_failed_still_closes_its_order(owner, gemini, monkeypatch):
    """Found while reading the code: such a bill lost its order, so a second bill for it could be paid."""
    made = watch_gateway(monkeypatch)
    run_sql(f"CREATE TRIGGER refuse BEFORE INSERT ON payments BEGIN SELECT RAISE(ABORT, '{RAW_ERROR}'); END")
    upload(owner, gemini, bill())
    run_sql("DROP TRIGGER refuse")
    assert saved_invoice(1)["reason"] == "not_checked"
    assert approve(owner, 1).status_code == 200
    second = upload_bill(owner, gemini, invoice_no="T-300", invoice_date="2024-01-25")
    assert decision_of(second) == (HOLD, "PAY-003", "already_billed")
    assert len(made) == 1


def test_a_paid_bill_is_not_accepted_if_its_order_is_billed_already(owner, gemini, monkeypatch):
    """After an older database was restored, the gateway knows a payment that this database does not."""
    part("src.gateway").pay("SUP001", 5400, key_of(invoice_no="T-400", invoice_date="2024-01-26"))
    made = watch_gateway(monkeypatch)
    upload_bill(owner, gemini)  # accepted, so PO-006 is closed
    row = upload_bill(owner, gemini, invoice_no="T-400", invoice_date="2024-01-26")
    assert decision_of(row) == (HOLD, "PAY-003", "already_billed")
    refusal = approve(owner, row["invoice_id"])
    assert refusal.status_code == 400 and "PO-006" in refusal.get_json()["error"]
    assert len(made) == 1


# ============================================================
# Point 2: the gateway paid another amount
# ============================================================

def test_a_bill_that_was_paid_with_another_amount_cannot_be_approved(owner, gemini, monkeypatch):
    part("src.gateway").pay("SUP001", 5000, key_of())
    made = watch_gateway(monkeypatch)
    reply = upload(owner, gemini, bill())  # Rs 5,400, and clean in every other way
    row = saved_invoice(1)
    assert (row["decision"], row["reason"]) == (HOLD, "payment_mismatch")
    refusal = approve(owner, 1)
    assert refusal.status_code == 400
    assert saved_invoice(1) == row and payments_for(1) == [] and made == []
    places = {"the upload": reply.get_json()["message"], "the refusal": refusal.get_json()["error"],
              "the bill's page": page_text(owner, "/invoice/1"), "the list": page_text(owner, "/invoices")}
    assert [place for place, text in places.items() if "Rs 5,000.00" not in text or "Rs 5,400.00" not in text] == []
    assert totals(owner) == (0, 0)
    assert [(e["amount"], e["earlier_amount"]) for e in audit_rows("payment_mismatch")] == [(5400, 5000)]


def test_a_clearer_copy_with_the_paid_amount_gets_the_first_payment(owner, gemini, monkeypatch):
    first_id = part("src.gateway").pay("SUP001", 5000, key_of())
    made = watch_gateway(monkeypatch)
    upload(owner, gemini, bill())
    assert reject(owner, 1).status_code == 200
    copy = upload_bill(owner, gemini, amount=5000)
    assert (copy["decision"], copy["transaction_id"]) == (ACCEPTED, first_id)
    assert [p["transaction_id"] for p in payments_for(copy["invoice_id"])] == [first_id]
    assert made == []


# ============================================================
# B5: the week's total (P2, N1)
# ============================================================

BIG = 55000


def close_order(order_id, *invoice_ids):
    for invoice_id in invoice_ids:
        run_sql("UPDATE invoices SET matched_order_id = ? WHERE invoice_id = ?", (order_id, invoice_id))


def big_with_no_amount():
    return save_record(amount=None)


def big_from_an_unknown_supplier():
    return save_record(None, supplier_name="Nobody We Know", amount=BIG)


def big_with_no_number_and_no_date():
    return save_record(invoice_no=None, invoice_date=None, amount=BIG)


def big_for_a_closed_order():
    accepted = save_record(decision=ACCEPTED, invoice_no="T-1", amount=13000, invoice_date="2024-01-21")
    invoice_id = save_record(invoice_no="T-2", amount=BIG)
    close_order("PO-014", accepted, invoice_id)
    return invoice_id


def big_and_already_on_file():
    save_record(decision=ACCEPTED, invoice_no="T-1", amount=BIG)
    return save_record(invoice_no=None, amount=BIG)


def big_and_paid_with_another_amount():
    part("src.gateway").pay("SUP001", 100, key_of(invoice_no="T-1"))
    return save_record(invoice_no="T-1", amount=BIG)


@pytest.mark.parametrize("refused_bill", [
    big_with_no_amount, big_from_an_unknown_supplier, big_with_no_number_and_no_date, big_for_a_closed_order,
    big_and_already_on_file, big_and_paid_with_another_amount])
def test_a_bill_that_cannot_be_approved_does_not_use_the_budget(owner, gemini, refused_bill):
    """N1. Approving it and counting it use the same check. A Rs 55,000 bill would leave room for only Rs 5,000."""
    invoice_id = refused_bill()
    before = saved_invoice(invoice_id)
    assert approve(owner, invoice_id).status_code == 400
    assert saved_invoice(invoice_id)["decision"] == before["decision"] == HOLD
    assert totals(owner) == (0, 0)
    clean = upload_bill(owner, gemini, "SUP004", invoice_no="K-1", amount=9000, invoice_date="2024-01-16")
    assert decision_of(clean) == (ACCEPTED, "AUTO-001", None)


def test_a_waiting_bill_with_no_order_uses_the_budget_if_it_can_be_approved(owner, gemini):
    """N1"""
    save_record(amount=BIG, invoice_no="T-1")
    assert totals(owner) == (0, BIG)
    clean = upload_bill(owner, gemini, invoice_no="T-2")
    assert decision_of(clean) == (HOLD, "PAY-004", "over_budget")


def test_a_bill_counts_once_before_and_once_after_its_approval(owner, gemini):
    """P2"""
    row = upload_bill(owner, gemini, confidence=0.5)
    assert totals(owner) == (0, 5400)
    assert approve(owner, row["invoice_id"]).status_code == 200
    assert totals(owner) == (5400, 0)


@pytest.mark.parametrize("budget, decision", [(12400, ACCEPTED), (12399.99, HOLD)])
def test_the_engine_the_dashboard_and_the_exports_use_the_same_total(owner, gemini, budget, decision):
    """P2. Rs 5,400 paid and Rs 3,000 waiting. The other three bills must not count."""
    upload_bill(owner, gemini)
    save_record("SUP003", invoice_no="S-1", amount=3000)
    upload(owner, gemini, bill())  # a copy: Blocked
    save_record(invoice_no="T-8", amount=20000, decision="rejected")
    save_record(None, supplier_name="Nobody We Know", amount=20000)

    assert totals(owner) == (5400, 3000)
    page = page_text(owner, "/dashboard")
    assert "Paid: ₹5,400" in page and "Waiting: ₹3,000" in page
    for kind in ("excel", "pdf"):
        assert "Rs 5400.00" in export_text(owner, kind) and "Rs 3000.00" in export_text(owner, kind)

    run_sql("UPDATE shop SET weekly_budget = ?", (budget,))
    row = upload_bill(owner, gemini, "SUP003", invoice_no="S-2", amount=4000, invoice_date="2024-01-16")
    assert row["decision"] == decision


# ============================================================
# B6: the week starts on Monday at 00:00 in India
# ============================================================

@pytest.mark.parametrize("day, hour, minute, counts", [
    (-1, 23, 59, False), (0, 0, 0, True), (0, 2, 0, True), (6, 23, 59, True), (7, 0, 0, False),
], ids=["Sunday 23:59", "Monday 00:00", "Monday 02:00", "last Sunday 23:59", "next Monday 00:00"])
def test_the_week_starts_on_monday_in_india(owner, day, hour, minute, counts):
    """S6. The time is saved in UTC, five and a half hours earlier."""
    now = datetime.now(INDIA)
    monday = (now - timedelta(days=now.weekday())).replace(hour=0, minute=0, second=0, microsecond=0)
    paid_at = (monday + timedelta(days=day, hours=hour, minutes=minute)).astimezone(timezone.utc)
    saved = paid_at.replace(tzinfo=None).isoformat()
    save_record(decision=ACCEPTED)
    run_sql("UPDATE invoices SET payment_status = 'completed', paid_at = ?, decided_at = ?", (saved, saved))
    run_sql("""INSERT INTO payments (supplier_id, invoice_no, amount, invoice_date, paid_at, status)
               VALUES ('SUP001', 'T-100', 5400, '2024-01-17', ?, 'paid')""", (saved,))
    assert totals(owner)[0] == (5400 if counts else 0)


# ============================================================
# B7: foreign keys, and an older database
# ============================================================

def test_foreign_keys_are_on(owner):
    assert run_sql("PRAGMA foreign_keys") == [{"foreign_keys": 1}]


def test_an_order_for_an_unknown_supplier_is_refused(owner):
    before = run_sql("SELECT * FROM orders")
    new = owner.post("/api/orders", json=order(order_id="PO-900", supplier_id="SUP999"))
    changed = owner.put("/api/orders/PO-006", json=order(supplier_id="SUP999"))
    assert (new.status_code, changed.status_code) == (400, 400)
    assert run_sql("SELECT * FROM orders") == before


# The tables of a Module 2 database, commit a9dcb46
MODULE_2_TABLES = """
CREATE TABLE shop (shop_name TEXT, owner_name TEXT, weekly_budget REAL, autopay_limit REAL, tolerance_pct REAL,
    tolerance_abs REAL, confidence_threshold REAL);
CREATE TABLE users (email TEXT PRIMARY KEY, password_hash TEXT NOT NULL, name TEXT NOT NULL, language TEXT NOT NULL);
CREATE TABLE suppliers (supplier_id TEXT PRIMARY KEY, name TEXT NOT NULL, account_no TEXT NOT NULL, ifsc TEXT NOT NULL,
    upi_id TEXT, status TEXT DEFAULT 'active');
CREATE TABLE orders (order_id TEXT PRIMARY KEY, supplier_id TEXT NOT NULL, item TEXT NOT NULL, qty INTEGER NOT NULL,
    unit_price REAL NOT NULL, total REAL NOT NULL, order_date TEXT NOT NULL, due_date TEXT NOT NULL,
    FOREIGN KEY (supplier_id) REFERENCES suppliers(supplier_id));
CREATE TABLE invoices (invoice_id INTEGER PRIMARY KEY AUTOINCREMENT, file_name TEXT NOT NULL, uploaded_at TEXT NOT NULL,
    language TEXT, format TEXT, supplier_id TEXT, supplier_name TEXT, invoice_no TEXT, invoice_date TEXT, amount REAL,
    account_no TEXT, ifsc TEXT, upi_id TEXT, confidence REAL, notes TEXT, owner_confirmed INTEGER DEFAULT 0,
    confirmed_at TEXT, decision TEXT, decided_by TEXT, reason TEXT, checks TEXT, decided_at TEXT, matched_supplier_id TEXT,
    matched_order_id TEXT, payment_status TEXT, paid_at TEXT, transaction_id TEXT, owner_decision TEXT, owner_decided_at TEXT,
    FOREIGN KEY (supplier_id) REFERENCES suppliers(supplier_id),
    FOREIGN KEY (matched_supplier_id) REFERENCES suppliers(supplier_id),
    FOREIGN KEY (matched_order_id) REFERENCES orders(order_id));
CREATE TABLE payments (payment_id INTEGER PRIMARY KEY AUTOINCREMENT, supplier_id TEXT NOT NULL, invoice_no TEXT NOT NULL,
    amount REAL NOT NULL, invoice_date TEXT NOT NULL, paid_at TEXT NOT NULL, status TEXT NOT NULL,
    FOREIGN KEY (supplier_id) REFERENCES suppliers(supplier_id));
CREATE TABLE supplier_changes (id INTEGER PRIMARY KEY AUTOINCREMENT, changed_at TEXT NOT NULL, supplier_id TEXT NOT NULL,
    field TEXT NOT NULL, old_masked TEXT NOT NULL, new_masked TEXT NOT NULL, changed_by TEXT NOT NULL);
CREATE TABLE sessions (session_id TEXT PRIMARY KEY, email TEXT NOT NULL, created_at TEXT NOT NULL, expires_at TEXT NOT NULL,
    FOREIGN KEY (email) REFERENCES users(email));
CREATE TABLE duplicate_detections (id INTEGER PRIMARY KEY AUTOINCREMENT, detected_at TEXT NOT NULL,
    duplicate_invoice_id INTEGER NOT NULL, duplicate_invoice_no TEXT NOT NULL, original_invoice_id INTEGER,
    original_invoice_no TEXT, supplier_id TEXT NOT NULL, supplier_name TEXT, amount REAL NOT NULL, match_reason TEXT NOT NULL,
    FOREIGN KEY (duplicate_invoice_id) REFERENCES invoices(invoice_id),
    FOREIGN KEY (original_invoice_id) REFERENCES invoices(invoice_id),
    FOREIGN KEY (supplier_id) REFERENCES suppliers(supplier_id));
CREATE TABLE invoice_audit_log (id INTEGER PRIMARY KEY AUTOINCREMENT, invoice_id INTEGER NOT NULL, invoice_no TEXT,
    action TEXT NOT NULL, performed_by TEXT NOT NULL, timestamp TEXT NOT NULL, details TEXT);
"""


def change_old(path, sql, values=()):
    """Change the older database directly, without the app's own connection."""
    conn = sqlite3.connect(path)
    try:
        number = conn.execute(sql, values).lastrowid
        conn.commit()
        return number
    finally:
        conn.close()


@pytest.fixture
def old_database(tmp_path, monkeypatch):
    """A Module 2 database with the sample data and no invoices."""
    path = tmp_path / "old.db"
    monkeypatch.setenv("MUNIMAI_DB_PATH", str(path))
    conn = sqlite3.connect(path)
    try:
        conn.executescript(MODULE_2_TABLES)
        for table in ("shop", "users", "suppliers", "orders", "payments"):
            with open(PROJECT / "data" / f"{table}.csv", encoding="utf-8") as data:
                rows = list(csv.DictReader(data))
            conn.executemany(f"INSERT INTO {table} ({', '.join(rows[0])}) VALUES ({', '.join('?' * len(rows[0]))})",
                             [tuple(row.values()) for row in rows])
        conn.commit()
    finally:
        conn.close()
    return path


def old_bill(path, **changes):
    values = {"file_name": "old.png", "uploaded_at": "2026-12-28T05:00:00", "supplier_id": "SUP001",
              "supplier_name": "Sharma Traders", "invoice_no": "T-1", "invoice_date": "2024-01-17", "amount": 5400,
              "owner_confirmed": 1, "decision": ACCEPTED, "decided_by": "AUTO-001", "decided_at": "2026-12-28T05:00:10",
              **changes}
    return change_old(path, f"INSERT INTO invoices ({', '.join(values)}) VALUES ({', '.join('?' * len(values))})",
                      tuple(values.values()))


def imported():
    return [p for p in run_sql("SELECT * FROM payments") if p.get("source") == "imported"]


def test_an_upgrade_adds_payment_rows_and_lists_the_bills_that_cannot_have_one(old_database, tmp_path, monkeypatch):
    """Point 3"""
    good = old_bill(old_database, matched_order_id="PO-006")
    skipped = [
        old_bill(old_database, invoice_no="T-2", invoice_date="2024-01-18", supplier_id=None),
        old_bill(old_database, invoice_no="T-3", invoice_date="2024-01-19", supplier_id="SUP999"),
        old_bill(old_database, invoice_no="T-4", invoice_date="2024-01-20", amount=None),
        old_bill(old_database, invoice_no=None, invoice_date=None, amount=700),
    ]
    before, history = invoices(), run_sql("SELECT * FROM payments")

    init_db()
    load_all_data()

    assert invoices() == before  # no bill was changed
    assert [(p["invoice_id"], p["supplier_id"], p["invoice_no"], p["amount"], p["paid_at"], p["transaction_id"])
            for p in imported()] == [(good, "SUP001", "T-1", 5400, "2026-12-28T05:00:10", None)]
    assert len(run_sql("SELECT * FROM payments")) == len(history) + 1
    assert [e["invoice_id"] for e in audit_rows("import_skipped")] == skipped
    assert len({e["reason"] for e in audit_rows("import_skipped")} - {None}) == 3  # supplier, amount, number and date
    assert [e["invoice_id"] for e in audit_rows("payment_imported")] == [good]
    assert not [e for e in audit_rows() if e["transaction_id"]]

    everything = {table: run_sql(f"SELECT * FROM {table}") for table in ("invoices", "payments", "audit_log")}
    init_db()  # a second start changes nothing
    load_all_data()
    assert {table: run_sql(f"SELECT * FROM {table}") for table in everything} == everything
    assert len(backups(tmp_path)) == 1

    monkeypatch.setenv("MUNIMAI_DB_PATH", str(backups(tmp_path)[0]))
    assert invoices() == before and run_sql("SELECT * FROM payments") == history  # the copy is the old database


def test_the_app_starts_after_an_upgrade(old_database):
    """Point 3"""
    old_bill(old_database, supplier_id=None, amount=None)
    restart_app()
    assert len(audit_rows("import_skipped")) == 1


def test_the_payment_history_is_still_loaded_after_an_upgrade(old_database):
    """A Module 1 database has no history. An imported row must not stop it from loading."""
    change_old(old_database, "DELETE FROM payments")
    old_bill(old_database)
    init_db()
    load_all_data()
    assert len(imported()) == 1
    assert len(run_sql("SELECT * FROM payments")) == 1 + 9  # data/payments.csv has nine rows


def test_the_later_of_two_waiting_copies_becomes_blocked(old_database):
    first = old_bill(old_database, decision=HOLD, reason="low_confidence")
    second = old_bill(old_database, decision=HOLD, reason="low_confidence", invoice_no="t 1", invoice_date="2024-01-20",
                      amount=700)
    before = saved_invoice(first)
    init_db()
    assert saved_invoice(first) == before
    assert decision_of(saved_invoice(second)) == ("blocked", "PAY-002", "duplicate")
    assert [(e["invoice_id"], e["earlier_invoice_id"]) for e in audit_rows("duplicate")] == [(second, first)]
    assert imported() == []


@pytest.mark.parametrize("first, second", [
    ({"invoice_no": "KG/1"}, {"invoice_no": "kg-1", "invoice_date": "2024-01-20", "amount": 700}),
    ({"invoice_no": "T-1"}, {"invoice_no": "T-2"}),
    ({"matched_order_id": "PO-006"}, {"invoice_no": "T-2", "invoice_date": "2024-01-25", "matched_order_id": "PO-006"}),
], ids=["same number", "same date and amount", "same order"])
def test_the_app_stops_if_two_accepted_bills_break_a_rule(old_database, tmp_path, first, second):
    for changes in (first, second):
        old_bill(old_database, **changes)
    before = old_database.read_bytes()
    with pytest.raises(RuntimeError) as stopped:
        init_db()
    assert "#1" in str(stopped.value) and "#2" in str(stopped.value)
    assert old_database.read_bytes() == before
    assert backups(tmp_path) == []


def test_old_audit_entries_are_copied_and_masked(old_database):
    add_action = """INSERT INTO invoice_audit_log (invoice_id, invoice_no, action, performed_by, timestamp, details)
                    VALUES (?, ?, ?, ?, '2026-12-28T05:00:10', '{"supplier": "MarkedNameTraders"}')"""
    change_old(old_database, add_action, (1, "998877665544332", "approve", OWNER))
    change_old(old_database, add_action, (2, "T-2", "discard", OWNER))
    add_change = """INSERT INTO supplier_changes (changed_at, supplier_id, field, old_masked, new_masked, changed_by)
                    VALUES ('2026-12-28T05:00:10', 'SUP001', ?, ?, ?, ?)"""
    change_old(old_database, add_change, ("upi_id", "sh***@okbank", "XX@oddupi4417", OWNER))  # today's fault
    change_old(old_database, add_change, ("ifsc", "TEST0001234", "ZZZZ0987654", OWNER))
    old_tables = {table: run_sql(f"SELECT * FROM {table}") for table in ("invoice_audit_log", "supplier_changes")}

    init_db()

    rows = audit_rows()
    assert sorted(row["event"] for row in rows) == ["approval", "rejection", "supplier_change", "supplier_change"]
    assert {(row["actor"], row["at"]) for row in rows} == {(OWNER, "2026-12-28T05:00:10")}
    saved = json.dumps(rows)
    assert [s for s in ("998877665544332", "MarkedNameTraders", "oddupi4417", "ZZZZ0987654", "TEST0001234") if s in saved] == []
    assert {table: run_sql(f"SELECT * FROM {table}") for table in old_tables} == old_tables


# ============================================================
# Point 4: the files next to the database
# ============================================================

def test_starting_with_an_empty_shop_also_removes_the_gateway_file(owner, tmp_path):
    part("src.gateway").pay("SUP001", 5400, "key-1")
    assert (tmp_path / "shop.gateway.db").exists()
    reset_db()
    assert not (tmp_path / "shop.gateway.db").exists()
    assert part("src.gateway").find("key-1") is None


@pytest.mark.parametrize("name", ["munimai.gateway.db", "munimai.db-journal", "munimai.gateway.db-journal",
                                  "munimai.db-wal", "munimai.db-shm"])
def test_git_ignores_the_database_files(name):
    """Change 1. A helper file can hold old copies of rows, with full account numbers."""
    assert subprocess.run(["git", "check-ignore", "-q", name], cwd=PROJECT).returncode == 0
