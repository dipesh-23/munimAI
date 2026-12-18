"""Pytest fixtures for MunimAI tests."""

import pytest
import sqlite3
import tempfile
from pathlib import Path
from src.db import init_db, load_csv
from src.auth import hash_password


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
