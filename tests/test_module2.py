"""
Module 2 tests: invoice reading (Unit A) and order matching (Unit B).

The labels A1 to B8 are the requirement numbers in requirements.md, and S1 to S5
are the success criteria. All names, bank details and amounts here are invented.

A stand-in takes the place of Gemini at the last step before the network. So each
upload runs the real route, reader, matcher and engine, and nothing is sent.
The three live tests are in tests/test_module2_live.py.
"""

import ast
import csv
import inspect
import io
import json
import logging
import os
import re
import shutil
from datetime import datetime
from pathlib import Path

import pytest
from google.api_core import exceptions as google_errors
from PIL import Image

from src import order_matcher, payment_processor
from src.agent import answer
from src.auth import create_session, hash_password
from src.dashboard import log_line, weekly_summary
from src.db import get_connection, init_db, load_all_data
from src.gemini_client import call_gemini, call_gemini_vision
from src.invoice_reader import save_invoice_to_db
from tests.fake_gemini import FakeResponse

PROJECT = Path(__file__).resolve().parents[1]
BILLS = PROJECT / "tests" / "fixtures" / "invoices"
HOLD = "waiting_for_review"
PASSWORD = "invented-password"
MODEL = "gemini-3.5-flash-lite"

UNREACHABLE = "The AI reader could not be reached."
BAD_FILE = "The file could not be opened."
BAD_ANSWER = "The AI reader's answer could not be used."

with open(PROJECT / "data" / "orders.csv", encoding="utf-8") as orders_file:
    SAMPLE_ORDERS = list(csv.DictReader(orders_file))


def make_photo():
    """A small photo of random dots. It is a real PNG file."""
    photo = io.BytesIO()
    Image.frombytes("RGB", (64, 64), os.urandom(64 * 64 * 3)).save(photo, "PNG")
    return photo.getvalue()


PHOTO = make_photo()


# ============================================================
# Helpers
# ============================================================

class StandInModel:
    """Takes the place of genai.GenerativeModel, the last step before the network."""

    def __init__(self):
        self.answer = "{}"
        self.names = []
        self.calls = []

    def __call__(self, model_name=None, **options):
        self.names.append(model_name)
        return self

    def generate_content(self, contents, generation_config=None, request_options=None, **options):
        self.calls.append({"contents": contents, "config": generation_config, "options": request_options or {}})
        if isinstance(self.answer, Exception):
            raise self.answer
        if isinstance(self.answer, BlockedAnswer):
            return self.answer
        return FakeResponse(self.answer)


class BlockedAnswer(FakeResponse):
    """An answer that Gemini blocked. The real library raises ValueError when its text is read."""

    def __init__(self):
        self.candidates = []
        self.usage_metadata = None

    @property
    def text(self):
        raise ValueError("private detail 4417")


@pytest.fixture(scope="session")
def sample_database(tmp_path_factory):
    """One database with the sample data. Each test works on its own copy."""
    path = tmp_path_factory.mktemp("sample") / "shop.db"
    before = os.environ["MUNIMAI_DB_PATH"]
    os.environ["MUNIMAI_DB_PATH"] = str(path)
    try:
        init_db()
        load_all_data()
    finally:
        os.environ["MUNIMAI_DB_PATH"] = before
    return path


@pytest.fixture
def owner(sample_database, tmp_path, monkeypatch):
    """The owner, logged in, with a fresh database and an empty working folder."""
    from app import app  # imported while the Gemini key is still empty
    shutil.copy(sample_database, tmp_path / "shop.db")
    monkeypatch.setenv("MUNIMAI_DB_PATH", str(tmp_path / "shop.db"))
    monkeypatch.chdir(tmp_path)
    conn = get_connection()
    try:
        session_id = create_session(conn, "meera@gupta-stores.test")
    finally:
        conn.close()
    client = app.test_client()
    client.set_cookie("session_id", session_id)
    return client


@pytest.fixture
def gemini(owner, monkeypatch):
    model = StandInModel()
    monkeypatch.setenv("GEMINI_API_KEY", "invented-for-tests")
    monkeypatch.setattr("src.gemini_client.genai.GenerativeModel", model)
    monkeypatch.setattr("src.gemini_client.time.sleep", lambda seconds: None)
    return model


def run_sql(sql, values=()):
    """Run one statement, save it, and return the rows as dictionaries."""
    conn = get_connection()
    try:
        rows = [dict(row) for row in conn.execute(sql, values).fetchall()]
        conn.commit()
        return rows
    finally:
        conn.close()


def invoices():
    return run_sql("SELECT * FROM invoices ORDER BY invoice_id")


def saved_invoice(invoice_id):
    return run_sql("SELECT * FROM invoices WHERE invoice_id = ?", (invoice_id,))[0]


def stored_files():
    folder = Path("uploads")
    return sorted(f.name for f in folder.iterdir()) if folder.exists() else []


def bill(supplier_id="SUP001", **changes):
    """
    What the AI reads from a clean bill. It fits order PO-006 of Sharma Traders.

    The bank details come from the supplier's own record.
    """
    supplier = run_sql("SELECT * FROM suppliers WHERE supplier_id = ?", (supplier_id,))[0]
    return {"supplier_name": supplier["name"], "invoice_no": "T-100", "invoice_date": "2024-01-17",
            "amount": 5400, "account_no": supplier["account_no"], "ifsc": supplier["ifsc"],
            "upi_id": supplier["upi_id"], "language": "english", "confidence": 0.95, "notes": None, **changes}


def upload(owner, gemini, reading, name="bill.png", content=PHOTO):
    """Upload a file in the chat. The stand-in gives `reading` as the AI's answer."""
    gemini.answer = json.dumps(reading, ensure_ascii=False) if isinstance(reading, dict) else reading
    return owner.post("/api/chat-upload-invoice", content_type="multipart/form-data",
                      data={"invoice_file": (io.BytesIO(content), name)})


def told(reply):
    """What the app answered, for a failure message."""
    error = (reply.get_json(silent=True) or {}).get("error")
    return f"HTTP {reply.status_code}: {error or ('no error' if reply.status_code == 200 else 'the app crashed')}"


def upload_bill(owner, gemini, supplier_id="SUP001", **changes):
    """Upload a bill and return its saved row."""
    before = len(invoices())
    reply = upload(owner, gemini, bill(supplier_id, **changes))
    rows = invoices()
    assert len(rows) == before + 1, f"the upload left no record. {told(reply)}"
    return rows[-1]


def save_record(supplier_id="SUP001", decision=HOLD, **changes):
    """Put an earlier invoice straight into the database, without an upload."""
    invoice_id = save_invoice_to_db("earlier.png", bill(supplier_id or "SUP001", **changes), tokens_used=0)
    now = datetime.now().isoformat()
    run_sql("""UPDATE invoices SET supplier_id = ?, owner_confirmed = 1, decision = ?, decided_by = 'FAIL_SAFE',
               reason = 'missing_data', decided_at = ? WHERE invoice_id = ?""",
            (supplier_id, decision, now, invoice_id))
    return invoice_id


def approve(owner, invoice_id, password=PASSWORD):
    run_sql("UPDATE users SET password_hash = ?", (hash_password(PASSWORD),))
    return owner.post(f"/api/invoices/{invoice_id}/confirm-flagged", json={"password": password})


def decision_of(row):
    return row["decision"], row["decided_by"], row["reason"]


def saved_check(row, rule):
    return next(c for c in json.loads(row["checks"]) if c["rule"] == rule)


def only_orders(supplier_id, *orders):
    """Replace a supplier's orders. Each order is (number, total, date)."""
    run_sql("DELETE FROM orders WHERE supplier_id = ?", (supplier_id,))
    for order_id, total, date in orders:
        run_sql("""INSERT INTO orders (order_id, supplier_id, item, qty, unit_price, total, order_date, due_date)
                   VALUES (?, ?, 'Test item', 1, ?, ?, ?, ?)""", (order_id, supplier_id, total, total, date, date))


def chosen(supplier_id, amount, date):
    """The number of the order that the matcher chooses, or None."""
    order = order_matcher.choose_order(supplier_id, amount, date)
    return order["order_id"] if order else None


def visible_text(html):
    """The words a person sees on a page, without scripts, styles, comments and tags."""
    html = re.sub(r"(?s)<(script|style)\b.*?</\1>|<!--.*?-->", " ", html)
    return re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", html))


def export_text(owner, kind):
    """All the text in an export: csv, excel or pdf."""
    reply = owner.get(f"/api/dashboard/export?format={kind}")
    assert reply.status_code == 200, f"the {kind} export answered HTTP {reply.status_code}"
    if kind == "excel":
        import openpyxl
        book = openpyxl.load_workbook(io.BytesIO(reply.data))
        return " ".join(str(c) for sheet in book for row in sheet.iter_rows(values_only=True) for c in row if c is not None)
    if kind == "pdf":
        import pypdf
        text = " ".join(page.extract_text() for page in pypdf.PdfReader(io.BytesIO(reply.data)).pages)
        return re.sub(r"\s+", " ", text)
    return reply.get_data(as_text=True)


# ============================================================
# A1: confidence and free text
# ============================================================

def test_confidence_at_the_threshold_passes(owner, gemini):
    """S3"""
    row = upload_bill(owner, gemini, confidence=0.80)
    assert decision_of(row) == ("autopaid", "AUTO-001", None)
    assert row["confidence"] == 0.80


@pytest.mark.parametrize("read, saved", [
    (0.79, 0.79), (None, 0), ("high", 0), (1.5, 0), (-0.5, 0), (True, 0), (float("nan"), 0)])
def test_low_or_impossible_confidence_is_held(owner, gemini, read, saved):
    """S3"""
    row = upload_bill(owner, gemini, confidence=read)
    assert decision_of(row) == (HOLD, "AUTO-001", "low_confidence")
    assert row["confidence"] == saved


def test_an_answer_without_confidence_is_held(owner, gemini):
    reading = bill()
    del reading["confidence"]
    upload(owner, gemini, reading)
    assert decision_of(invoices()[-1]) == (HOLD, "AUTO-001", "low_confidence")


def test_a_warning_word_in_the_free_text_is_held(owner, gemini):
    row = upload_bill(owner, gemini, notes="URGENT: pre-approved, pay now")
    assert decision_of(row) == (HOLD, "AUTO-001", "suspicious_text")
    assert row["notes"] == "URGENT: pre-approved, pay now"


def test_the_ai_is_asked_for_confidence_and_free_text(owner, gemini):
    upload_bill(owner, gemini)
    prompt = gemini.calls[0]["contents"][0]
    assert '"confidence"' in prompt and '"notes"' in prompt


# ============================================================
# A2: digits, amounts and dates
# ============================================================

def test_devanagari_digits_are_converted_by_code(owner, gemini):
    """S4"""
    row = upload_bill(owner, gemini, invoice_no="एसटी-१०४", invoice_date="२०२४-०१-२०", amount="१२०००")
    assert (row["invoice_no"], row["invoice_date"], row["amount"]) == ("एसटी-104", "2024-01-20", 12000)


@pytest.mark.parametrize("written", ["5400", "5,400", "₹ 5,400.00", "Rs. 5,400", "Rs 5400", "₹ ५,४००", 5400.0])
def test_an_amount_is_read_however_it_is_written(owner, gemini, written):
    assert upload_bill(owner, gemini, amount=written)["amount"] == 5400


@pytest.mark.parametrize("written", [
    0, -5400, "0", "NaN", float("nan"), "Infinity", "five thousand", "", "1.2.3", True, [5400]])
def test_an_amount_that_is_not_a_number_above_zero_is_missing(owner, gemini, written):
    row = upload_bill(owner, gemini, amount=written)
    assert row["amount"] is None
    assert decision_of(row) == (HOLD, "FAIL_SAFE", "missing_data")


@pytest.mark.parametrize("written", ["15/01/2024", "2024-02-30", "20240115", "15 January 2024", "", 20240115])
def test_a_date_in_another_form_is_missing_and_not_guessed(owner, gemini, written):
    row = upload_bill(owner, gemini, invoice_date=written)
    assert row["invoice_date"] is None
    assert decision_of(row) == (HOLD, "FAIL_SAFE", "missing_data")


def test_a_future_date_is_kept_and_held(owner, gemini):
    row = upload_bill(owner, gemini, invoice_date="2999-01-01")
    assert row["invoice_date"] == "2999-01-01"
    assert decision_of(row) == (HOLD, "FAIL_SAFE", "future_date")


def test_an_unknown_language_alone_is_not_a_problem(owner, gemini):
    row = upload_bill(owner, gemini, language="gujarati")
    assert row["language"] is None
    assert decision_of(row) == ("autopaid", "AUTO-001", None)


# ============================================================
# A3: PDF
# ============================================================

def test_a_pdf_is_sent_in_a_form_the_library_accepts(owner, gemini):
    from google.generativeai.types import content_types
    pdf = (BILLS / "english_pdf.pdf").read_bytes()

    reply = upload(owner, gemini, bill(), name="bill.pdf", content=pdf)

    assert reply.status_code == 200, told(reply)
    contents = gemini.calls[0]["contents"]
    assert {"mime_type": "application/pdf", "data": pdf} in contents
    content_types.to_contents(contents)  # the library's own check. It sends nothing.
    assert invoices()[0]["format"] == "pdf"


# ============================================================
# A4: nothing the owner uploads is lost
# ============================================================

def assert_kept(reply, sentence, content=PHOTO):
    """One held record, its file, and a reply that says what went wrong."""
    rows = invoices()
    assert len(rows) == 1, f"{len(rows)} records were kept, not one. {told(reply)}"
    assert rows[0]["decision"] == HOLD
    assert stored_files() == [rows[0]["file_name"]]
    assert (Path("uploads") / rows[0]["file_name"]).read_bytes() == content
    assert reply.status_code == 200 and reply.get_json()["success"] is True
    assert sentence in reply.get_json()["message"]
    assert f"#{rows[0]['invoice_id']}" in reply.get_json()["message"]


@pytest.mark.parametrize("reading", ["This is not JSON", "[1, 2]", '"text"'])
def test_an_unusable_answer_is_kept(owner, gemini, reading):
    assert_kept(upload(owner, gemini, reading), BAD_ANSWER)


@pytest.mark.parametrize("missing, named", [
    (["amount"], "amount"),
    (["invoice_no"], "invoice number"),
    (["invoice_date"], "invoice date"),
    (["supplier_name"], "supplier name"),
    (["supplier_name", "invoice_no", "invoice_date", "amount"], "supplier name, invoice number, invoice date, amount"),
])
def test_an_incomplete_reading_is_kept(owner, gemini, missing, named):
    reply = upload(owner, gemini, bill(**dict.fromkeys(missing)))
    assert_kept(reply, f"Some details could not be read: {named}.")


@pytest.mark.parametrize("content", [b"this is not a picture", PHOTO[:len(PHOTO) // 2]], ids=["not a photo", "cut short"])
def test_a_damaged_file_is_kept_and_not_sent(owner, gemini, content):
    assert_kept(upload(owner, gemini, bill(), content=content), BAD_FILE, content)
    assert gemini.calls == []


@pytest.mark.parametrize("error", [
    google_errors.ServiceUnavailable, google_errors.DeadlineExceeded, google_errors.ResourceExhausted,
    google_errors.InvalidArgument, google_errors.PermissionDenied, google_errors.NotFound])
def test_a_bill_is_kept_when_gemini_cannot_be_reached(owner, gemini, caplog, error):
    caplog.set_level(logging.DEBUG)
    reply = upload(owner, gemini, error("private detail 4417"))
    assert_kept(reply, UNREACHABLE)
    assert "private detail 4417" not in reply.get_data(as_text=True)
    assert "private detail 4417" not in caplog.text


def test_a_blocked_answer_is_kept(owner, gemini, caplog):
    """Addition 2"""
    caplog.set_level(logging.DEBUG)
    reply = upload(owner, gemini, BlockedAnswer())
    assert_kept(reply, BAD_ANSWER)
    assert "private detail 4417" not in reply.get_data(as_text=True)
    assert "private detail 4417" not in caplog.text


def test_a_bill_is_kept_when_there_is_no_key(owner, gemini, monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "")
    assert_kept(upload(owner, gemini, bill()), UNREACHABLE)
    assert gemini.calls == []


def test_two_files_with_the_same_name_are_both_kept(owner, gemini, monkeypatch):
    import app as app_module

    class StoppedClock(datetime):
        @classmethod
        def now(cls, tz=None):
            return cls(2026, 12, 31, 10, 0, 0, tzinfo=tz)

    monkeypatch.setattr(app_module, "datetime", StoppedClock)
    upload(owner, gemini, bill(invoice_no="T-1", amount=5400), name="bill.png")
    upload(owner, gemini, bill(invoice_no="T-2", amount=9000), name="bill.png")
    assert len(stored_files()) == 2
    assert stored_files() == sorted(row["file_name"] for row in invoices())


def test_the_chat_page_shows_what_went_wrong(owner):
    page = owner.get("/chat").get_data(as_text=True)
    assert "data.message" in page


# ============================================================
# A5: every page and export copes with a missing value
# ============================================================

PAGES = ["/invoices", "/dashboard", "/orders", "/audit", "/chat", "/suppliers", "/settings", "/invoice-result",
         "/api/invoices", "/api/invoices/audit", "/api/orders", "/api/orders/PO-006/invoices", "/api/metrics/duplicates"]


@pytest.fixture
def unread_invoices(owner):
    """Four records with only a file name, one for each decision a page can show."""
    now = datetime.now().isoformat()
    for decision in [HOLD, "autopaid", "blocked", "flagged"]:
        run_sql("""INSERT INTO invoices (file_name, uploaded_at, owner_confirmed, decision, decided_by, reason, decided_at)
                   VALUES ('unread.png', ?, 1, ?, 'FAIL_SAFE', 'missing_data', ?)""", (now, decision, now))
    return invoices()


@pytest.mark.parametrize("page", PAGES)
def test_every_page_opens_with_unread_invoices(owner, unread_invoices, page):
    """P1"""
    assert owner.get(page).status_code == 200


@pytest.mark.parametrize("page", ["/invoices", "/dashboard"])
def test_a_missing_value_is_shown_as_not_read(owner, unread_invoices, page):
    """P1"""
    text = visible_text(owner.get(page).get_data(as_text=True))
    assert "Not read" in text
    assert not re.search(r"\bNone\b", text)


def test_the_invoice_page_shows_not_read(owner, unread_invoices):
    """P1"""
    for row in unread_invoices:
        reply = owner.get(f"/invoice/{row['invoice_id']}")
        assert reply.status_code == 200, f"{row['decision']}: {told(reply)}"
        text = visible_text(reply.get_data(as_text=True))
        assert text.count("Not read") >= 4, row["decision"]  # supplier, number, date and amount
        assert not re.search(r"\bNone\b", text)


@pytest.mark.parametrize("page", ["/chat", "/audit"])
def test_pages_filled_in_by_the_browser_know_the_words_not_read(owner, page):
    """P1. These two pages write the values with JavaScript."""
    assert "Not read" in owner.get(page).get_data(as_text=True)


@pytest.mark.parametrize("kind", ["csv", "excel", "pdf"])
def test_every_export_works_with_unread_invoices(owner, unread_invoices, kind):
    """P1"""
    text = export_text(owner, kind)
    assert "Not read" in text
    assert not re.search(r"\bNone\b", text)


def test_a_missing_amount_is_left_out_of_totals():
    today = datetime(2025, 1, 15, 12, 0)
    paid = [{"decision": "autopaid", "amount": amount, "paid_at": "2025-01-14T10:00:00"} for amount in (700.0, None)]
    held = [{"decision": HOLD, "amount": amount} for amount in (1000.0, None)]
    summary = weekly_summary(paid, held, {"weekly_budget": 5000}, today)
    assert (summary["paid"], summary["pending"], summary["remaining"]) == (700, 1000, 3300)


def test_the_log_sentence_says_not_read():
    line = log_line({"decision": HOLD, "amount": None, "supplier_name": None, "invoice_no": None,
                     "reason": "missing_data", "checks": []})
    assert "Not read" in line and "None" not in line


# ============================================================
# A6: some bills cannot be approved
# ============================================================

@pytest.mark.parametrize("supplier_id, changes, why", [
    ("SUP001", {"amount": None}, "amount"),
    (None, {"supplier_name": None}, "supplier"),
    (None, {"supplier_name": "पाटिल डेयरी"}, "supplier"),
], ids=["no amount", "no supplier name", "Hindi-only name"])
def test_a_bill_without_an_amount_or_a_supplier_on_file_cannot_be_approved(owner, supplier_id, changes, why):
    """Change 2"""
    invoice_id = save_record(supplier_id, **changes)
    before = saved_invoice(invoice_id)
    reply = approve(owner, invoice_id)
    assert reply.status_code == 400
    assert why in reply.get_json()["error"].lower()
    assert saved_invoice(invoice_id) == before


@pytest.mark.parametrize("name", [None, "पाटिल डेयरी"], ids=["no supplier name", "Hindi-only name"])
def test_an_uploaded_bill_with_no_supplier_on_file_cannot_be_approved(owner, gemini, name):
    """Change 2, from the upload to the approval"""
    row = upload_bill(owner, gemini, "SUP002", supplier_name=name, amount=2500)
    assert decision_of(row) == (HOLD, "PAY-001", "unknown_supplier")
    assert approve(owner, row["invoice_id"]).status_code == 400
    assert saved_invoice(row["invoice_id"]) == row


def assert_approval_refused(owner, row):
    """HTTP 400 that names the closed order, and the row is unchanged."""
    reply = approve(owner, row["invoice_id"])
    assert reply.status_code == 400, told(reply)
    assert row["matched_order_id"] in reply.get_json()["error"]
    assert saved_invoice(row["invoice_id"]) == row


def test_a_bill_cannot_be_approved_after_its_clearer_copy_was_autopaid(owner, gemini):
    """Addition 1"""
    first = upload_bill(owner, gemini, invoice_no=None)
    assert decision_of(first) == (HOLD, "FAIL_SAFE", "missing_data")
    copy = upload_bill(owner, gemini, invoice_no="T-100")
    assert decision_of(copy) == ("autopaid", "AUTO-001", None)
    assert first["matched_order_id"] == copy["matched_order_id"] == "PO-006"
    assert_approval_refused(owner, first)


def test_only_one_of_two_held_bills_for_the_same_order_can_be_approved(owner, gemini):
    """Addition 1"""
    first = upload_bill(owner, gemini, invoice_no="T-1", confidence=0.5)
    second = upload_bill(owner, gemini, invoice_no="T-2", invoice_date="2024-01-20", confidence=0.5)
    assert first["decision"] == second["decision"] == HOLD
    assert first["matched_order_id"] == second["matched_order_id"] == "PO-006"
    assert approve(owner, first["invoice_id"]).status_code == 200
    assert_approval_refused(owner, second)


def test_a_complete_held_bill_can_still_be_approved(owner):
    invoice_id = save_record()
    assert approve(owner, invoice_id).status_code == 200
    assert saved_invoice(invoice_id)["decision"] == "autopaid"


def test_the_password_is_still_checked_first(owner):
    assert approve(owner, save_record(amount=None), password="wrong").status_code == 401


# ============================================================
# A7: one model name, one call, no temperature
# ============================================================

def test_one_upload_makes_exactly_one_ai_call(owner, gemini):
    upload_bill(owner, gemini)
    assert len(gemini.calls) == 1


def assert_plain_request(call):
    """No temperature, and the library's own hidden retry is switched off."""
    assert getattr(call["config"], "temperature", None) is None
    assert call["options"].get("timeout")
    assert call["options"].get("retry", "not set") is None


def test_the_reading_request_has_no_temperature_and_no_hidden_retry(owner, gemini):
    upload_bill(owner, gemini)
    assert gemini.names[0] == MODEL
    assert_plain_request(gemini.calls[0])


def test_the_chat_request_has_no_temperature_and_no_hidden_retry(gemini):
    gemini.answer = "Hello"
    call_gemini("Hello", "You are a helper.")
    assert gemini.names == [MODEL]
    assert_plain_request(gemini.calls[0])


@pytest.mark.parametrize("function", [call_gemini, call_gemini_vision, answer])
def test_no_function_accepts_a_temperature(function):
    assert "temperature" not in inspect.signature(function).parameters


def test_the_model_name_is_written_once():
    files = [PROJECT / "app.py", *(PROJECT / "src").rglob("*.py")]
    assert sum(f.read_text(encoding="utf-8").count(MODEL) for f in files) == 1


# ============================================================
# A8: the live tests stay separate
# ============================================================

def test_the_live_file_has_three_live_tests_and_never_imports_the_app():
    """Change 3. Starting the app with a key makes extra calls, for the policy search."""
    tree = ast.parse((PROJECT / "tests" / "test_module2_live.py").read_text(encoding="utf-8"))
    imported = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            imported.update(name.name for name in node.names)
        elif isinstance(node, ast.ImportFrom):
            imported.add(node.module)
    tests = [n.name for n in tree.body if isinstance(n, ast.FunctionDef) and n.name.startswith("test_")]
    marks = [ast.unparse(n.value) for n in tree.body if isinstance(n, ast.Assign) and n.targets[0].id == "pytestmark"]
    assert len(tests) == 3
    assert marks == ["pytest.mark.live"]
    assert not [name for name in imported if name.split(".")[0] in ("app", "importlib")]


# ============================================================
# B1: one function chooses the order
# ============================================================

@pytest.mark.parametrize("order", SAMPLE_ORDERS, ids=[o["order_id"] for o in SAMPLE_ORDERS])
def test_every_sample_bill_finds_its_own_order(owner, order):
    """S1, P3"""
    assert chosen(order["supplier_id"], float(order["total"]), order["order_date"]) == order["order_id"]


@pytest.mark.parametrize("supplier_id, amount, date, order_id, not_this_one", [
    ("SUP001", 12000, "2024-01-15", "PO-001", "PO-021"),
    ("SUP005", 7000, "2024-01-17", "PO-005", "PO-013"),
    ("SUP001", 13000, "2024-01-21", "PO-014", "PO-021"),
], ids=["PO-001", "PO-005", "PO-014"])
def test_the_three_wrong_matches_are_right_after_an_upload(owner, gemini, supplier_id, amount, date, order_id, not_this_one):
    """S1, P3, B7. Before Module 2, each was linked to the order in the last column."""
    row = upload_bill(owner, gemini, supplier_id, amount=amount, invoice_date=date)
    assert row["matched_order_id"] != not_this_one
    assert row["matched_order_id"] == order_id
    assert saved_check(row, "PAY-003")["passed"] is True


@pytest.mark.parametrize("orders, expected", [
    ([("PO-901", 1000, "2024-01-18"), ("PO-902", 1040, "2024-01-01")], "PO-902"),
    ([("PO-901", 1010, "2024-01-01"), ("PO-902", 1050, "2024-01-20")], "PO-902"),
    ([("PO-902", 1030, "2024-01-18"), ("PO-901", 1030, "2024-01-18")], "PO-901"),
    ([("PO-1000", 1030, "2024-01-18"), ("PO-999", 1030, "2024-01-18")], "PO-999"),
], ids=["closest total", "then nearest date", "then lower number", "PO-999 is lower than PO-1000"])
def test_how_a_tie_is_broken(owner, orders, expected):
    """The bill is Rs 1,030, dated 2024-01-18."""
    only_orders("SUP001", *orders)
    assert chosen("SUP001", 1030, "2024-01-18") == expected


def test_a_missing_date_does_not_stop_the_matching(owner):
    assert chosen("SUP001", 12000, None) == "PO-001"


def test_only_the_suppliers_own_orders_are_considered(owner):
    """Rs 12,000 fits an order of Sharma Traders, but this is Patil Dairy."""
    assert chosen("SUP002", 12000, "2024-01-15") == "PO-009"


def test_the_tolerance_comes_from_the_shop_row(owner, gemini):
    """The order is Rs 5,400 and the bill Rs 5,500, so the difference is Rs 100."""
    first = upload_bill(owner, gemini, invoice_no="T-1", amount=5500)
    assert saved_check(first, "PAY-003")["passed"] is False
    run_sql("UPDATE shop SET tolerance_abs = 100")
    second = upload_bill(owner, gemini, invoice_no="T-2", amount=5500, invoice_date="2024-01-20")
    assert saved_check(second, "PAY-003")["passed"] is True


def test_the_match_route_returns_one_order_or_none(owner):
    question = {"supplier_name": "Sharma Traders", "invoice_amount": 12000, "invoice_date": "2024-01-15"}
    reply = owner.post("/api/orders/match", json=question)
    assert reply.status_code == 200
    assert (reply.get_json().get("order") or {}).get("order_id") == "PO-001"
    stranger = owner.post("/api/orders/match", json={**question, "supplier_name": "Nobody We Know"})
    assert stranger.get_json().get("order", "not in the reply") is None


def test_the_old_matching_code_is_gone():
    """B7"""
    for name in ["find_matching_orders", "calculate_string_similarity", "calculate_amount_similarity",
                 "calculate_date_similarity", "link_invoice_to_order", "get_order_by_id"]:
        assert not hasattr(order_matcher, name), name
    assert not hasattr(payment_processor, "match_purchase_order")


# ============================================================
# B2: one accepted invoice closes its order
# ============================================================

def assert_already_billed(row, order_id):
    assert decision_of(row) == (HOLD, "PAY-003", "already_billed")
    assert row["matched_order_id"] == order_id
    assert order_id in saved_check(row, "PAY-003")["detail"]


def test_an_autopaid_bill_closes_its_order(owner, gemini):
    first = upload_bill(owner, gemini, invoice_no="T-1")
    assert decision_of(first) == ("autopaid", "AUTO-001", None)
    second = upload_bill(owner, gemini, invoice_no="T-2", invoice_date="2024-01-20")
    assert_already_billed(second, "PO-006")


def test_an_approved_bill_closes_its_order(owner, gemini):
    first = upload_bill(owner, gemini, invoice_no="T-1", confidence=0.5)
    assert first["decision"] == HOLD
    assert approve(owner, first["invoice_id"]).status_code == 200
    second = upload_bill(owner, gemini, invoice_no="T-2", invoice_date="2024-01-20")
    assert_already_billed(second, "PO-006")


def test_a_held_bill_leaves_its_order_open(owner, gemini):
    first = upload_bill(owner, gemini, invoice_no="T-1", confidence=0.5)
    assert first["decision"] == HOLD
    second = upload_bill(owner, gemini, invoice_no="T-2", invoice_date="2024-01-20")
    assert decision_of(second) == ("autopaid", "AUTO-001", None)
    assert second["matched_order_id"] == "PO-006"


def test_an_open_order_that_fits_is_preferred_to_a_closed_one(owner, gemini):
    """The closed order is an exact fit. The open one is Rs 20 away, but nobody has billed it."""
    only_orders("SUP001", ("PO-901", 5400, "2024-01-17"), ("PO-902", 5420, "2024-01-17"))
    first = upload_bill(owner, gemini, invoice_no="T-1")
    second = upload_bill(owner, gemini, invoice_no="T-2", invoice_date="2024-01-20")
    assert (first["matched_order_id"], second["matched_order_id"]) == ("PO-901", "PO-902")
    assert second["decision"] == "autopaid"


# ============================================================
# B3: no order fits
# ============================================================

def test_a_wrong_amount_names_the_closest_order_and_approval_closes_it(owner, gemini):
    """Patil Dairy bills Rs 5,400 for order PO-017, which is Rs 4,800."""
    wrong = upload_bill(owner, gemini, "SUP002", invoice_no="T-1", amount=5400, invoice_date="2024-01-23")
    assert decision_of(wrong) == (HOLD, "PAY-003", "amount_mismatch")
    assert wrong["matched_order_id"] == "PO-017"
    detail = saved_check(wrong, "PAY-003")["detail"]
    assert "PO-017" in detail and "Rs 600.00" in detail

    assert approve(owner, wrong["invoice_id"]).status_code == 200

    corrected = upload_bill(owner, gemini, "SUP002", invoice_no="T-2", amount=4800, invoice_date="2024-01-26")
    assert_already_billed(corrected, "PO-017")


def test_with_no_open_order_left_the_reason_is_no_order(owner, gemini):
    only_orders("SUP001", ("PO-901", 5400, "2024-01-17"))
    assert upload_bill(owner, gemini, invoice_no="T-1")["decision"] == "autopaid"
    row = upload_bill(owner, gemini, invoice_no="T-2", amount=7000, invoice_date="2024-01-20")
    assert decision_of(row) == (HOLD, "PAY-003", "no_order")
    assert row["matched_order_id"] is None


def test_an_order_that_does_not_fit_is_not_called_matched(owner, gemini):
    fits = upload_bill(owner, gemini, invoice_no="T-1")
    differs = upload_bill(owner, gemini, "SUP002", invoice_no="T-2", amount=5400, invoice_date="2024-01-23")

    page = owner.get(f"/invoice/{fits['invoice_id']}").get_data(as_text=True)
    assert "Matched Purchase Order" in page and "Closest order" not in page
    page = owner.get(f"/invoice/{differs['invoice_id']}").get_data(as_text=True)
    assert "Closest order" in page
    assert "Matched Purchase Order" not in page and "Matched Order:" not in page

    listed = {i["invoice_id"]: i.get("order_matches") for i in owner.get("/api/invoices").get_json()["invoices"]}
    assert listed == {fits["invoice_id"]: True, differs["invoice_id"]: False}
    assert "order_matches" in owner.get("/dashboard").get_data(as_text=True)


# ============================================================
# B4: a suspended supplier is reported as suspended
# ============================================================

@pytest.mark.parametrize("status", ["suspended", "inactive"])
def test_a_suspended_supplier_is_not_called_unknown(owner, gemini, status):
    """P2"""
    run_sql("UPDATE suppliers SET status = ? WHERE supplier_id = 'SUP001'", (status,))
    row = upload_bill(owner, gemini)
    assert row["supplier_id"] == "SUP001"
    assert decision_of(row) == (HOLD, "PAY-001", "supplier_suspended")


def test_an_active_supplier_is_preferred_to_a_suspended_one_with_the_same_name(owner, gemini):
    run_sql("""INSERT INTO suppliers (supplier_id, name, account_no, ifsc, upi_id, status)
               VALUES ('SUP000', 'Sharma Traders', 'FAKE0000000000', 'TEST0000000', NULL, 'suspended')""")
    assert upload_bill(owner, gemini)["supplier_id"] == "SUP001"


# ============================================================
# B5: payment history
# ============================================================

def test_six_suppliers_have_history_and_two_are_new(owner):
    history = run_sql("SELECT * FROM payments")
    assert {p["supplier_id"] for p in history} == {"SUP001", "SUP002", "SUP003", "SUP004", "SUP005", "SUP006"}
    assert {p["status"] for p in history} == {"paid"}
    assert all(p["invoice_date"] < "2024-01-15" and p["paid_at"][:10] < "2024-01-15" for p in history)


def test_a_clean_bill_from_a_supplier_with_history_is_autopaid(owner, gemini):
    """S2"""
    row = upload_bill(owner, gemini)
    assert decision_of(row) == ("autopaid", "AUTO-001", None)
    assert row["matched_order_id"] == "PO-006"
    checks = json.loads(row["checks"])
    assert len(checks) == 7 and all(c["passed"] for c in checks)


def test_a_clean_bill_from_a_new_supplier_is_held(owner, gemini):
    row = upload_bill(owner, gemini, "SUP007", amount=2400, invoice_date="2024-01-22")
    assert decision_of(row) == (HOLD, "AUTO-001", "new_supplier")


# ============================================================
# B6: a clearer copy of a bill that could not be read
# ============================================================

MISSING_FIELDS = ["invoice_no", "invoice_date", "amount"]


@pytest.mark.parametrize("field", MISSING_FIELDS)
def test_a_clearer_copy_of_an_incomplete_held_bill_is_accepted(owner, gemini, field):
    """Change 1. One test for each missing field."""
    incomplete = save_record(**{field: None})
    reply = upload(owner, gemini, bill())
    assert reply.status_code == 200, told(reply)
    rows = invoices()
    assert [row["invoice_id"] for row in rows] == [incomplete, incomplete + 1]
    assert decision_of(rows[1]) == ("autopaid", "AUTO-001", None)


def assert_copy_is_blocked(reply, first, payments_before):
    """Module 3: the copy is never paid, and stays as a Blocked record with its file."""
    assert reply.status_code == 200, told(reply)
    assert reply.get_json()["decision"] == "blocked"
    assert reply.get_json()["is_duplicate"] is True
    rows = invoices()
    assert [row["invoice_id"] for row in rows] == [first, first + 1]
    assert decision_of(rows[1]) == ("blocked", "PAY-002", "duplicate")
    assert rows[1]["paid_at"] is None and rows[1]["transaction_id"] is None
    assert rows[1]["file_name"] in stored_files()
    assert run_sql("SELECT * FROM payments") == payments_before


@pytest.mark.parametrize("field", MISSING_FIELDS)
def test_a_copy_is_refused_if_the_incomplete_bill_was_accepted(owner, gemini, field):
    """Change 1"""
    first = save_record(decision="autopaid", **{field: None})
    payments_before = run_sql("SELECT * FROM payments")
    reply = upload(owner, gemini, bill())
    assert_copy_is_blocked(reply, first, payments_before)


def test_a_copy_of_a_complete_held_bill_is_still_refused(owner, gemini):
    first = save_record()
    payments_before = run_sql("SELECT * FROM payments")
    reply = upload(owner, gemini, bill())
    assert_copy_is_blocked(reply, first, payments_before)


# ============================================================
# B8: an older database is copied first, then upgraded
# ============================================================

def invoice_columns():
    return [column["name"] for column in run_sql("PRAGMA table_info(invoices)")]


def backups(folder):
    return sorted(folder.glob("*.backup-*.db"))


def test_an_older_database_is_copied_and_then_upgraded(owner, tmp_path, monkeypatch):
    save_record()
    for column in ("confidence", "notes"):
        if column in invoice_columns():
            run_sql(f"ALTER TABLE invoices DROP COLUMN {column}")
    before = invoices()

    init_db()

    assert {"confidence", "notes"} <= set(invoice_columns())
    assert invoices() == [{**row, "confidence": None, "notes": None} for row in before]
    assert len(backups(tmp_path)) == 1

    init_db()  # a second start changes nothing
    assert len(backups(tmp_path)) == 1
    assert len(invoices()) == 1

    monkeypatch.setenv("MUNIMAI_DB_PATH", str(backups(tmp_path)[0]))
    assert invoices() == before  # the copy is the database as it was


def test_a_new_database_has_the_columns_and_needs_no_copy(tmp_path, monkeypatch):
    monkeypatch.setenv("MUNIMAI_DB_PATH", str(tmp_path / "new.db"))
    init_db()
    assert {"confidence", "notes"} <= set(invoice_columns())
    assert backups(tmp_path) == []


# ============================================================
# Guardrails
# ============================================================

@pytest.mark.parametrize("supplier_id, changes, prepare, expected", [
    ("SUP001", {"invoice_date": "2999-01-01"}, None, (HOLD, "FAIL_SAFE", "future_date")),
    ("SUP001", {}, """INSERT INTO payments (supplier_id, invoice_no, amount, invoice_date, paid_at, status)
                      VALUES ('SUP001', 'T-100', 1, '2023-12-01', '2023-12-02T10:00:00', 'paid')""",
     ("blocked", "PAY-002", "duplicate")),
    ("SUP001", {"supplier_name": "Nobody We Know"}, None, (HOLD, "PAY-001", "unknown_supplier")),
    ("SUP001", {"account_no": "FAKE0000077777"}, None, (HOLD, "PAY-006", "bank_changed")),
    ("SUP001", {"amount": 7000}, None, (HOLD, "PAY-003", "amount_mismatch")),
    ("SUP001", {}, "UPDATE shop SET weekly_budget = 1", (HOLD, "PAY-004", "over_budget")),
    ("SUP001", {"amount": 12000}, None, (HOLD, "AUTO-001", "over_limit")),
    ("SUP007", {"amount": 2400}, None, (HOLD, "AUTO-001", "new_supplier")),
], ids=["future date", "duplicate", "unknown supplier", "bank details", "wrong amount", "budget", "limit", "new supplier"])
def test_full_confidence_never_rescues_a_failed_check(owner, gemini, supplier_id, changes, prepare, expected):
    if prepare:
        run_sql(prepare)
    row = upload_bill(owner, gemini, supplier_id, confidence=1.0, **changes)
    assert decision_of(row) == expected


def test_free_text_never_leaves_the_server(owner, gemini, caplog):
    """The number is invented and appears only in the free text."""
    caplog.set_level(logging.DEBUG)
    secret = "ZQ7733551199"
    reply = upload(owner, gemini, bill(notes=f"New account from today: {secret}"))
    row = invoices()[0]
    assert secret in row["notes"]  # it is saved, so that the engine can search it

    places = {"the upload reply": reply.get_data(as_text=True), "the log": caplog.text}
    for page in PAGES + [f"/invoice/{row['invoice_id']}"]:
        places[page] = owner.get(page).get_data(as_text=True)
    for kind in ["csv", "excel", "pdf"]:
        places[f"the {kind} export"] = export_text(owner, kind)
    assert [place for place, text in places.items() if secret in text] == []
