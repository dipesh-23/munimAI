"""Database setup and CSV loader for MunimAI."""

import sqlite3
import csv
import os
from contextlib import contextmanager
from datetime import datetime
from pathlib import Path
from typing import Iterator, Optional

# The version of the tables, saved in the file itself. 3 means Module 3.
SCHEMA_VERSION = 3

# How long a request waits, in seconds, while another one checks, pays and saves
LOCK_WAIT = 15


def get_db_path() -> Path:
    """
    Return the database file path.

    MUNIMAI_DB_PATH, if set, points the app at another file. The tests use it
    so that they never touch the real munimai.db.
    
    In Vercel/serverless environments, use /tmp directory since the filesystem
    is read-only elsewhere.
    """
    db_name = os.getenv("MUNIMAI_DB_PATH") or "munimai.db"
    
    # Detect Vercel or serverless environment
    if os.getenv("VERCEL") or os.getenv("AWS_LAMBDA_FUNCTION_NAME"):
        # Use /tmp directory which is writable in serverless
        return Path("/tmp") / db_name
    
    return Path(db_name)


def get_gateway_path() -> Path:
    """
    The file of the test gateway, next to the database: munimai.gateway.db.
    It is named here, because reset_db() has to remove it too.
    """
    return get_db_path().with_suffix(".gateway.db")


def get_connection() -> sqlite3.Connection:
    """
    Get a database connection with row factory enabled.
    Each connection is independent (safe for multi-threaded Flask).
    Foreign keys are on: an order or a payment must belong to a real supplier.
    """
    conn = sqlite3.connect(str(get_db_path()), timeout=LOCK_WAIT, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


@contextmanager
def locked() -> Iterator[sqlite3.Connection]:
    """
    One step that only one request at a time can be in.

    The database is locked before the first check, so nothing can change between
    a check and the payment that depends on it. Everything is saved at the end, or
    undone after an error. Pages can still be read in the meantime.

    Never call Gemini or check a password in here: others would have to wait for it.
    """
    conn = get_connection()
    try:
        conn.execute("BEGIN IMMEDIATE")
        yield conn
        conn.commit()
    except BaseException:
        conn.rollback()
        raise
    finally:
        conn.close()


# ============================================================
# The rules that the database itself enforces
# ============================================================

def _cleaned(column: str, characters: str) -> str:
    """SQL for a text without capitals and without some characters, as src/decide_payment.py compares it."""
    sql = f"lower({column})"
    for character in characters:
        sql = f"replace({sql}, '{character}', '')"
    return sql


_NUMBER = _cleaned("COALESCE(invoice_no, '')", " -/")
# The supplier number. For an unknown supplier: the cleaned name on the bill.
_PARTY = f"COALESCE(supplier_id, 'name:' || NULLIF({_cleaned('supplier_name', ' -/.,')}, ''))"
_ACCEPTED = "decision = 'autopaid'"
_COMPLETE_AND_WAITING = """(decision = 'waiting_for_review' AND COALESCE(invoice_no, '') <> ''
        AND COALESCE(invoice_date, '') <> '' AND amount IS NOT NULL)"""

# For each rule: what must be unique, for which bills it can be checked, which bills it
# covers, and its name in plain words. A bill that could not be read properly does not
# count while it waits, so that a clearer copy can be uploaded.
BILL_RULES = {
    "one_bill_per_number": (
        f"{_PARTY}, {_NUMBER}", f"{_PARTY} IS NOT NULL AND {_NUMBER} <> ''",
        f"({_ACCEPTED} OR {_COMPLETE_AND_WAITING})", "have the same supplier and invoice number"),
    "one_bill_per_date_and_amount": (
        f"{_PARTY}, invoice_date, CAST(ROUND(amount * 100) AS INTEGER)",
        f"{_PARTY} IS NOT NULL AND COALESCE(invoice_date, '') <> '' AND amount IS NOT NULL",
        f"({_ACCEPTED} OR {_COMPLETE_AND_WAITING})", "have the same supplier, date and amount"),
    "one_accepted_bill_per_order": (
        "matched_order_id", "matched_order_id IS NOT NULL",
        _ACCEPTED, "were billed for the same order"),
}


def _create_rules(conn: sqlite3.Connection) -> None:
    """The unique rules for bills and payments, and the lock on the audit trail."""
    for name, (key, possible, covered, _) in BILL_RULES.items():
        conn.execute(f"CREATE UNIQUE INDEX IF NOT EXISTS {name} ON invoices ({key}) WHERE {possible} AND {covered}")
    conn.execute("""
        CREATE UNIQUE INDEX IF NOT EXISTS one_payment_per_key ON payments (payment_key) WHERE payment_key IS NOT NULL
    """)

    # These change no result. They only find the rows of one supplier, or of one status, faster.
    for table, column in [("payments", "supplier_id"), ("invoices", "supplier_id"), ("invoices", "decision"), ("orders", "supplier_id")]:
        conn.execute(f"CREATE INDEX IF NOT EXISTS {table}_by_{column} ON {table} ({column})")

    # INSERT OR REPLACE removes the old row without a DELETE, so it needs a rule of its own.
    for name, when in {
        "audit_log_no_update": "BEFORE UPDATE ON audit_log",
        "audit_log_no_delete": "BEFORE DELETE ON audit_log",
        "audit_log_no_replace": "BEFORE INSERT ON audit_log "
                                "WHEN EXISTS (SELECT 1 FROM audit_log WHERE entry_id = NEW.entry_id)",
    }.items():
        conn.execute(f"""
            CREATE TRIGGER IF NOT EXISTS {name} {when}
            BEGIN SELECT RAISE(ABORT, 'An audit entry cannot be changed or deleted.'); END
        """)


# ============================================================
# Upgrading an older database
# ============================================================

def _columns(conn: sqlite3.Connection, table: str) -> set:
    return {row[1] for row in conn.execute(f"PRAGMA table_info({table})")}


def _stop_if_accepted_bills_break_a_rule(conn: sqlite3.Connection) -> None:
    """Two accepted bills that break a rule need a person. Stop before anything is changed."""
    for key, possible, _, words in BILL_RULES.values():
        groups = conn.execute(f"""
            SELECT group_concat(invoice_id) FROM invoices WHERE {possible} AND {_ACCEPTED}
            GROUP BY {key} HAVING COUNT(*) > 1
        """).fetchall()
        if groups:
            numbers = " and ".join(f"#{number}" for number in sorted(map(int, groups[0][0].split(","))))
            raise RuntimeError(
                f"The app cannot start. The accepted invoices {numbers} {words}, so one of them may have been "
                f"paid twice. Nothing was changed. To start with an empty shop, move {get_db_path()} to another folder.")


def _copy_file(conn: sqlite3.Connection) -> None:
    """Copy the database file before it is changed. If the copy fails, the app does not start."""
    file_name = conn.execute("PRAGMA database_list").fetchone()[2]
    if not file_name:
        return  # a database that lives only in memory
    original = Path(file_name)
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    source = sqlite3.connect(file_name)
    copy = sqlite3.connect(str(original.with_name(f"{original.stem}.backup-{stamp}.db")))
    try:
        source.backup(copy)
    finally:
        copy.close()
        source.close()


def _change_old_tables(conn: sqlite3.Connection) -> None:
    """Add what the older tables lack."""
    for table, name, kind in [
        ("invoices", "confidence", "REAL"),
        ("invoices", "notes", "TEXT"),
        ("payments", "invoice_id", "INTEGER REFERENCES invoices(invoice_id)"),
        ("payments", "payment_key", "TEXT"),
        ("payments", "transaction_id", "TEXT"),
        ("payments", "source", "TEXT NOT NULL DEFAULT 'history'"),
    ]:
        columns = _columns(conn, table)
        if columns and name not in columns:
            conn.execute(f"ALTER TABLE {table} ADD COLUMN {name} {kind}")

    # The old duplicate log needs a supplier number, which an unknown supplier does not have.
    needs_supplier = any(row[1] == "supplier_id" and row[3] for row in conn.execute("PRAGMA table_info(duplicate_detections)"))
    if needs_supplier:
        conn.execute("ALTER TABLE duplicate_detections RENAME TO old_duplicate_detections")
        conn.execute(DUPLICATE_LOG_TABLE)
        names = ", ".join(row[1] for row in conn.execute("PRAGMA table_info(duplicate_detections)"))
        conn.execute(f"INSERT INTO duplicate_detections ({names}) SELECT {names} FROM old_duplicate_detections")
        conn.execute("DROP TABLE old_duplicate_detections")


def _change_old_records(conn: sqlite3.Connection) -> None:
    """Payment rows for bills that were accepted before there were any, and the old audit entries."""
    from src.audit import APP, record
    from src.decide_payment import check_duplicate
    from src.duplicate_tracker import log_duplicate_detection
    from src.order_matcher import earlier_bills
    from src.payment_processor import payment_key

    suppliers = {row[0] for row in conn.execute("SELECT supplier_id FROM suppliers")}
    for bill in conn.execute(f"SELECT * FROM invoices WHERE {_ACCEPTED} ORDER BY invoice_id").fetchall():
        key = payment_key(bill["supplier_id"], bill["invoice_no"], bill["invoice_date"], bill["amount"])
        missing = ("no_supplier" if bill["supplier_id"] not in suppliers
                   else "no_amount" if bill["amount"] is None
                   else "no_number_and_no_date" if key is None else None)
        if missing:  # never invent a payment: leave the bill as it is, and say so
            record(conn, "import_skipped", actor=APP, invoice_id=bill["invoice_id"], reason=missing)
            continue
        conn.execute("""
            INSERT INTO payments (supplier_id, invoice_no, amount, invoice_date, paid_at, status, invoice_id, payment_key, source)
            VALUES (?, ?, ?, ?, ?, 'paid', ?, ?, 'imported')
        """, (bill["supplier_id"], bill["invoice_no"] or "", bill["amount"], bill["invoice_date"] or "",
              bill["paid_at"] or bill["decided_at"] or bill["uploaded_at"], bill["invoice_id"], key))
        record(conn, "payment_imported", actor=APP, invoice_id=bill["invoice_id"], supplier_id=bill["supplier_id"],
               invoice_no=bill["invoice_no"], amount=bill["amount"])

    # Of two waiting copies, only the first can stay. The engine's own check finds the later one.
    for bill in conn.execute(f"SELECT * FROM invoices WHERE {_COMPLETE_AND_WAITING} ORDER BY invoice_id").fetchall():
        bill = dict(bill)
        before = [b for b in earlier_bills(conn, bill["invoice_id"])
                  if b["status"] == "accepted" or b["invoice_id"] < bill["invoice_id"]]
        check = check_duplicate(bill, [], before)
        if check["reason"] == "duplicate":
            conn.execute("""UPDATE invoices SET decision = 'blocked', decided_by = 'PAY-002', reason = 'duplicate', decided_at = ?
                            WHERE invoice_id = ?""", (datetime.utcnow().isoformat(), bill["invoice_id"]))
            log_duplicate_detection(conn, bill, check["earlier_invoice_id"])
            record(conn, "duplicate", actor=APP, invoice_id=bill["invoice_id"], earlier_invoice_id=check["earlier_invoice_id"],
                   supplier_id=bill["supplier_id"], invoice_no=bill["invoice_no"], amount=bill["amount"],
                   decision="blocked", rule="PAY-002", reason="duplicate")

    if _columns(conn, "invoice_audit_log"):
        for old in conn.execute("SELECT * FROM invoice_audit_log ORDER BY id").fetchall():
            event = {"approve": "approval", "discard": "rejection"}.get(old["action"])
            if event:
                record(conn, event, at=old["timestamp"], actor=old["performed_by"], invoice_id=old["invoice_id"],
                       invoice_no=old["invoice_no"])
    for old in conn.execute("SELECT * FROM supplier_changes ORDER BY id").fetchall():
        # An older version wrote a UPI ID without @ as "XX@" and then the whole ID.
        values = ["****" if value.startswith("XX@") else value for value in (old["old_masked"], old["new_masked"])]
        record(conn, "supplier_change", at=old["changed_at"], actor=old["changed_by"], supplier_id=old["supplier_id"],
               field=old["field"], old_value=values[0], new_value=values[1])


# ============================================================
# The tables
# ============================================================

DUPLICATE_LOG_TABLE = """
    CREATE TABLE IF NOT EXISTS duplicate_detections (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        detected_at TEXT NOT NULL,
        duplicate_invoice_id INTEGER NOT NULL,
        duplicate_invoice_no TEXT,
        original_invoice_id INTEGER,
        original_invoice_no TEXT,
        supplier_id TEXT,
        supplier_name TEXT,
        amount REAL,
        match_reason TEXT NOT NULL
    )
"""


def init_db(conn: Optional[sqlite3.Connection] = None) -> None:
    """
    Create the tables and rules, or upgrade an older database.
    If conn is None, creates a new connection.

    An older file is copied first. The whole upgrade is one step: if anything goes
    wrong, the database stays as it was, and the error stops the start of the app.
    """
    should_close = conn is None
    if conn is None:
        conn = get_connection()

    try:
        conn.execute("BEGIN IMMEDIATE")
        try:
            version = conn.execute("PRAGMA user_version").fetchone()[0]
            present = _columns(conn, "invoices")  # empty for a new database
            older_records = bool(present) and version < SCHEMA_VERSION
            if older_records:
                _stop_if_accepted_bills_break_a_rule(conn)
            if older_records or (present and not {"confidence", "notes"} <= present):
                _copy_file(conn)
                _change_old_tables(conn)
            _create_tables(conn)
            if older_records:
                _change_old_records(conn)
            _create_rules(conn)
            conn.execute(f"PRAGMA user_version = {SCHEMA_VERSION}")
            conn.commit()
        except BaseException:
            conn.rollback()
            raise
    finally:
        if should_close:
            conn.close()


def _create_tables(conn: sqlite3.Connection) -> None:
    """Create all tables if they don't exist."""
    cursor = conn.cursor()

    # Shop configuration (one row)
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS shop (
            shop_name TEXT,
            owner_name TEXT,
            weekly_budget REAL,
            autopay_limit REAL,
            tolerance_pct REAL,
            tolerance_abs REAL,
            confidence_threshold REAL
        )
    """)

    # Users
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS users (
            email TEXT PRIMARY KEY,
            password_hash TEXT NOT NULL,
            name TEXT NOT NULL,
            language TEXT NOT NULL
        )
    """)

    # Suppliers
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS suppliers (
            supplier_id TEXT PRIMARY KEY,
            name TEXT NOT NULL,
            account_no TEXT NOT NULL,
            ifsc TEXT NOT NULL,
            upi_id TEXT,
            status TEXT DEFAULT 'active'
        )
    """)

    # Purchase orders
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS orders (
            order_id TEXT PRIMARY KEY,
            supplier_id TEXT NOT NULL,
            item TEXT NOT NULL,
            qty INTEGER NOT NULL,
            unit_price REAL NOT NULL,
            total REAL NOT NULL,
            order_date TEXT NOT NULL,
            due_date TEXT NOT NULL,
            FOREIGN KEY (supplier_id) REFERENCES suppliers(supplier_id)
        )
    """)

    # Invoices
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS invoices (
            invoice_id INTEGER PRIMARY KEY AUTOINCREMENT,
            file_name TEXT NOT NULL,
            uploaded_at TEXT NOT NULL,
            language TEXT,
            format TEXT,
            supplier_id TEXT,
            supplier_name TEXT,
            invoice_no TEXT,
            invoice_date TEXT,
            amount REAL,
            account_no TEXT,
            ifsc TEXT,
            upi_id TEXT,
            confidence REAL,
            notes TEXT,
            owner_confirmed INTEGER DEFAULT 0,
            confirmed_at TEXT,
            decision TEXT,
            decided_by TEXT,
            reason TEXT,
            checks TEXT,
            decided_at TEXT,
            matched_supplier_id TEXT,
            matched_order_id TEXT,
            payment_status TEXT,
            paid_at TEXT,
            transaction_id TEXT,
            owner_decision TEXT,
            owner_decided_at TEXT,
            FOREIGN KEY (supplier_id) REFERENCES suppliers(supplier_id),
            FOREIGN KEY (matched_supplier_id) REFERENCES suppliers(supplier_id),
            FOREIGN KEY (matched_order_id) REFERENCES orders(order_id)
        )
    """)

    # Every payment. source is "gateway" for a test payment made by this app, "history" for
    # data/payments.csv, and "imported" for a bill that was accepted before Module 3.
    # A bill without a number or date has an empty text there.
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS payments (
            payment_id INTEGER PRIMARY KEY AUTOINCREMENT,
            supplier_id TEXT NOT NULL,
            invoice_no TEXT NOT NULL,
            amount REAL NOT NULL,
            invoice_date TEXT NOT NULL,
            paid_at TEXT NOT NULL,
            status TEXT NOT NULL,
            invoice_id INTEGER,
            payment_key TEXT,
            transaction_id TEXT,
            source TEXT NOT NULL DEFAULT 'history',
            FOREIGN KEY (supplier_id) REFERENCES suppliers(supplier_id),
            FOREIGN KEY (invoice_id) REFERENCES invoices(invoice_id)
        )
    """)

    # Supplier changes before Module 3. Nothing writes here any more: see audit_log.
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS supplier_changes (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            changed_at TEXT NOT NULL,
            supplier_id TEXT NOT NULL,
            field TEXT NOT NULL,
            old_masked TEXT NOT NULL,
            new_masked TEXT NOT NULL,
            changed_by TEXT NOT NULL
        )
    """)

    # Sessions
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS sessions (
            session_id TEXT PRIMARY KEY,
            email TEXT NOT NULL,
            created_at TEXT NOT NULL,
            expires_at TEXT NOT NULL,
            FOREIGN KEY (email) REFERENCES users(email)
        )
    """)

    # Payment policy rules (for RAG, Module 2)
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS policy_rules (
            rule_id TEXT PRIMARY KEY,
            heading TEXT NOT NULL,
            text TEXT NOT NULL,
            embedding BLOB NOT NULL
        )
    """)

    # Approval decisions (Module 5)
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS approval_decisions (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            token_signature TEXT UNIQUE NOT NULL,
            invoice_id TEXT NOT NULL,
            manager_email TEXT NOT NULL,
            action TEXT NOT NULL,
            decided_at TEXT NOT NULL,
            created_at TEXT NOT NULL
        )
    """)

    # Duplicates that were found. The rows stand on their own, without foreign keys,
    # because an older version deleted the bills they name.
    cursor.execute(DUPLICATE_LOG_TABLE)

    # The audit trail. Only src/audit.py writes here.
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS audit_log (
            entry_id INTEGER PRIMARY KEY AUTOINCREMENT,
            at TEXT NOT NULL,
            event TEXT NOT NULL,
            actor TEXT,
            invoice_id INTEGER,
            earlier_invoice_id INTEGER,
            supplier_id TEXT,
            order_id TEXT,
            invoice_no TEXT,
            amount REAL,
            earlier_amount REAL,
            decision TEXT,
            rule TEXT,
            reason TEXT,
            field TEXT,
            old_value TEXT,
            new_value TEXT,
            transaction_id TEXT
        )
    """)


def load_csv(table_name: str, csv_path: Path, conn: Optional[sqlite3.Connection] = None) -> int:
    """
    Load a CSV file into a table. Returns number of rows inserted.
    Skips if table already has data.
    """
    if conn is None:
        conn = get_connection()
        should_close = True
    else:
        should_close = False

    cursor = conn.cursor()

    # Check if table already has data. Among the payments, only history counts: imported
    # rows from an upgrade must not stop the history from loading.
    only = " WHERE source = 'history'" if table_name == "payments" else ""
    cursor.execute(f"SELECT COUNT(*) FROM {table_name}{only}")
    count = cursor.fetchone()[0]
    if count > 0:
        if should_close:
            conn.close()
        return 0

    # Read CSV
    with open(csv_path, "r", encoding="utf-8") as f:
        reader = csv.DictReader(f)
        rows = list(reader)

    if not rows:
        if should_close:
            conn.close()
        return 0

    # Insert rows
    columns = rows[0].keys()
    placeholders = ", ".join(["?"] * len(columns))
    insert_sql = f"INSERT INTO {table_name} ({', '.join(columns)}) VALUES ({placeholders})"

    for row in rows:
        values = [row[col] for col in columns]
        cursor.execute(insert_sql, values)

    conn.commit()
    inserted = len(rows)

    if should_close:
        conn.close()

    return inserted


def load_all_data(conn: Optional[sqlite3.Connection] = None) -> dict[str, int]:
    """
    Load all CSV files into the database.
    Returns a dict of table_name -> rows_inserted.
    """
    if conn is None:
        conn = get_connection()
        should_close = True
    else:
        should_close = False

    data_dir = Path("data")
    results = {}

    files = [
        ("shop", "shop.csv"),
        ("users", "users.csv"),
        ("suppliers", "suppliers.csv"),
        ("orders", "orders.csv"),
        ("payments", "payments.csv"),
    ]

    for table, filename in files:
        csv_path = data_dir / filename
        if csv_path.exists():
            results[table] = load_csv(table, csv_path, conn)
        else:
            results[table] = 0

    if should_close:
        conn.close()

    return results


def reset_db() -> None:
    """
    Delete the database file and the test gateway's file, and reinitialize.
    Used for testing and regenerating synthetic data.
    
    Both files go together. Otherwise the gateway would remember payments that the
    new database does not have.
    """
    for path in (get_db_path(), get_gateway_path()):
        if path.exists():
            path.unlink()

    conn = get_connection()
    init_db(conn)
    load_all_data(conn)
    conn.close()


if __name__ == "__main__":
    # Regenerate the database
    print("Resetting database...")
    reset_db()
    print("✓ Database reset complete.")
    
    conn = get_connection()
    cursor = conn.cursor()
    
    cursor.execute("SELECT COUNT(*) FROM users")
    print(f"✓ Users: {cursor.fetchone()[0]}")
    
    cursor.execute("SELECT COUNT(*) FROM suppliers")
    print(f"✓ Suppliers: {cursor.fetchone()[0]}")
    
    cursor.execute("SELECT COUNT(*) FROM orders")
    print(f"✓ Orders: {cursor.fetchone()[0]}")
    
    cursor.execute("SELECT COUNT(*) FROM payments")
    print(f"✓ Payments: {cursor.fetchone()[0]}")
    
    conn.close()
