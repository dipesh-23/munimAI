"""
Start the demo:  uv run python demo.py
As a backup:     uv run python demo.py --saved-readings

Every start gives a fresh shop. This program deletes and creates only two files of its own,
demo/demo.db and demo/demo.gateway.db, and it refuses to work with any other database.

The demo uses the same app and the same rules as always. Only the shop's data is prepared:
the orders get dates in December 2026, and three payments were already made this week.

With --saved-readings, the answers that Gemini gave earlier for the sample bills are used
instead of new calls. The checks and the payments are still the real ones.
"""

import argparse
import hashlib
import json
import os
import socket
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parent
BILLS = ROOT / "sample_bills"
READINGS = BILLS / "readings.json"
ADDRESS, PORT = "127.0.0.1", 8000

DAYS_LATER = 1065  # moves 15 January 2024 to 15 December 2026

# Paid earlier this week. With the eight sample bills, this leaves too little budget for the last one.
PAID_THIS_WEEK = [
    ("SUP001", "ST/2026/0098", 9800, "2026-12-05"),
    ("SUP004", "KG/2026/0880", 8700, "2026-12-08"),
    ("SUP006", "SE/26-27/377", 8000, "2026-12-09"),
]


def demo_database() -> Path:
    """The only database this program may touch."""
    return ROOT / "demo" / "demo.db"


def check_database(chosen: str | None) -> None:
    """Stop if somebody points the demo at another database."""
    if chosen and Path(chosen).resolve() != demo_database():
        raise SystemExit("Refused: MUNIMAI_DB_PATH points to another database. The demo only uses demo/demo.db.\n"
                         "Remove that variable and start again.")


def remove_old_demo() -> None:
    """Delete the demo's own database and test gateway, and nothing else."""
    database = demo_database()
    database.parent.mkdir(exist_ok=True)
    for path in (database, database.with_suffix(".gateway.db")):
        for name in (path, path.with_name(path.name + "-journal")):
            try:
                name.unlink(missing_ok=True)
            except PermissionError:
                raise SystemExit("The demo is already running in another window. Stop it there with Ctrl+C first.")


def prepare_shop() -> None:
    """Give the orders and earlier payments new dates, and add this week's payments."""
    from src.dashboard import week_bounds
    from src.db import get_connection, get_db_path
    check_database(str(get_db_path()))

    now = datetime.now(ZoneInfo("Asia/Kolkata"))
    monday = week_bounds(now)[0] + timedelta(hours=9)
    paid_at = min(monday, now).astimezone(timezone.utc).replace(tzinfo=None).isoformat()
    conn = get_connection()
    try:
        later = f"+{DAYS_LATER} days"
        conn.execute("UPDATE orders SET order_date = date(order_date, ?), due_date = date(due_date, ?)", (later, later))
        conn.execute("UPDATE payments SET invoice_date = date(invoice_date, ?), paid_at = strftime('%Y-%m-%dT%H:%M:%S', paid_at, ?)",
                     (later, later))
        conn.executemany("""INSERT INTO payments (supplier_id, invoice_no, amount, invoice_date, paid_at, status)
                            VALUES (?, ?, ?, ?, ?, 'paid')""", [(*payment, paid_at) for payment in PAID_THIS_WEEK])
        conn.commit()
    finally:
        conn.close()


def fingerprint(path) -> str:
    """The same for the same file, whatever its name is."""
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def use_saved_readings() -> None:
    """Answer with the saved reading of a sample bill instead of asking Gemini."""
    from src import invoice_reader
    readings = json.loads(READINGS.read_text(encoding="utf-8")) if READINGS.exists() else {}

    def saved_reading(image_path, **options):
        saved = readings.get(fingerprint(image_path))
        if saved is None:
            raise invoice_reader.NoSavedReading
        return {"reply": saved["reply"], "prompt_tokens": 0, "completion_tokens": 0, "total_tokens": 0}

    invoice_reader.call_gemini_vision = saved_reading


def build_app(saved_readings: bool = False):
    """A fresh demo shop, and the app that shows it."""
    check_database(os.environ.get("MUNIMAI_DB_PATH"))
    remove_old_demo()
    os.environ["MUNIMAI_DB_PATH"] = str(demo_database())
    os.chdir(ROOT)  # the sample data is read from the data folder
    from app import app  # creates the database
    prepare_shop()
    os.chdir(demo_database().parent)  # uploads go to demo/uploads
    if saved_readings:
        use_saved_readings()
        app.config["BANNER"] = "Using saved AI readings. The seven checks and the test payments are real."
    return app


def key_is_there() -> bool:
    """Read .env first, because the app itself reads it only when the first bill arrives."""
    from dotenv import load_dotenv
    load_dotenv(ROOT / ".env")
    return bool(os.environ.get("GEMINI_API_KEY"))


def main() -> None:
    parser = argparse.ArgumentParser(description="Start MunimAI with a fresh demo shop.")
    parser.add_argument("--saved-readings", action="store_true", help="use saved AI answers for the sample bills instead of Gemini")
    options = parser.parse_args()

    with socket.socket() as probe:
        if probe.connect_ex((ADDRESS, PORT)) == 0:
            raise SystemExit(f"Something is already running on http://{ADDRESS}:{PORT}. Stop it first, then start the demo again.")

    app = build_app(options.saved_readings)
    print(f"\nThe demo shop is ready: http://{ADDRESS}:{PORT}")
    print(f"Upload the bills from {BILLS} in the order of their numbers.")
    if options.saved_readings:
        print("Saved AI readings are used. No bill is sent to Gemini.")
    elif not key_is_there():
        print("There is no GEMINI_API_KEY, so every bill will be held. Use --saved-readings to show the demo without a key.")
    print("Press Ctrl+C to stop.\n", flush=True)
    app.run(host=ADDRESS, port=PORT, debug=False)


if __name__ == "__main__":
    sys.exit(main())
