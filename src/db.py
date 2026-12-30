"""Database setup and CSV loader for MunimAI."""

import sqlite3
import csv
import os
from datetime import datetime
from pathlib import Path
from typing import Optional


def get_db_path() -> Path:
    """
    Return the database file path.

    MUNIMAI_DB_PATH, if set, points the app at another file. The tests use it
    so that they never touch the real munimai.db.
    """
    return Path(os.getenv("MUNIMAI_DB_PATH") or "munimai.db")


def get_connection() -> sqlite3.Connection:
    """
    Get a database connection with row factory enabled.
    Each connection is independent (safe for multi-threaded Flask).
    """
    conn = sqlite3.connect(str(get_db_path()), check_same_thread=False)
    conn.row_factory = sqlite3.Row
    return conn


def _upgrade_invoices(conn: sqlite3.Connection) -> None:
    """
    Add the columns that an older invoices table lacks.

    The database file is copied first. If the copy fails, the error stops the
    start of the app, and nothing has changed.
    """
    present = {row[1] for row in conn.execute("PRAGMA table_info(invoices)")}
    if not present:
        return  # a new database: init_db() creates the full table

    missing = [(name, kind) for name, kind in [("confidence", "REAL"), ("notes", "TEXT")] if name not in present]
    if not missing:
        return

    file_name = conn.execute("PRAGMA database_list").fetchone()[2]
    if file_name:  # empty for a database that lives only in memory
        original = Path(file_name)
        stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
        copy = sqlite3.connect(str(original.with_name(f"{original.stem}.backup-{stamp}.db")))
        try:
            conn.backup(copy)
        finally:
            copy.close()

    for name, kind in missing:
        conn.execute(f"ALTER TABLE invoices ADD COLUMN {name} {kind}")
    conn.commit()


def init_db(conn: Optional[sqlite3.Connection] = None) -> None:
    """
    Create all tables if they don't exist.
    If conn is None, creates a new connection.
    """
    if conn is None:
        conn = get_connection()
        should_close = True
    else:
        should_close = False

    _upgrade_invoices(conn)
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

    # Payment history (seed data for duplicates and "new supplier" check)
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS payments (
            payment_id INTEGER PRIMARY KEY AUTOINCREMENT,
            supplier_id TEXT NOT NULL,
            invoice_no TEXT NOT NULL,
            amount REAL NOT NULL,
            invoice_date TEXT NOT NULL,
            paid_at TEXT NOT NULL,
            status TEXT NOT NULL,
            FOREIGN KEY (supplier_id) REFERENCES suppliers(supplier_id)
        )
    """)

    # Supplier change audit log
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

    # Duplicate invoices tracking (Module 6 - Metrics)
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS duplicate_detections (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            detected_at TEXT NOT NULL,
            duplicate_invoice_id INTEGER NOT NULL,
            duplicate_invoice_no TEXT NOT NULL,
            original_invoice_id INTEGER,
            original_invoice_no TEXT,
            supplier_id TEXT NOT NULL,
            supplier_name TEXT,
            amount REAL NOT NULL,
            match_reason TEXT NOT NULL,
            FOREIGN KEY (duplicate_invoice_id) REFERENCES invoices(invoice_id),
            FOREIGN KEY (original_invoice_id) REFERENCES invoices(invoice_id),
            FOREIGN KEY (supplier_id) REFERENCES suppliers(supplier_id)
        )
    """)

    conn.commit()
    if should_close:
        conn.close()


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

    # Check if table already has data
    cursor.execute(f"SELECT COUNT(*) FROM {table_name}")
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
    Delete the database file and reinitialize.
    Used for testing and regenerating synthetic data.
    """
    db_path = get_db_path()
    if db_path.exists():
        db_path.unlink()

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
