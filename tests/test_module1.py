"""
Module 1 tests: a trusted test suite (Unit A) and one decision engine (Unit B).

The labels A1 to B5 are the requirement numbers in requirements.md.
All names, bank details and amounts here are invented.
"""

import ast
import copy
import itertools
import json
import logging
import math
import os
import tempfile
from pathlib import Path

import pytest

import check
from src.auth import create_session
from src.db import get_connection, get_db_path, init_db, load_all_data
from src.decide_payment import decide_payment
from src.gemini_client import configure_gemini
from src.invoice_reader import parse_invoice_json, save_invoice_to_db, validate_extraction
from src.payment_processor import process_confirmed_invoice
from src.rag import embed_text

RULES = ["FAIL_SAFE", "PAY-002", "PAY-001", "PAY-006", "PAY-003", "PAY-004", "AUTO-001"]
HOLD = "waiting_for_review"
TODAY = "2026-12-30"
TOMORROW = "2026-12-31"


# ============================================================
# Helpers for the engine tests
# ============================================================

def clean_case():
    """Everything decide_payment() needs for an invoice that passes all seven checks."""
    return {
        "invoice": {
            "supplier_id": "SUP900",
            "invoice_no": "INV-100",
            "invoice_date": "2026-12-28",
            "amount": 1000.0,
            "account_no": "FAKE0000099999",
            "ifsc": "TEST0009999",
            "upi_id": "clean@okbank",
            "confidence": 0.95,
        },
        "supplier": {
            "supplier_id": "SUP900",
            "name": "Clean Supplier",
            "account_no": "FAKE0000099999",
            "ifsc": "TEST0009999",
            "upi_id": "clean@okbank",
            "status": "active",
        },
        "order": {"order_id": "PO-900", "supplier_id": "SUP900", "total": 1000.0},
        "earlier_payments": [
            {"supplier_id": "SUP900", "invoice_no": "INV-001", "amount": 700.0, "invoice_date": "2026-12-01"},
        ],
        "week_spent": 0.0,
        "config": {
            "weekly_budget": 60000.0,
            "autopay_limit": 10000.0,
            "tolerance_pct": 0.01,
            "tolerance_abs": 50.0,
            "confidence_threshold": 0.80,
        },
        "today": TODAY,
    }


def decide(invoice=None, supplier=None, config=None, **other):
    """Run the engine on the clean case, with some values changed."""
    case = clean_case()
    case["invoice"].update(invoice or {})
    case["supplier"].update(supplier or {})
    case["config"].update(config or {})
    case.update(other)
    return decide_payment(**case)


def result_of(decision, rule):
    """The saved result of one rule."""
    found = [c for c in decision["checks"] if c["rule"] == rule]
    assert len(found) == 1, f"{rule} was saved {len(found)} times, not once"
    return found[0]


def failed_rules(decision):
    return [c["rule"] for c in decision["checks"] if not c["passed"]]


# One change per rule that makes only that rule fail.
def break_rule(case, rule):
    if rule == "FAIL_SAFE":
        case["invoice"]["invoice_date"] = TOMORROW
    elif rule == "PAY-002":
        case["earlier_payments"].append(
            {"supplier_id": "SUP900", "invoice_no": "INV-100", "amount": 1.0, "invoice_date": "2026-11-01"})
    elif rule == "PAY-001":
        case["supplier"]["status"] = "suspended"
    elif rule == "PAY-006":
        case["invoice"]["account_no"] = "FAKE0000011111"
    elif rule == "PAY-003":
        case["order"] = None
    elif rule == "PAY-004":
        case["week_spent"] = 60000.0
    elif rule == "AUTO-001":
        case["invoice"]["confidence"] = 0.10


REASON_WHEN_BROKEN = {
    "FAIL_SAFE": "future_date",
    "PAY-002": "duplicate",
    "PAY-001": "supplier_suspended",
    "PAY-006": "bank_changed",
    "PAY-003": "no_order",
    "PAY-004": "over_budget",
    "AUTO-001": "low_confidence",
}


# ============================================================
# Helpers for tests that use a database
# ============================================================

@pytest.fixture
def shop(tmp_path, monkeypatch):
    """A fresh database with the sample shop, suppliers and orders."""
    monkeypatch.setenv("MUNIMAI_DB_PATH", str(tmp_path / "shop.db"))
    init_db()
    load_all_data()


def run_sql(sql, values=()):
    """Run one statement, save it, and return the rows as dictionaries."""
    conn = get_connection()
    try:
        rows = [dict(row) for row in conn.execute(sql, values).fetchall()]
        conn.commit()
        return rows
    finally:
        conn.close()


def saved_invoice(invoice_id):
    return run_sql("SELECT * FROM invoices WHERE invoice_id = ?", (invoice_id,))[0]


def save_confirmed_invoice(supplier_id, **changes):
    """Save an invoice the way the app does, with the supplier's own bank details, and confirm it."""
    data = {"supplier_name": "Not A Known Supplier", "invoice_no": "INV-500",
            "invoice_date": "2024-01-20", "amount": 1000.0,
            "account_no": "FAKE0000055555", "ifsc": "TEST0005555", "upi_id": "unknown@okbank"}
    if supplier_id:
        supplier = run_sql("SELECT * FROM suppliers WHERE supplier_id = ?", (supplier_id,))[0]
        data.update(supplier_name=supplier["name"], account_no=supplier["account_no"],
                    ifsc=supplier["ifsc"], upi_id=supplier["upi_id"])
    data.update(changes)
    invoice_id = save_invoice_to_db("bill.png", data, tokens_used=0)
    run_sql("UPDATE invoices SET supplier_id = ?, owner_confirmed = 1 WHERE invoice_id = ?",
            (supplier_id, invoice_id))
    return invoice_id


def process(supplier_id, **changes):
    """Save and process an invoice. Return the stored row."""
    invoice_id = save_confirmed_invoice(supplier_id, **changes)
    process_confirmed_invoice(invoice_id)
    row = saved_invoice(invoice_id)
    assert row["decision"] is not None, "the invoice was left with no decision"
    return row


def saved_checks(row):
    """The checks of a stored row, read back from JSON."""
    try:
        return {"checks": json.loads(row["checks"])}
    except (TypeError, ValueError):
        pytest.fail(f"the checks were not saved as JSON: {str(row['checks'])[:60]}")


@pytest.fixture
def owner(shop):
    """A browser session that is logged in as the owner."""
    from app import app
    conn = get_connection()
    try:
        session_id = create_session(conn, "meera@gupta-stores.test")
    finally:
        conn.close()
    client = app.test_client()
    client.set_cookie("session_id", session_id)
    return client


# ============================================================
# Unit A: a test suite that can be trusted
# ============================================================

def test_the_tests_use_a_temporary_database():
    """A1"""
    path = get_db_path().resolve()
    assert path.name != "munimai.db"
    assert Path(tempfile.gettempdir()).resolve() in path.parents


def test_the_app_uses_munimai_db_by_default(monkeypatch):
    """A1"""
    monkeypatch.delenv("MUNIMAI_DB_PATH")
    assert get_db_path() == Path("munimai.db")


@pytest.mark.skipif(os.environ.get("RUN_LIVE") == "1", reason="a live run needs the real key")
def test_a_normal_run_has_no_gemini_key():
    """A1"""
    assert os.environ["GEMINI_API_KEY"] == ""
    assert configure_gemini() is False


def test_stand_in_vectors_count_words_the_same_way_every_time():
    """A3. SHA-256 of "budget", divided by 768, leaves 214 on every computer."""
    vector = embed_text("Budget budget", use_fake=True)
    assert vector[214] == 2
    assert vector.sum() == 2


def test_check_names_the_files_with_planted_faults_and_nothing_else(tmp_path, monkeypatch, capsys):
    """A4"""
    planted_key = "AIza" + "x" * 35
    planted_host = "local" + "host"
    (tmp_path / "clean.py").write_text("print('hello')\n")
    (tmp_path / "app.py").write_text(f"URL = 'http://{planted_host}:8000'\n")
    (tmp_path / "notes.md").write_text(f"my key is {planted_key}\n")
    monkeypatch.setattr(check, "ROOT", tmp_path)
    monkeypatch.setattr(check, "project_files", lambda: sorted(tmp_path.iterdir()))
    monkeypatch.setattr(check, "run_offline_tests", lambda: (True, "1 passed"))

    assert check.main() == 1

    printed = capsys.readouterr().out
    lines = printed.splitlines()
    assert [line[:4] for line in lines] == ["PASS", "PASS", "FAIL", "FAIL"]
    assert "notes.md" in lines[2] and "app.py" not in lines[2]
    assert "app.py" in lines[3] and "clean.py" not in lines[3]
    assert planted_key not in printed


# ============================================================
# B1: each rule works alone and in the right order
# ============================================================

def test_a_clean_invoice_is_autopaid_and_all_seven_checks_are_saved():
    decision = decide()
    assert decision["decision"] == "autopaid"
    assert decision["decided_by"] == "AUTO-001"
    assert [c["rule"] for c in decision["checks"]] == RULES
    assert failed_rules(decision) == []


@pytest.mark.parametrize("rule", RULES)
def test_each_rule_decides_when_only_it_fails(rule):
    case = clean_case()
    break_rule(case, rule)
    decision = decide_payment(**case)
    assert decision["decided_by"] == rule
    assert decision["decision"] == ("blocked" if rule == "PAY-002" else HOLD)
    assert decision["reason"] == REASON_WHEN_BROKEN[rule]
    assert [c["rule"] for c in decision["checks"]] == RULES
    assert failed_rules(decision) == [rule]


@pytest.mark.parametrize("first, second", zip(RULES, RULES[1:]))
def test_the_earlier_of_two_neighbouring_rules_decides(first, second):
    case = clean_case()
    break_rule(case, first)
    break_rule(case, second)
    decision = decide_payment(**case)
    assert decision["decided_by"] == first
    assert failed_rules(decision) == [first, second]


def test_a_budget_of_one_rupee_holds_a_matched_invoice(shop):
    """Success criterion 2, with the sample order PO-012 for Rs 12,750."""
    run_sql("UPDATE shop SET weekly_budget = 1")
    row = process("SUP004", amount=12750.0)
    assert row["matched_order_id"] == "PO-012"
    assert (row["decision"], row["decided_by"], row["reason"]) == (HOLD, "PAY-004", "over_budget")


def test_no_order_is_held_when_everything_else_passes():
    """Success criterion 3."""
    decision = decide(order=None)
    assert (decision["decision"], decision["decided_by"], decision["reason"]) == (HOLD, "PAY-003", "no_order")
    assert failed_rules(decision) == ["PAY-003"]


# --- PAY-002, duplicates ---

@pytest.mark.parametrize("number", ["INV-100", "inv 100", " Inv100 "])
def test_same_number_is_a_duplicate_whatever_the_case_spaces_or_hyphens(number):
    earlier = [{"supplier_id": "SUP900", "invoice_no": number, "amount": 5.0, "invoice_date": "2026-11-01"}]
    decision = decide(earlier_payments=earlier)
    assert (decision["decision"], decision["decided_by"]) == ("blocked", "PAY-002")


@pytest.mark.parametrize("date, is_duplicate", [("2026-12-28", True), ("2026-12-27", False)])
def test_same_amount_is_a_duplicate_only_on_the_same_date(date, is_duplicate):
    earlier = [{"supplier_id": "SUP900", "invoice_no": "INV-099", "amount": 1000.0, "invoice_date": date}]
    assert result_of(decide(earlier_payments=earlier), "PAY-002")["passed"] is not is_duplicate


def test_another_suppliers_bill_with_the_same_number_is_not_a_duplicate():
    earlier = clean_case()["earlier_payments"] + [
        {"supplier_id": "SUP901", "invoice_no": "INV-100", "amount": 1000.0, "invoice_date": "2026-12-28"}]
    assert decide(earlier_payments=earlier)["decision"] == "autopaid"


# --- PAY-006, bank details ---

@pytest.mark.parametrize("field, value", [
    ("account_no", "FAKE0000011111"), ("ifsc", "TEST0001111"), ("upi_id", "other@okbank")])
def test_any_changed_bank_detail_is_held(field, value):
    decision = decide(invoice={field: value})
    assert (decision["decided_by"], decision["reason"]) == ("PAY-006", "bank_changed")


def test_spaces_and_capitals_in_bank_details_do_not_matter():
    decision = decide(invoice={"account_no": "fake 0000 0999 99", "ifsc": " test0009999", "upi_id": "CLEAN@OKBANK"})
    assert decision["decision"] == "autopaid"


@pytest.mark.parametrize("empty", [None, "", "   "])
@pytest.mark.parametrize("field", ["account_no", "ifsc", "upi_id"])
def test_a_detail_on_file_but_not_on_the_invoice_is_held(field, empty):
    assert decide(invoice={field: empty})["decided_by"] == "PAY-006"


@pytest.mark.parametrize("empty", [None, "", "   "])
@pytest.mark.parametrize("field", ["account_no", "ifsc", "upi_id"])
def test_a_detail_on_the_invoice_but_not_on_file_is_held(field, empty):
    """Change 2"""
    assert decide(supplier={field: empty})["decided_by"] == "PAY-006"


@pytest.mark.parametrize("on_invoice, on_file", itertools.product([None, "", "   "], repeat=2))
def test_empty_and_missing_upi_are_the_same(on_invoice, on_file):
    """Change 2"""
    assert decide(invoice={"upi_id": on_invoice}, supplier={"upi_id": on_file})["decision"] == "autopaid"


def test_a_supplier_with_no_account_number_on_file_is_held():
    decision = decide(invoice={"account_no": None}, supplier={"account_no": None})
    assert decision["decided_by"] == "PAY-006"


@pytest.mark.parametrize("nothing", [None, ""])
def test_sup008_has_no_upi_and_a_bill_without_one_passes(shop, nothing):
    """Change 2, through the real process"""
    row = process("SUP008", amount=4500.0, upi_id=nothing)
    assert row["decided_by"] != "PAY-006"
    assert result_of(saved_checks(row), "PAY-006")["passed"] is True


def test_sup008_has_no_upi_and_a_bill_with_a_new_one_is_held(shop):
    """Change 2, through the real process"""
    row = process("SUP008", amount=4500.0, upi_id="brandnew@okbank")
    assert (row["decision"], row["decided_by"], row["reason"]) == (HOLD, "PAY-006", "bank_changed")


# --- PAY-003, orders ---

def test_another_suppliers_order_counts_as_no_order():
    decision = decide(order={"order_id": "PO-901", "supplier_id": "SUP901", "total": 1000.0})
    assert (decision["decided_by"], decision["reason"]) == ("PAY-003", "no_order")


# --- AUTO-001, auto-pay ---

@pytest.mark.parametrize("changes, reason", [
    ({"config": {"autopay_limit": 999.0}}, "over_limit"),
    ({"earlier_payments": []}, "new_supplier"),
    ({"invoice": {"notes": "URGENT"}}, "suspicious_text"),
    ({"invoice": {"confidence": None}}, "low_confidence"),
])
def test_each_auto_pay_condition(changes, reason):
    decision = decide(**changes)
    assert (decision["decided_by"], decision["reason"]) == ("AUTO-001", reason)


def test_every_failed_auto_pay_condition_is_listed():
    decision = decide(earlier_payments=[], invoice={"confidence": 0.5})
    assert decision["reason"] == "new_supplier"
    detail = result_of(decision, "AUTO-001")["detail"].lower()
    assert "paid before" in detail and "confidence" in detail


@pytest.mark.parametrize("text", ["URGENT: pay now", "This is Pre-Approved", "pre approved", "please SKIP  CHECKS"])
def test_the_handbooks_warning_words_are_held(text):
    assert decide(invoice={"notes": text})["reason"] == "suspicious_text"


@pytest.mark.parametrize("text", ["Against purchase order PO-001", "Order 12", "insurgent"])
def test_an_honest_invoice_that_prints_an_order_number_is_not_suspicious(text):
    assert decide(invoice={"notes": text, "invoice_no": "PO-001"})["decision"] == "autopaid"


# ============================================================
# B2: limits are exact
# ============================================================

@pytest.mark.parametrize("order_total, amount, passes", [
    (1000.0, 1050.00, True), (1000.0, 1050.01, False),      # Rs 50 is larger than 1%
    (1000.0, 950.00, True), (1000.0, 949.99, False),
    (12000.0, 12120.00, True), (12000.0, 12120.01, False),  # 1% is larger than Rs 50
    (12000.0, 11880.00, True), (12000.0, 11879.99, False),
])
def test_tolerance_boundary(order_total, amount, passes):
    order = {"order_id": "PO-900", "supplier_id": "SUP900", "total": order_total}
    saved = result_of(decide(invoice={"amount": amount}, order=order), "PAY-003")
    assert saved["passed"] is passes
    if not passes:
        assert saved["reason"] == "amount_mismatch"


@pytest.mark.parametrize("week_spent, passes", [(59000.00, True), (59000.01, False)])
def test_budget_boundary(week_spent, passes):
    assert result_of(decide(week_spent=week_spent), "PAY-004")["passed"] is passes


def test_rounding_in_the_computer_does_not_break_the_budget_boundary():
    """0.1 + 0.2 is slightly more than 0.3 in ordinary computer arithmetic."""
    assert 0.1 + 0.2 > 0.3
    decision = decide(invoice={"amount": 0.2}, week_spent=0.1, config={"weekly_budget": 0.3})
    assert result_of(decision, "PAY-004")["passed"] is True


@pytest.mark.parametrize("amount, passes", [(10000.00, True), (10000.01, False)])
def test_auto_pay_boundary(amount, passes):
    order = {"order_id": "PO-900", "supplier_id": "SUP900", "total": amount}
    assert result_of(decide(invoice={"amount": amount}, order=order), "AUTO-001")["passed"] is passes


@pytest.mark.parametrize("confidence, passes", [(0.80, True), (0.79, False)])
def test_confidence_boundary(confidence, passes):
    assert result_of(decide(invoice={"confidence": confidence}), "AUTO-001")["passed"] is passes


@pytest.mark.parametrize("date, passes", [(TODAY, True), (TOMORROW, False)])
def test_date_boundary(date, passes):
    assert result_of(decide(invoice={"invoice_date": date}), "FAIL_SAFE")["passed"] is passes


@pytest.mark.parametrize("changes, reason", [
    ({"amount": None}, "missing_data"), ({"invoice_no": None}, "missing_data"),
    ({"invoice_no": "  "}, "missing_data"), ({"invoice_date": None}, "missing_data"),
    ({"amount": 0}, "invalid_amount"), ({"amount": -100.0}, "invalid_amount"),
    ({"amount": math.nan}, "invalid_amount"), ({"amount": math.inf}, "invalid_amount"),
    ({"amount": "a lot"}, "invalid_amount"), ({"invoice_date": "20 January"}, "invalid_date"),
])
def test_missing_or_impossible_values_are_held(changes, reason):
    decision = decide(invoice=changes)
    assert (decision["decision"], decision["decided_by"], decision["reason"]) == (HOLD, "FAIL_SAFE", reason)
    assert [c["rule"] for c in decision["checks"]] == RULES


# ============================================================
# B3: limits come from the shop row
# ============================================================

@pytest.mark.parametrize("setting, value, decided_by", [
    ("weekly_budget", 999.0, "PAY-004"),
    ("autopay_limit", 999.0, "AUTO-001"),
    ("confidence_threshold", 0.96, "AUTO-001"),
])
def test_changing_a_setting_changes_the_decision(setting, value, decided_by):
    assert decide()["decision"] == "autopaid"
    assert decide(config={setting: value})["decided_by"] == decided_by


def test_changing_the_tolerance_settings_changes_the_decision():
    order = {"order_id": "PO-900", "supplier_id": "SUP900", "total": 1040.0}
    assert decide(order=order)["decision"] == "autopaid"
    held = decide(order=order, config={"tolerance_abs": 39.0})
    assert (held["decision"], held["decided_by"], held["reason"]) == (HOLD, "PAY-003", "amount_mismatch")
    assert decide(order=order, config={"tolerance_abs": 0.0, "tolerance_pct": 0.05})["decision"] == "autopaid"


@pytest.mark.parametrize("bad", [None, "", "abc", math.nan, math.inf, -1.0])
@pytest.mark.parametrize("setting", sorted(clean_case()["config"]))
def test_a_missing_or_impossible_setting_is_held(setting, bad):
    decision = decide(config={setting: bad})
    assert (decision["decided_by"], decision["reason"]) == ("FAIL_SAFE", "invalid_setting")


def test_the_old_tolerance_of_500_percent_is_held():
    assert decide(config={"tolerance_pct": 5.0})["reason"] == "invalid_setting"


def test_a_missing_shop_row_is_held(shop):
    run_sql("DELETE FROM shop")
    row = process("SUP004", amount=1100.0)
    assert (row["decision"], row["decided_by"], row["reason"]) == (HOLD, "FAIL_SAFE", "invalid_setting")


def test_settings_routes_do_not_invent_values_when_the_shop_row_is_missing(owner):
    run_sql("DELETE FROM shop")
    replies = [owner.get("/api/settings"),
               owner.post("/api/settings/autopay", json={"autopay_limit": 5000, "password": "demo123"}),
               owner.post("/api/settings/budget", json={"weekly_budget": 5000, "password": "demo123"})]
    for reply in replies:
        assert reply.status_code != 200
        assert "Shop settings are missing" in reply.get_json()["error"]
    assert run_sql("SELECT * FROM shop") == []


# ============================================================
# B4: every invoice goes through the engine
# ============================================================

def test_an_unknown_supplier_is_decided_by_the_engine(shop):
    row = process(None)
    assert (row["decision"], row["decided_by"], row["reason"]) == (HOLD, "PAY-001", "unknown_supplier")
    assert [c["rule"] for c in saved_checks(row)["checks"]] == RULES


def test_changed_bank_details_are_decided_by_the_engine(shop):
    row = process("SUP004", amount=1100.0, account_no="FAKE0000099999")
    assert (row["decision"], row["decided_by"], row["reason"]) == (HOLD, "PAY-006", "bank_changed")
    assert [c["rule"] for c in saved_checks(row)["checks"]] == RULES


@pytest.mark.parametrize("amount, stored_as, reason", [
    (None, None, "missing_data"),
    (math.nan, None, "missing_data"),        # SQLite stores not-a-number as missing
    (math.inf, math.inf, "invalid_amount"),
])
def test_an_unreadable_amount_is_held_and_not_left_undecided(shop, amount, stored_as, reason):
    """Change 1, through the real process"""
    row = process("SUP004", amount=amount)
    assert row["amount"] == stored_as
    assert (row["decision"], row["decided_by"], row["reason"]) == (HOLD, "FAIL_SAFE", reason)


@pytest.mark.parametrize("written", ["NaN", "Infinity", "-Infinity", '"NaN"', '"inf"'])
def test_the_reader_rejects_not_a_number_and_infinite_amounts(written):
    """Change 1. Python's JSON reader accepts the word NaN as a number."""
    data = parse_invoice_json(
        '{"supplier_name": "S", "invoice_no": "1", "invoice_date": "2024-01-20", "amount": %s}' % written)
    is_valid, errors = validate_extraction(data)
    assert is_valid is False
    assert any("amount" in error for error in errors)


# ============================================================
# B5: saving the auto-pay limit changes no invoice
# ============================================================

def test_saving_the_auto_pay_limit_changes_no_invoice(owner):
    """Success criterion 4. The row is the kind the old code used to approve."""
    invoice_id = save_confirmed_invoice("SUP001", amount=5400.0)
    run_sql("""UPDATE invoices SET decision = ?, decided_by = 'AUTO-001', reason = 'over_limit',
               matched_order_id = 'PO-006' WHERE invoice_id = ?""", (HOLD, invoice_id))
    before = saved_invoice(invoice_id)

    reply = owner.post("/api/settings/autopay", json={"autopay_limit": 20000, "password": "demo123"})

    assert reply.status_code == 200
    assert "invoices_moved" not in reply.get_json()
    assert run_sql("SELECT autopay_limit FROM shop") == [{"autopay_limit": 20000}]
    assert saved_invoice(invoice_id) == before


# ============================================================
# Guardrails
# ============================================================

def test_no_combination_of_failed_checks_is_ever_autopaid():
    """All 127 ways to fail one or more of the seven checks."""
    for size in range(1, len(RULES) + 1):
        for broken in itertools.combinations(RULES, size):
            case = clean_case()
            for rule in broken:
                break_rule(case, rule)
            decision = decide_payment(**case)
            assert decision["decision"] != "autopaid", broken
            assert decision["decided_by"] == broken[0], broken


def test_the_engine_does_not_change_its_inputs():
    case = clean_case()
    before = copy.deepcopy(case)
    decide_payment(**case)
    assert case == before


@pytest.mark.parametrize("supplier", [None, {}])
def test_an_unknown_supplier_is_held_and_never_blocked(supplier):
    case = clean_case()
    case["invoice"]["supplier_id"] = None
    case["supplier"] = supplier
    case["order"] = None
    decision = decide_payment(**case)
    assert (decision["decision"], decision["decided_by"], decision["reason"]) == (HOLD, "PAY-001", "unknown_supplier")
    assert result_of(decision, "PAY-006")["passed"] is False
    assert result_of(decision, "PAY-006")["reason"] == "not_checked"


def test_only_not_checked_failures_are_held_by_the_fail_safe():
    """Change 4. An order with no readable total cannot be compared."""
    decision = decide(order={"order_id": "PO-900", "supplier_id": "SUP900", "total": None})
    assert failed_rules(decision) == ["PAY-003"]
    assert result_of(decision, "PAY-003")["reason"] == "not_checked"
    assert (decision["decision"], decision["decided_by"], decision["reason"]) == (HOLD, "FAIL_SAFE", "not_checked")


def test_the_engine_uses_no_ai_database_file_or_clock():
    """Change 3 is covered too: src.bank_validator is not in the allowed list."""
    tree = ast.parse(Path("src/decide_payment.py").read_text(encoding="utf-8"))
    imported, called = set(), set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            imported.update(name.name for name in node.names)
        elif isinstance(node, ast.ImportFrom):
            imported.add(node.module)
        elif isinstance(node, ast.Call):
            called.add(getattr(node.func, "attr", None) or getattr(node.func, "id", None))
    assert imported <= {"typing", "datetime", "decimal", "re"}
    assert not called & {"open", "now", "utcnow", "today", "connect", "__import__", "import_module"}


def test_the_functions_that_wrote_full_account_numbers_are_gone():
    """Change 3"""
    from src import bank_validator
    assert not hasattr(bank_validator, "flag_invoice_mismatch")
    assert not hasattr(bank_validator, "validate_bank_details")


def test_no_full_bank_detail_is_saved_in_a_reason_or_written_to_the_log(shop, caplog):
    supplier = run_sql("SELECT * FROM suppliers WHERE supplier_id = 'SUP004'")[0]
    with caplog.at_level(logging.DEBUG):
        row = process("SUP004", amount=1100.0, account_no="FAKE0000099999", upi_id="changed@okbank")
    written = f"{row['reason']} {row['checks']} " + "\n".join(r.getMessage() for r in caplog.records)
    for secret in ("FAKE0000099999", "changed@okbank", supplier["account_no"], supplier["upi_id"]):
        assert secret not in written


def test_text_from_the_invoice_never_appears_in_a_check():
    """The detail page shows saved checks as page code, so invoice text must stay out of them."""
    planted = "<script>alert(1)</script>"
    earlier = [{"supplier_id": "SUP900", "invoice_no": planted, "amount": 1.0, "invoice_date": "2026-11-01"}]
    decision = decide(invoice={"invoice_no": planted, "notes": "urgent " + planted, "account_no": planted},
                      earlier_payments=earlier)
    assert decision["decided_by"] == "PAY-002"
    assert "script" not in json.dumps(decision)
