"""Pytest fixtures for MunimAI tests."""

import os
import shutil
import sqlite3
import tempfile
from pathlib import Path

import pytest

# These lines must run before anything imports the app.
# load_dotenv() never replaces a variable that already exists, so an empty key
# here keeps the real key in .env out of the tests.
RUN_LIVE = os.environ.get("RUN_LIVE") == "1"
if not RUN_LIVE:
    os.environ["GEMINI_API_KEY"] = ""

# Every test run gets its own database file. No test may touch munimai.db.
_TEST_FOLDER = Path(tempfile.mkdtemp(prefix="munimai-tests-"))
os.environ["MUNIMAI_DB_PATH"] = str(_TEST_FOLDER / "test.db")

from src.db import init_db, load_all_data
from src.auth import hash_password

init_db()
load_all_data()


def pytest_collection_modifyitems(items):
    """Skip every test marked live, unless RUN_LIVE=1."""
    if RUN_LIVE:
        return
    skip_live = pytest.mark.skip(reason="live test: set RUN_LIVE=1 to call Gemini")
    for item in items:
        if "live" in item.keywords:
            item.add_marker(skip_live)


def pytest_unconfigure(config):
    """Delete the temporary database folder at the end of the run."""
    shutil.rmtree(_TEST_FOLDER, ignore_errors=True)


@pytest.fixture
def temp_db():
    """
    Create a temporary in-memory database for testing.
    Returns a connection with row_factory enabled.
    """
    conn = sqlite3.connect(":memory:", check_same_thread=False)
    conn.row_factory = sqlite3.Row
    init_db(conn)
    
    # Load minimal test data
    # Shop
    cursor = conn.cursor()
    cursor.execute("""
        INSERT INTO shop (shop_name, owner_name, weekly_budget, autopay_limit, tolerance_pct, tolerance_abs, confidence_threshold)
        VALUES ('Test Shop', 'Test Owner', 60000, 10000, 0.01, 50, 0.80)
    """)
    
    # User (password = "demo123")
    cursor.execute("""
        INSERT INTO users (email, password_hash, name, language)
        VALUES ('test@example.com', ?, 'Test User', 'en')
    """, (hash_password("demo123"),))
    
    # Suppliers
    cursor.execute("""
        INSERT INTO suppliers (supplier_id, name, account_no, ifsc, upi_id, status)
        VALUES 
            ('SUP001', 'Supplier One', 'FAKE0000012345', 'TEST0001234', 'sup1@okbank', 'active'),
            ('SUP002', 'Supplier Two', 'FAKE0000023456', 'TEST0001235', 'sup2@okbank', 'active')
    """)
    
    # Orders
    cursor.execute("""
        INSERT INTO orders (order_id, supplier_id, item, qty, unit_price, total, order_date, due_date)
        VALUES 
            ('PO-001', 'SUP001', 'Item A', 10, 100, 1000, '2024-01-01', '2024-01-15'),
            ('PO-002', 'SUP002', 'Item B', 5, 200, 1000, '2024-01-02', '2024-01-16')
    """)
    
    # Payment history
    cursor.execute("""
        INSERT INTO payments (supplier_id, invoice_no, amount, invoice_date, paid_at, status)
        VALUES ('SUP001', 'INV-001', 1000, '2024-01-01', '2024-01-02T10:00:00', 'paid')
    """)
    
    conn.commit()
    
    yield conn
    
    conn.close()
