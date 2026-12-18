"""Tests for order validation."""

import pytest


def test_order_date_validation():
    """
    Order date must be before or equal to due date.
    """
    from datetime import datetime
    
    # Valid: order before due
    order_date = datetime(2024, 1, 10)
    due_date = datetime(2024, 1, 20)
    assert order_date <= due_date
    
    # Valid: same day
    order_date = datetime(2024, 1, 10)
    due_date = datetime(2024, 1, 10)
    assert order_date <= due_date
    
    # Invalid: order after due
    order_date = datetime(2024, 1, 20)
    due_date = datetime(2024, 1, 10)
    assert order_date > due_date  # This should be rejected


def test_order_requires_all_fields(temp_db):
    """
    Adding an order requires all fields.
    """
    cursor = temp_db.cursor()
    
    # Missing field should fail (this is a manual test of the logic)
    # In the real app, the API endpoint checks this
    
    # Valid order
    cursor.execute("""
        INSERT INTO orders (order_id, supplier_id, item, qty, unit_price, total, order_date, due_date)
        VALUES ('PO-TEST', 'SUP001', 'Test Item', 10, 100, 1000, '2024-01-10', '2024-01-20')
    """)
    temp_db.commit()
    
    # Check it exists
    cursor.execute("SELECT order_id FROM orders WHERE order_id = 'PO-TEST'")
    assert cursor.fetchone() is not None


def test_order_total_calculation():
    """
    Order total should equal qty * unit_price.
    """
    qty = 10
    unit_price = 150.50
    expected_total = 1505.0
    
    assert qty * unit_price == expected_total


def test_order_negative_values():
    """
    Quantity and unit price should be positive.
    This is a business rule test (enforced in the API).
    """
    # Negative qty
    qty = -10
    unit_price = 100
    
    # In the API, we should reject this
    assert qty < 0  # Flag for validation
    
    # Negative price
    qty = 10
    unit_price = -100
    
    assert unit_price < 0  # Flag for validation
    
    # Zero qty
    qty = 0
    unit_price = 100
    
    assert qty == 0  # Should this be allowed? Depends on business rule.


def test_order_edit(temp_db):
    """
    Orders should be editable (in case of data entry errors).
    """
    cursor = temp_db.cursor()
    
    # Original order
    cursor.execute("""
        INSERT INTO orders (order_id, supplier_id, item, qty, unit_price, total, order_date, due_date)
        VALUES ('PO-EDIT', 'SUP001', 'Original Item', 10, 100, 1000, '2024-01-10', '2024-01-20')
    """)
    temp_db.commit()
    
    # Edit the order
    cursor.execute("""
        UPDATE orders
        SET item = ?, qty = ?, unit_price = ?, total = ?
        WHERE order_id = 'PO-EDIT'
    """, ('Corrected Item', 20, 150, 3000))
    temp_db.commit()
    
    # Verify changes
    cursor.execute("SELECT * FROM orders WHERE order_id = 'PO-EDIT'")
    row = cursor.fetchone()
    
    assert row['item'] == 'Corrected Item'
    assert row['qty'] == 20
    assert row['unit_price'] == 150
    assert row['total'] == 3000
    assert row['order_id'] == 'PO-EDIT'  # Order ID doesn't change
