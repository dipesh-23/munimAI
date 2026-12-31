"""
Measure MunimAI, and write the results to docs/results.md:

    uv run python evaluate.py

It needs no key and no internet, and it works on a throwaway database. It measures
1. the rules, on the 24 labelled bills of the demo week,
2. the speed, on 1,000 and 10,000 generated bills,
3. the AI's reading, from the answers that Gemini really gave for the sample bills.

    uv run python evaluate.py --read-live

This asks Gemini to read the eight sample bills again (one request for each), and saves the
answers in sample_bills/readings.json. Only this command uses the key.
"""

import argparse
import csv
import json
import os
import platform
import random
import statistics
import sys
import tempfile
import time
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent
RESULTS = ROOT / "docs" / "results.md"
BILLS = ROOT / "sample_bills"
WORDS = {"autopaid": "Autopaid", "waiting_for_review": "Held", "blocked": "Blocked", None: "No decision"}
READ_FIELDS = ["supplier_name", "invoice_no", "invoice_date", "amount", "account_no", "ifsc", "upi_id", "language"]


def read_csv(name: str) -> list[dict]:
    with open(ROOT / "data" / name, encoding="utf-8", newline="") as file:
        return list(csv.DictReader(file))


def insert(conn, table: str, rows: list[dict]) -> None:
    columns = list(rows[0])
    conn.executemany(f"INSERT INTO {table} ({', '.join(columns)}) VALUES ({', '.join('?' * len(columns))})",
                     [[row[column] for column in columns] for row in rows])


def empty_shop(folder: Path, name: str) -> None:
    """A new database with only the shop's settings and the owner. The app's own database is never opened."""
    from src.db import get_connection, init_db
    os.environ["MUNIMAI_DB_PATH"] = str(folder / f"{name}.db")
    init_db()
    conn = get_connection()
    insert(conn, "shop", read_csv("shop.csv"))
    conn.commit()
    conn.close()


def decide(reading: dict, supplier_ids: dict) -> tuple[dict, float]:
    """Save one labelled reading and decide it with the real code. Returns the saved row and the seconds."""
    from src.db import get_connection
    from src.invoice_reader import save_invoice_to_db
    from src.payment_processor import process_confirmed_invoice
    invoice_id = save_invoice_to_db("labelled.pdf", reading, tokens_used=0)
    conn = get_connection()
    conn.execute("UPDATE invoices SET supplier_id = ?, owner_confirmed = 1 WHERE invoice_id = ?",
                 (supplier_ids.get(reading["supplier_name"].strip().lower()), invoice_id))
    conn.commit()
    conn.close()
    start = time.perf_counter()
    process_confirmed_invoice(invoice_id)
    seconds = time.perf_counter() - start
    conn = get_connection()
    row = dict(conn.execute("SELECT * FROM invoices WHERE invoice_id = ?", (invoice_id,)).fetchone())
    conn.close()
    return row, seconds


def reject_waiting() -> None:
    """The owner rejects every bill that is waiting."""
    from src.db import get_connection
    from src.payment_processor import reject_invoice
    conn = get_connection()
    waiting = [row["invoice_id"] for row in conn.execute("SELECT invoice_id FROM invoices WHERE decision = 'waiting_for_review'")]
    conn.close()
    for invoice_id in waiting:
        reject_invoice(invoice_id, "owner@example.test")


def next_week() -> None:
    """Move all payments one week back, so that the next bill starts a new week."""
    from src.db import get_connection
    conn = get_connection()
    conn.execute("UPDATE payments SET paid_at = strftime('%Y-%m-%dT%H:%M:%S', paid_at, '-7 days')")
    conn.commit()
    conn.close()


def paid_twice() -> dict:
    """How often an order or a bill was paid more than once, counted in the finished database."""
    from src.db import get_connection
    from src.decide_payment import normalize_string
    conn = get_connection()
    paid = conn.execute("SELECT * FROM invoices WHERE decision = 'autopaid'").fetchall()
    payments = conn.execute("SELECT * FROM payments").fetchall()
    conn.close()
    orders = [row["matched_order_id"] for row in paid]
    numbers = [(row["supplier_id"], normalize_string(row["invoice_no"])) for row in payments]
    amounts = [(row["supplier_id"], row["invoice_date"], row["amount"]) for row in payments]
    return {"paid": len(paid), "orders": len(orders) - len(set(orders)),
            "bills": max(len(numbers) - len(set(numbers)), len(amounts) - len(set(amounts)))}


# ============================================================
# 1. The 24-bill demo week
# ============================================================

def run_week(folder: Path) -> list[dict]:
    """Decide the 24 labelled bills in order. Returns each bill with "actual" and "actual_reason"."""
    from src.db import get_connection
    empty_shop(folder, "week")
    conn = get_connection()
    insert(conn, "suppliers", [{**row, "upi_id": row["upi_id"] or None} for row in read_csv("suppliers.csv")])
    insert(conn, "payments", read_csv("payments.csv"))
    insert(conn, "orders", read_csv("evaluation/orders.csv"))
    conn.commit()
    supplier_ids = {row["name"].strip().lower(): row["supplier_id"] for row in conn.execute("SELECT * FROM suppliers")}
    conn.close()

    bills = read_csv("evaluation/bills.csv")
    for bill in bills:
        reading = {**bill, "amount": float(bill["amount"]), "notes": bill["notes"] or None, "confidence": 0.95}
        row, _ = decide(reading, supplier_ids)
        bill["actual"], bill["actual_reason"] = row["decision"], row["reason"] or ""
    return bills


def week_numbers(bills: list[dict]) -> dict:
    fraud = [b for b in bills if b["fraud_type"] != "none"]
    clean = [b for b in bills if b["expected_decision"] == "autopaid"]
    return {
        "bills": len(bills),
        "decisions": sum(b["actual"] == b["expected_decision"] for b in bills),
        "reasons": sum((b["actual"], b["actual_reason"]) == (b["expected_decision"], b["expected_reason"]) for b in bills),
        "fraud": len(fraud), "caught": sum(b["actual"] != "autopaid" for b in fraud),
        "clean": len(clean), "held_by_mistake": sum(b["actual"] != "autopaid" for b in clean),
        "wrongly_paid": sum(b["actual"] == "autopaid" and b["expected_decision"] != "autopaid" for b in bills),
    }


# ============================================================
# 2. Speed
# ============================================================

def run_speed(folder: Path, count: int) -> dict:
    """Generate bills for 200 invented suppliers and decide them one after the other."""
    from src.db import get_connection
    pick = random.Random(24)
    empty_shop(folder, f"speed{count}")
    suppliers = [{"supplier_id": f"SUP{n:03d}", "name": f"Test Supplier {n:03d}", "account_no": f"FAKE{n:010d}",
                  "ifsc": "TEST0001234", "upi_id": f"supplier{n}@okbank", "status": "active"} for n in range(1, 201)]
    orders, bills, first_day = [], [], date(2020, 1, 1)
    for n in range(1, count + 1):
        supplier = suppliers[n % len(suppliers)]
        day = (first_day + timedelta(days=n // len(suppliers) * 3)).isoformat()
        total = float(pick.randrange(500, 9000))
        orders.append({"order_id": f"PO-{n:05d}", "supplier_id": supplier["supplier_id"], "item": "Goods", "qty": 1,
                       "unit_price": total, "total": total, "order_date": day, "due_date": day})
        bill = {"supplier_name": supplier["name"], "invoice_no": f"T/{n:05d}", "invoice_date": day, "amount": total,
                "account_no": supplier["account_no"], "ifsc": supplier["ifsc"], "upi_id": supplier["upi_id"],
                "language": "english", "confidence": 0.95, "notes": None}
        kind = pick.random()
        if kind < 0.1 and bills:  # an edited copy of an earlier bill
            bill = dict(pick.choice(bills))
            bill["invoice_no"] = pick.choice([bill["invoice_no"] + "A", bill["invoice_no"].replace("/", "-"), bill["invoice_no"].lower()])
        elif kind < 0.15:
            bill["amount"] = round(total * 1.2, 2)
        elif kind < 0.2:
            bill["account_no"] = "FAKE9999999999"
        bills.append(bill)

    conn = get_connection()
    insert(conn, "suppliers", suppliers)
    insert(conn, "orders", orders)
    insert(conn, "payments", [{"supplier_id": s["supplier_id"], "invoice_no": f"OLD-{s['supplier_id']}", "amount": 100,
                               "invoice_date": "2019-12-01", "paid_at": "2019-12-02T10:00:00", "status": "paid"} for s in suppliers])
    conn.execute("UPDATE shop SET weekly_budget = 1000000")  # 100 bills a week fit into this budget
    conn.commit()
    conn.close()

    supplier_ids = {s["name"].lower(): s["supplier_id"] for s in suppliers}
    decided = []
    for n, bill in enumerate(bills, 1):
        decided.append(decide(bill, supplier_ids))
        if n % 100 == 0:  # the owner clears the waiting list, and a new week begins
            reject_waiting()
            next_week()
    seconds = [taken for _, taken in decided]
    undecided = sum(row["decision"] is None or row["reason"] == "not_checked" for row, _ in decided)
    return {"count": count, "median": statistics.median(seconds) * 1000, "slowest": max(seconds) * 1000,
            "total": sum(seconds), "undecided": undecided, **paid_twice()}


def computer() -> str:
    """The processor and the system, without the name of the computer."""
    name = platform.processor()
    if sys.platform == "win32":
        import winreg
        with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, r"HARDWARE\DESCRIPTION\System\CentralProcessor\0") as key:
            name = winreg.QueryValueEx(key, "ProcessorNameString")[0].strip()
    return f"{name}, {platform.system()} {platform.release()}, Python {platform.python_version()}"


# ============================================================
# 3. The AI's reading
# ============================================================

def read_live() -> None:
    """Ask Gemini to read each sample bill once, and save the answers."""
    from demo import fingerprint
    from src.gemini_client import GEMINI_MODEL
    from src.invoice_reader import extract_invoice_data
    readings = {}
    for label in json.loads((BILLS / "labels.json").read_text(encoding="utf-8")):
        path = BILLS / label["file"]
        start = time.perf_counter()
        try:
            answer = extract_invoice_data(str(path), attempts=1)
        except Exception as error:
            raise SystemExit(f"Stopped at {label['file']}: {type(error).__name__}. Nothing was saved.")
        readings[fingerprint(path)] = {
            "file": label["file"], "model": GEMINI_MODEL, "read_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
            "seconds": round(time.perf_counter() - start, 2), "tokens": answer["total_tokens"], "reply": answer["reply"]}
        print(f"Read {label['file']} in {readings[fingerprint(path)]['seconds']} s")
    (BILLS / "readings.json").write_text(json.dumps(readings, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n")


def reading_numbers() -> list[dict]:
    """The saved answers of Gemini next to the labels: the wrong fields and the seconds for each bill."""
    from demo import READINGS, fingerprint
    from src.invoice_reader import clean_extraction, parse_invoice_json
    readings = json.loads(READINGS.read_text(encoding="utf-8")) if READINGS.exists() else {}
    results = []
    for label in json.loads((BILLS / "labels.json").read_text(encoding="utf-8")):
        saved = readings.get(fingerprint(BILLS / label["file"]))
        if saved:
            data = clean_extraction(parse_invoice_json(saved["reply"]))
            results.append({"file": label["file"], "model": saved["model"], "read_at": saved["read_at"], "seconds": saved["seconds"],
                            "confidence": data["confidence"], "wrong": [f for f in READ_FIELDS if data[f] != label[f]]})
    return results


# ============================================================
# The report
# ============================================================

def report(week: list[dict], speed: list[dict], readings: list[dict]) -> str:
    n = week_numbers(week)
    lines = [
        "# Measured results", "",
        f"Written by `uv run python evaluate.py` on {date.today().isoformat()}. No number here was typed by hand.", "",
        "## 1. The rules, on the 24-bill demo week", "",
        "This measures the rules on labelled readings, **not** the AI's reading: each bill starts with the correct details. "
        "The bills go through the same code as an upload, on a throwaway database.", "",
        "| Measure | Result |", "|---|---|",
        f"| Right decision | {n['decisions']} of {n['bills']} |",
        f"| Right decision and right reason | {n['reasons']} of {n['bills']} |",
        f"| Frauds, duplicates and wrong amounts stopped | {n['caught']} of {n['fraud']} |",
        f"| Clean bills held by mistake | {n['held_by_mistake']} of {n['clean']} |",
        f"| **Wrongful Autopaid** | **{n['wrongly_paid']}** |", "",
        "| Bill | Language | Case | Expected | Actual | |", "|---|---|---|---|---|---|"]
    for b in week:
        expected = WORDS[b["expected_decision"]] + (f", `{b['expected_reason']}`" if b["expected_reason"] else "")
        actual = WORDS[b["actual"]] + (f", `{b['actual_reason']}`" if b["actual_reason"] else "")
        verdict = "OK" if expected == actual else "other reason" if b["expected_decision"] == b["actual"] else "WRONG"
        lines.append(f"| {b['bill']} | {b['language'].capitalize()} | {b['case']} | {expected} | {actual} | {verdict} |")
    lines += ["", "\"Other reason\" means that the decision is right, but that another check found the problem first.", "",
              "## 2. Speed", "",
              f"Computer: {computer()}.", "",
              "Generated bills for 200 invented suppliers, one after the other: about 80% clean, 10% edited copies, 5% wrong amounts and "
              "5% other bank details. After every 100 bills, the owner rejects the waiting ones and a new week begins. The time is for the whole decision: read the facts, run the seven checks, pay in test mode, and save. "
              "Reading the bill with the AI is not included.", "",
              "| Bills | Median | Slowest | All decisions | Autopaid | Orders paid twice | Bills paid twice | Without a decision |",
              "|---|---|---|---|---|---|---|---|"]
    lines += [f"| {s['count']:,} | {s['median']:.1f} ms | {s['slowest']:.1f} ms | {s['total']:.1f} s | {s['paid']:,} | {s['orders']} | "
              f"{s['bills']} | {s['undecided']} |" for s in speed]
    lines += ["", "## 3. The AI's reading, live", ""]
    if readings:
        fields, right = len(READ_FIELDS) * len(readings), sum(len(READ_FIELDS) - len(r["wrong"]) for r in readings)
        seconds = [r["seconds"] for r in readings]
        lines += [f"Model `{readings[0]['model']}`, {len(readings)} sample bills, read on {readings[0]['read_at'][:10]}, one request for each. "
                  "This is a small test with invented bills, not a general accuracy.", "",
                  "| Measure | Result |", "|---|---|", f"| Fields read correctly | {right} of {fields} |",
                  f"| Median time for one bill | {statistics.median(seconds):.1f} s |", f"| Slowest | {max(seconds):.1f} s |", "",
                  "| Bill | Fields right | Wrong | Confidence | Seconds |", "|---|---|---|---|---|"]
        lines += [f"| {r['file']} | {len(READ_FIELDS) - len(r['wrong'])} of {len(READ_FIELDS)} | {', '.join(r['wrong']) or '-'} | "
                  f"{r['confidence']:.2f} | {r['seconds']:.1f} |" for r in readings]
        lines += ["", f"The fields are {', '.join(f'`{f}`' for f in READ_FIELDS)}."]
    else:
        lines += ["Not measured yet. Run `uv run python evaluate.py --read-live`."]
    return "\n".join(lines) + "\n"


def main() -> int:
    parser = argparse.ArgumentParser(description="Measure MunimAI and write docs/results.md.")
    parser.add_argument("--read-live", action="store_true", help="ask Gemini to read the eight sample bills, with 8 requests")
    if parser.parse_args().read_live:
        read_live()
        return 0

    os.environ["GEMINI_API_KEY"] = ""  # nothing here may call the AI
    import logging
    logging.disable(logging.CRITICAL)
    import warnings
    warnings.simplefilter("ignore", DeprecationWarning)
    with tempfile.TemporaryDirectory(prefix="munimai-evaluation-") as folder:
        week = run_week(Path(folder))
        speed = [run_speed(Path(folder), count) for count in (1000, 10000)]
    text = report(week, speed, reading_numbers())
    RESULTS.parent.mkdir(exist_ok=True)
    RESULTS.write_text(text, encoding="utf-8", newline="\n")
    print(text)
    safe = not week_numbers(week)["wrongly_paid"] and not any(s["orders"] or s["bills"] for s in speed)
    return 0 if safe else 1


if __name__ == "__main__":
    sys.exit(main())
