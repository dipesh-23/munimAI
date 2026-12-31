"""MunimAI Flask application."""

from flask import Flask, render_template, request, jsonify, redirect, url_for, make_response, send_from_directory
from datetime import date, datetime
from pathlib import Path
from uuid import uuid4
import logging
import math
import re

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)

from src.audit import entries as audit_entries, record
from src.db import get_connection, init_db, load_all_data
from src.auth import login, get_session_user, delete_session, verify_password, get_user, hash_password
from src.dashboard import rupees, shown
from src.explain import bill_counts, bill_view, latest_bills, money
from src.masking import mask_account, mask_ifsc, mask_text, mask_upi
from src.payment_processor import approve_invoice, finish_after_restart, order_matches, reject_invoice, week_total

# Import RAG functions
from src.rag import get_policy, search as search_policy, found_rule_ids

app = Flask(__name__)
app.config['JSON_AS_ASCII'] = False  # Allow non-ASCII characters in JSON responses

# For templates: {{ value|shown }}, {{ amount|rupees }} and {{ amount|money }} write "Not read" for a missing value
app.jinja_env.filters.update(shown=shown, rupees=rupees, money=money)

SHOP_SETTINGS_MISSING = "Shop settings are missing. Restart the app to load them from data/shop.csv."
BILLS_ON_A_PAGE = 500
UNKNOWN_SUPPLIER = "This supplier is not in your supplier list. Add the supplier first."

# Initialize database on startup. An upgrade that cannot be done safely stops the app here.
init_db()
load_all_data()

# Save test payments that were made but not saved, and hold bills that have no decision yet.
# Each later step tries this again, so a problem here does not have to stop the app.
try:
    finish_after_restart()
except Exception as e:
    logger.error("Finishing old business failed: %s", type(e).__name__)

# Load payment policy on startup (embeds rules once)
logger.info("Loading payment policy...")
try:
    # Use fake embeddings if no API key (for tests)
    import os
    if not os.getenv("GEMINI_API_KEY"):
        logger.warning("No API key found, policy search will be disabled")
        policy_rules = []
    else:
        policy_rules = get_policy()
        logger.info("Policy loaded: %d rules", len(policy_rules))
except Exception as e:
    logger.error("Failed to load policy: %s", e, exc_info=True)
    policy_rules = []


def get_current_user():
    """
    Get the current logged-in user from the session cookie.
    Returns email if logged in, None otherwise.
    """
    session_id = request.cookies.get("session_id")
    if not session_id:
        return None

    conn = get_connection()
    email = get_session_user(conn, session_id)
    conn.close()

    return email


def require_login():
    """
    Decorator-like check: returns redirect to login if not authenticated.
    Use in routes like:
        user = get_current_user()
        if not user:
            return redirect(url_for('login_page'))
    """
    pass  # This is a manual check in each route


def password_is_right(conn, user, password, **about):
    """
    Check the owner's password again. A wrong one leaves an audit entry.
    
    about: which bill or supplier it was for, in the fields of record()
    """
    row = conn.execute("SELECT password_hash FROM users WHERE email = ?", (user,)).fetchone()
    if row and verify_password(password, row["password_hash"]):
        return True
    record(conn, "password_refused", actor=user, **about)
    conn.commit()
    return False


def supplier_on_file(conn, supplier_id):
    """The supplier number if it is in the supplier list, otherwise None."""
    row = conn.execute("SELECT supplier_id FROM suppliers WHERE supplier_id = ?", (supplier_id,)).fetchone()
    return row["supplier_id"] if row else None


def posted():
    """The JSON object that was sent, or an empty one."""
    data = request.get_json(silent=True)
    return data if isinstance(data, dict) else {}


def text_of(data, name):
    """One sent value as text without spaces around it. Anything that is not text counts as empty."""
    value = data.get(name)
    return value.strip() if isinstance(value, str) else ""


def next_number(conn, table, column, prefix):
    """The next free number, such as SUP009 after SUP008."""
    used = [re.fullmatch(prefix + r"(\d+)", row[0]) for row in conn.execute(f"SELECT {column} FROM {table}")]
    return f"{prefix}{max([int(number.group(1)) for number in used if number], default=0) + 1:03d}"


# ============================================================
# Routes: Authentication
# ============================================================

@app.route("/")
def index():
    user = get_current_user()
    if not user:
        return redirect(url_for("login_page"))
    return redirect(url_for("dashboard"))


@app.route("/login", methods=["GET"])
def login_page():
    return render_template("login.html")


@app.route("/api/login", methods=["POST"])
def api_login():
    data = request.json
    email = data.get("email", "").strip()
    password = data.get("password", "")

    if not email or not password:
        return jsonify({"error": "Email and password required"}), 400

    conn = get_connection()
    try:
        session_id = login(conn, email, password)
    finally:
        conn.close()

    if not session_id:
        return jsonify({"error": "Invalid email or password"}), 401

    # Set session cookie
    resp = make_response(jsonify({"success": True}))
    resp.set_cookie("session_id", session_id, httponly=True, max_age=24*60*60)  # 24 hours
    return resp


@app.route("/api/logout", methods=["POST"])
def api_logout():
    session_id = request.cookies.get("session_id")
    if session_id:
        conn = get_connection()
        try:
            delete_session(conn, session_id)
        finally:
            conn.close()

    resp = make_response(jsonify({"success": True}))
    resp.set_cookie("session_id", "", expires=0)
    return resp


# ============================================================
# Routes: Suppliers
# ============================================================

@app.route("/suppliers")
def suppliers_page():
    user = get_current_user()
    if not user:
        return redirect(url_for("login_page"))

    return render_template("suppliers.html")


@app.route("/settings")
def settings_page():
    user = get_current_user()
    if not user:
        return redirect(url_for("login_page"))

    return render_template("settings.html")


@app.route("/audit")
def audit_page():
    user = get_current_user()
    if not user:
        return redirect(url_for("login_page"))

    conn = get_connection()
    try:
        entries = audit_entries(conn)
    finally:
        conn.close()

    return render_template("audit.html", entries=entries)


@app.route("/api/settings", methods=["GET"])
def api_get_settings():
    user = get_current_user()
    if not user:
        return jsonify({"error": "Not logged in"}), 401

    conn = get_connection()
    cursor = conn.cursor()
    
    try:
        cursor.execute("SELECT * FROM shop LIMIT 1")
        row = cursor.fetchone()
        
        if row:
            settings = dict(row)
        else:
            return jsonify({"error": SHOP_SETTINGS_MISSING}), 500
        
        return jsonify({
            "success": True,
            "settings": settings
        })
    
    finally:
        conn.close()


@app.route("/api/settings/autopay", methods=["POST"])
def api_update_autopay_limit():
    user = get_current_user()
    if not user:
        return jsonify({"error": "Not logged in"}), 401

    data = request.json
    autopay_limit = data.get("autopay_limit")
    
    if autopay_limit is None or autopay_limit < 0:
        return jsonify({"error": "Invalid autopay limit"}), 400
    
    conn = get_connection()
    cursor = conn.cursor()
    
    try:
        # There is one shop row. If it is missing, say so: never invent the other limits.
        before = cursor.execute("SELECT autopay_limit FROM shop LIMIT 1").fetchone()
        if before is None:
            return jsonify({"error": SHOP_SETTINGS_MISSING}), 500
        cursor.execute("UPDATE shop SET autopay_limit = ?", (autopay_limit,))
        record(conn, "settings_change", actor=user, field="autopay_limit", amount=autopay_limit,
               earlier_amount=before["autopay_limit"])
        
        conn.commit()
        
        logger.info(f"Autopay limit updated to ₹{autopay_limit} by {user}")
        
        # Saving a limit never changes an invoice. Only decide_payment() decides,
        # and only the owner approves an invoice that is held.
        return jsonify({
            "success": True,
            "autopay_limit": autopay_limit,
            "message": "Limit saved. Invoices that are already held stay held until you approve them."
        })
    
    except Exception as e:
        logger.error(f"Failed to update autopay limit: {e}")
        conn.rollback()
        return jsonify({"error": str(e)}), 500
    
    finally:
        conn.close()


@app.route("/api/settings/budget", methods=["POST"])
def api_update_weekly_budget():
    user = get_current_user()
    if not user:
        return jsonify({"error": "Not logged in"}), 401

    data = request.json
    weekly_budget = data.get("weekly_budget")
    
    if weekly_budget is None or weekly_budget < 0:
        return jsonify({"error": "Invalid weekly budget"}), 400
    
    conn = get_connection()
    cursor = conn.cursor()
    
    try:
        # There is one shop row. If it is missing, say so: never invent the other limits.
        before = cursor.execute("SELECT weekly_budget FROM shop LIMIT 1").fetchone()
        if before is None:
            return jsonify({"error": SHOP_SETTINGS_MISSING}), 500
        cursor.execute("UPDATE shop SET weekly_budget = ?", (weekly_budget,))
        record(conn, "settings_change", actor=user, field="weekly_budget", amount=weekly_budget,
               earlier_amount=before["weekly_budget"])
        
        conn.commit()
        
        logger.info(f"Weekly budget updated to ₹{weekly_budget} by {user}")
        
        return jsonify({
            "success": True,
            "weekly_budget": weekly_budget
        })
    
    except Exception as e:
        logger.error(f"Failed to update weekly budget: {e}")
        conn.rollback()
        return jsonify({"error": str(e)}), 500
    
    finally:
        conn.close()


@app.route("/api/suppliers", methods=["GET"])
def api_get_suppliers():
    """Get all suppliers with masked bank details."""
    user = get_current_user()
    if not user:
        return jsonify({"error": "Not logged in"}), 401

    conn = get_connection()
    cursor = conn.cursor()
    cursor.execute("SELECT supplier_id, name, account_no, ifsc, upi_id, status FROM suppliers ORDER BY name")
    rows = cursor.fetchall()
    conn.close()

    suppliers = []
    for row in rows:
        suppliers.append({
            "supplier_id": row["supplier_id"],
            "name": row["name"],
            "account_masked": mask_account(row["account_no"]),
            "ifsc_masked": mask_ifsc(row["ifsc"]),
            "upi_masked": mask_upi(row["upi_id"]) if row["upi_id"] else "",
            "status": row["status"],
        })

    return jsonify({"success": True, "suppliers": suppliers})


@app.route("/api/suppliers/<supplier_id>/details", methods=["POST"])
def api_get_supplier_details(supplier_id):
    """
    Get full supplier details including unmasked bank details.
    Requires password verification for security.
    """
    user = get_current_user()
    if not user:
        return jsonify({"error": "Not logged in"}), 401

    data = request.json
    password = data.get("password", "")

    if not password:
        return jsonify({"error": "Password required to view full details"}), 400

    conn = get_connection()
    try:
        if not password_is_right(conn, user, password, supplier_id=supplier_on_file(conn, supplier_id)):
            return jsonify({"error": "Incorrect password"}), 401

        # Get full supplier details
        supplier_row = conn.execute("""
            SELECT supplier_id, name, account_no, ifsc, upi_id, status
            FROM suppliers
            WHERE supplier_id = ?
        """, (supplier_id,)).fetchone()

        if not supplier_row:
            return jsonify({"error": "Supplier not found"}), 404

        # Saved before the details leave the server. If it cannot be saved, nothing is shown.
        record(conn, "bank_details_viewed", actor=user, supplier_id=supplier_row["supplier_id"])
        conn.commit()
    finally:
        conn.close()

    return jsonify({
        "success": True,
        "supplier": {
            "supplier_id": supplier_row["supplier_id"],
            "name": supplier_row["name"],
            "account_no": supplier_row["account_no"],  # Full account number
            "ifsc": supplier_row["ifsc"],
            "upi_id": supplier_row["upi_id"] or "",
            "status": supplier_row["status"],
        }
    })


def supplier_problem(name, account_no, ifsc, upi_id):
    """What is wrong with these supplier details, or None."""
    if not name:
        return "Enter the supplier's name."
    if not re.fullmatch(r"[A-Z0-9]{6,20}", account_no):
        return "The account number must have 6 to 20 letters or digits, without spaces."
    if not re.fullmatch(r"[A-Z]{4}0[A-Z0-9]{6}", ifsc):
        return "The IFSC must have 4 letters, a zero, and 6 letters or digits, such as TEST0001234."
    if upi_id and not re.fullmatch(r"[\w.\-]+@[A-Za-z]+", upi_id):
        return "The UPI ID must look like name@bank."
    return None


@app.route("/api/suppliers", methods=["POST"])
def api_edit_supplier():
    """
    Add or edit a supplier.
    Requires password re-entry and writes an audit log.
    """
    user = get_current_user()
    if not user:
        return jsonify({"error": "Not logged in"}), 401

    data = posted()
    supplier_id, name = text_of(data, "supplier_id"), text_of(data, "name")
    account_no, ifsc = text_of(data, "account_no").upper(), text_of(data, "ifsc").upper()
    upi_id, password = text_of(data, "upi_id"), data.get("password")

    if not password or not isinstance(password, str):
        return jsonify({"error": "Password required to change supplier details"}), 400
    problem = supplier_problem(name, account_no, ifsc, upi_id)
    if problem:
        return jsonify({"error": problem}), 400

    conn = get_connection()
    cursor = conn.cursor()
    try:
        if not password_is_right(conn, user, password, supplier_id=supplier_on_file(conn, supplier_id)):
            return jsonify({"error": "Incorrect password"}), 401

        # Two suppliers with one name could not be told apart on a bill
        same_name = conn.execute("SELECT supplier_id FROM suppliers WHERE LOWER(TRIM(name)) = ? AND supplier_id != ?",
                                 (name.lower(), supplier_id)).fetchone()
        if same_name:
            return jsonify({"error": f"{same_name['supplier_id']} already has this name."}), 400
        supplier_id = supplier_id or next_number(conn, "suppliers", "supplier_id", "SUP")

        # Check if editing or adding
        cursor.execute("SELECT * FROM suppliers WHERE supplier_id = ?", (supplier_id,))
        existing = cursor.fetchone()

        if existing:
            # One audit entry for each changed detail. record() masks the bank details.
            new_values = {"name": name, "account_no": account_no, "ifsc": ifsc, "upi_id": upi_id}
            for field, new in new_values.items():
                old = existing[field] or ""
                if old != new:
                    record(conn, "supplier_change", actor=user, supplier_id=supplier_id, field=field,
                           old_value=old, new_value=new)

            # Update supplier
            cursor.execute(
                """
                UPDATE suppliers
                SET name = ?, account_no = ?, ifsc = ?, upi_id = ?
                WHERE supplier_id = ?
                """,
                (name, account_no, ifsc, upi_id or None, supplier_id),
            )
        else:
            # Adding new supplier
            cursor.execute(
                """
                INSERT INTO suppliers (supplier_id, name, account_no, ifsc, upi_id, status)
                VALUES (?, ?, ?, ?, ?, 'active')
                """,
                (supplier_id, name, account_no, ifsc, upi_id or None),
            )
            record(conn, "supplier_change", actor=user, supplier_id=supplier_id, field="created", new_value=name)

        conn.commit()
    finally:
        conn.close()

    return jsonify({"success": True, "supplier_id": supplier_id})


@app.route("/api/suppliers/audit", methods=["GET"])
def api_supplier_audit():
    """Get supplier change audit log."""
    user = get_current_user()
    if not user:
        return jsonify({"error": "Not logged in"}), 401

    conn = get_connection()
    try:
        changes = [entry for entry in audit_entries(conn) if entry["event"] == "supplier_change"]
    finally:
        conn.close()

    return jsonify([{
        "changed_at": entry["at"],
        "supplier_id": entry["supplier_id"],
        "field": entry["field"],
        "old_masked": entry["old_value"],
        "new_masked": entry["new_value"],
        "changed_by": entry["actor"],
    } for entry in changes[:50]])


@app.route("/api/audit-log", methods=["GET"])
def api_get_audit_log():
    """Get every audit entry, the newest first, with its time in India."""
    user = get_current_user()
    if not user:
        return jsonify({"error": "Not logged in"}), 401

    conn = get_connection()
    try:
        return jsonify({"success": True, "logs": audit_entries(conn)})
    finally:
        conn.close()


@app.route("/api/invoices", methods=["GET"])
def api_get_invoices():
    """Get all invoices with their status."""
    user = get_current_user()
    if not user:
        return jsonify({"error": "Not logged in"}), 401

    conn = get_connection()
    cursor = conn.cursor()
    
    try:
        cursor.execute("""
            SELECT invoice_id, supplier_name, invoice_no, amount, invoice_date, 
                   decision, matched_order_id, payment_status, paid_at, checks
            FROM invoices
            ORDER BY uploaded_at DESC
        """)
        
        rows = cursor.fetchall()
        invoices = [dict(row) for row in rows]
        for invoice in invoices:
            # The saved order may be only the closest one, so say whether it fits
            invoice["order_matches"] = order_matches(invoice.pop("checks"))
        
        return jsonify({
            "success": True,
            "invoices": invoices
        })
    
    finally:
        conn.close()


@app.route("/api/metrics/duplicates", methods=["GET"])
def api_get_duplicate_metrics():
    """Get duplicate detection statistics."""
    user = get_current_user()
    if not user:
        return jsonify({"error": "Not logged in"}), 401
    
    try:
        from src.duplicate_tracker import get_duplicate_stats
        stats = get_duplicate_stats()
        
        logger.info(f"Duplicate stats requested: {stats}")
        
        return jsonify({
            "success": True,
            **stats
        })
    
    except Exception as e:
        logger.error(f"Error getting duplicate metrics: {e}", exc_info=True)
        return jsonify({
            "success": False,
            "error": str(e),
            "total_count": 0,
            "total_amount_blocked": 0
        }), 500


@app.route("/test-api")
def test_api_page():
    """Test page for API endpoints."""
    return send_from_directory(".", "test_api.html")
@app.route("/api/invoices/audit", methods=["GET"])
def api_invoice_audit():
    """Get the audit entries that belong to an invoice, the newest first."""
    user = get_current_user()
    if not user:
        return jsonify({"error": "Not logged in"}), 401

    conn = get_connection()
    try:
        logs = [entry for entry in audit_entries(conn) if entry["invoice_id"] is not None]
        return jsonify({"success": True, "logs": logs})
    finally:
        conn.close()


# ============================================================
# Routes: Purchase Orders
# ============================================================

@app.route("/orders")
def orders_page():
    user = get_current_user()
    if not user:
        return redirect(url_for("login_page"))
    
    return render_template("orders.html")


@app.route("/api/orders", methods=["GET"])
def api_get_orders():
    user = get_current_user()
    if not user:
        return jsonify({"error": "Not logged in"}), 401

    conn = get_connection()
    cursor = conn.cursor()
    cursor.execute(
        """
        SELECT o.order_id, o.supplier_id, s.name as supplier_name, o.item, o.qty, o.unit_price, o.total, o.order_date, o.due_date
        FROM orders o
        JOIN suppliers s ON o.supplier_id = s.supplier_id
        ORDER BY o.order_date DESC
        """
    )
    rows = cursor.fetchall()
    conn.close()

    orders = [dict(row) for row in rows]
    return jsonify({"success": True, "orders": orders})


def read_order(data):
    """The sent order details as (values, None), or (None, what is wrong with them)."""
    supplier_id, item = text_of(data, "supplier_id"), text_of(data, "item")
    if not supplier_id:
        return None, "Choose a supplier."
    if not item:
        return None, "Enter the item."
    try:
        qty, unit_price = float(data.get("qty")), float(data.get("unit_price"))
    except (TypeError, ValueError):
        return None, "The quantity and the price must be numbers."
    if not (math.isfinite(qty) and qty > 0 and qty == int(qty)):
        return None, "The quantity must be a whole number above zero."
    if not (math.isfinite(unit_price) and unit_price > 0 and math.isfinite(qty * unit_price)):
        return None, "The price must be above zero."
    total = round(qty * unit_price, 2)
    if total <= 0:
        return None, "The order total must be above zero."
    try:
        order_date, due_date = date.fromisoformat(text_of(data, "order_date")), date.fromisoformat(text_of(data, "due_date"))
    except ValueError:
        return None, "Enter both dates."
    if order_date > due_date:
        return None, "Order date cannot be after due date"
    return (supplier_id, item, int(qty), unit_price, total, order_date.isoformat(), due_date.isoformat()), None


@app.route("/api/orders", methods=["POST"])
def api_add_order():
    """Add a new purchase order."""
    user = get_current_user()
    if not user:
        return jsonify({"error": "Not logged in"}), 401

    data = posted()
    values, problem = read_order(data)
    if problem:
        return jsonify({"error": problem}), 400
    supplier_id, item, qty, unit_price, total, order_date, due_date = values
    order_id = text_of(data, "order_id")

    conn = get_connection()
    cursor = conn.cursor()
    try:
        order_id = order_id or next_number(conn, "orders", "order_id", "PO-")
        # Check if order_id already exists
        cursor.execute("SELECT order_id FROM orders WHERE order_id = ?", (order_id,))
        if cursor.fetchone():
            return jsonify({"error": "Order ID already exists"}), 400
        if not supplier_on_file(conn, supplier_id):
            return jsonify({"error": UNKNOWN_SUPPLIER}), 400

        cursor.execute(
            """
            INSERT INTO orders (order_id, supplier_id, item, qty, unit_price, total, order_date, due_date)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (order_id, supplier_id, item, qty, unit_price, total, order_date, due_date),
        )
        record(conn, "order_change", actor=user, order_id=order_id, supplier_id=supplier_id, field="created", amount=total)
        conn.commit()
    finally:
        conn.close()

    return jsonify({"success": True, "order_id": order_id, "total": total})


@app.route("/api/orders/<order_id>", methods=["PUT"])
def api_edit_order(order_id):
    """Edit an existing purchase order."""
    user = get_current_user()
    if not user:
        return jsonify({"error": "Not logged in"}), 401

    values, problem = read_order(posted())
    if problem:
        return jsonify({"error": problem}), 400
    supplier_id, item, qty, unit_price, total, order_date, due_date = values

    conn = get_connection()
    cursor = conn.cursor()
    try:
        # Check if order exists
        cursor.execute("SELECT total FROM orders WHERE order_id = ?", (order_id,))
        before = cursor.fetchone()
        if not before:
            return jsonify({"error": "Order not found"}), 404
        if not supplier_on_file(conn, supplier_id):
            return jsonify({"error": UNKNOWN_SUPPLIER}), 400

        cursor.execute(
            """
            UPDATE orders
            SET supplier_id = ?, item = ?, qty = ?, unit_price = ?, total = ?, order_date = ?, due_date = ?
            WHERE order_id = ?
            """,
            (supplier_id, item, qty, unit_price, total, order_date, due_date, order_id),
        )
        record(conn, "order_change", actor=user, order_id=order_id, supplier_id=supplier_id, field="changed",
               amount=total, earlier_amount=before["total"])
        conn.commit()
    finally:
        conn.close()

    return jsonify({"success": True, "order_id": order_id, "total": total})


@app.route("/api/orders/match", methods=["POST"])
def api_match_invoice_to_order():
    """
    Show which purchase order would be chosen for these invoice details.
    It uses the same function as an upload, and saves nothing.
    """
    user = get_current_user()
    if not user:
        return jsonify({"error": "Not logged in"}), 401

    from src.order_matcher import choose_order
    from src.supplier_matcher import find_matching_suppliers

    data = request.json
    supplier_name = data.get("supplier_name", "").strip()
    invoice_amount = data.get("invoice_amount")
    invoice_date = data.get("invoice_date", "").strip()
    supplier_id = data.get("supplier_id", "").strip() or None

    if not all([supplier_name, invoice_amount, invoice_date]):
        return jsonify({"error": "supplier_name, invoice_amount, and invoice_date are required"}), 400

    try:
        invoice_amount = float(invoice_amount)
    except (ValueError, TypeError):
        return jsonify({"error": "Invalid amount"}), 400

    if not supplier_id:
        suppliers = find_matching_suppliers(supplier_name)
        supplier_id = suppliers[0]["supplier_id"] if suppliers else None

    # One order or none. "fits" and "already_billed" say how good the choice is.
    return jsonify({
        "success": True,
        "order": choose_order(supplier_id, invoice_amount, invoice_date)
    })


@app.route("/api/orders/<order_id>/invoices", methods=["GET"])
def api_get_order_invoices(order_id):
    """
    Get all invoices linked to a specific order.
    """
    user = get_current_user()
    if not user:
        return jsonify({"error": "Not logged in"}), 401

    conn = get_connection()
    cursor = conn.cursor()
    
    try:
        cursor.execute("""
            SELECT invoice_id, invoice_no, supplier_name, amount, invoice_date, 
                   decision, payment_status, uploaded_at
            FROM invoices
            WHERE matched_order_id = ?
            ORDER BY uploaded_at DESC
        """, (order_id,))
        
        rows = cursor.fetchall()
        invoices = [dict(row) for row in rows]
        
        return jsonify({
            "success": True,
            "order_id": order_id,
            "invoices": invoices,
            "count": len(invoices)
        })
    
    finally:
        conn.close()


def answer_after_password(invoice_id, action, what):
    """
    Approve or reject a bill: check the login and the password, then do the action.
    The password is checked first, because it is slow and nobody else should wait for it.
    """
    user = get_current_user()
    if not user:
        return jsonify({"error": "Not logged in"}), 401

    data = request.get_json()
    password = data.get("password", "") if data else ""
    if not password:
        return jsonify({"error": f"Password required to {what} invoice"}), 400

    conn = get_connection()
    try:
        on_file = conn.execute("SELECT invoice_id FROM invoices WHERE invoice_id = ?", (invoice_id,)).fetchone()
        if not password_is_right(conn, user, password, invoice_id=on_file["invoice_id"] if on_file else None):
            return jsonify({"error": "Incorrect password"}), 401
    finally:
        conn.close()

    result = action(invoice_id, user)
    status = result.pop("status")
    return jsonify({"success": status == 200, "invoice_id": invoice_id, **result}), status


@app.route("/api/invoices/<int:invoice_id>/confirm-flagged", methods=["POST"])
def api_confirm_flagged_invoice(invoice_id):
    """
    Approve a held invoice. It is paid in test mode and moves to Done.
    Requires password re-entry for security.
    """
    return answer_after_password(invoice_id, approve_invoice, "approve")


@app.route("/api/invoices/<int:invoice_id>/reject", methods=["POST"])
def api_reject_invoice(invoice_id):
    """
    Reject a held invoice. The record and its file stay.
    Requires password re-entry for security.
    """
    return answer_after_password(invoice_id, reject_invoice, "reject")


# ============================================================
# Routes: Chat (placeholder until Module 1)
# ============================================================

@app.route("/chat")
def chat_page():
    user = get_current_user()
    if not user:
        return redirect(url_for("login_page"))

    return render_template("chat.html")


@app.route("/api/chat", methods=["POST"])
def api_chat():
    user = get_current_user()
    if not user:
        return jsonify({"error": "Not logged in"}), 401

    data = request.json
    message = data.get("message", "").strip()
    
    if not message:
        return jsonify({"error": "Message cannot be empty"}), 400
    
    # Get user details for language preference
    conn = get_connection()
    user_data = get_user(conn, user)
    conn.close()
    
    if not user_data:
        return jsonify({"error": "User not found"}), 404
    
    # Build system instruction with language preference
    language_map = {"en": "English", "hi": "Hindi", "mr": "Marathi"}
    language = language_map.get(user_data["language"], "English")
    
    system_instruction = (
        f"You are MunimAI, a specialized payment assistant for {user_data['name']}, owner of Gupta General Stores. "
        f"\n\nYou help ONLY with:\n"
        f"- Payment policies and rules (budgets, limits, approval processes)\n"
        f"- Supplier invoices and purchase orders\n"
        f"- Duplicate detection and verification\n"
        f"- Auto-pay eligibility and conditions\n"
        f"- Weekly budgets and spending limits\n"
        f"\nIf asked about ANYTHING ELSE (weather, news, general knowledge, sports, entertainment, etc.), "
        f"politely say: 'I specialize in payment management. Please ask about invoices, suppliers, budgets, or payment rules.'\n"
        f"\nBe helpful and detailed when answering payment-related questions. Reply in {language}."
    )
    
    # Check if question is about payment policy - add context if needed
    policy_keywords = ["rule", "policy", "PAY-", "AUTO-"]
    is_policy_question = any(keyword.lower() in message.lower() for keyword in policy_keywords)
    
    if is_policy_question and policy_rules:
        try:
            # Search for relevant rules
            results = search_policy(message, policy_rules, top_k=3, use_fake=False)
            
            if results:
                policy_context = "\n\n**Payment Policy Rules:**\n\n"
                for rule_id, text, score in results:
                    policy_context += f"### {rule_id}\n{text}\n\n"
                
                system_instruction += policy_context
                system_instruction += (
                    f"\nWhen answering, cite the specific rule IDs (e.g., 'According to PAY-004...') "
                    f"if they are relevant to the question."
                )
        except Exception as e:
            logger.error("Policy search failed: %s", e)
    
    # Use agent (includes guard + tool access)
    import time
    from src.agent import answer
    
    start_time = time.time()
    
    try:
        result = answer(
            message=message,
            asker=user,  # Authenticated user
            system_instruction=system_instruction,
        )
        
        latency = round(time.time() - start_time, 2)
        
        # Extract which rules the AI actually cited in its response
        import re
        actually_cited = []
        rule_pattern = r'\b(PAY-\d{3}|AUTO-\d{3})\b'
        matches = re.findall(rule_pattern, result["reply"])
        if matches:
            actually_cited = sorted(set(matches))
        
        return jsonify({
            "reply": result["reply"],
            "tokens": result.get("tokens", 0),
            "seconds": latency,
            "cited_rules": actually_cited if actually_cited else None,
            "ai_calls": result.get("ai_calls", 0),
            "tool_calls": result.get("tool_calls", 0),
        })
    
    except Exception as e:
        latency = round(time.time() - start_time, 2)
        
        # Log the full error for debugging
        logger.error(f"Chat error: {type(e).__name__}: {str(e)}", exc_info=True)
        
        # Return user-friendly error
        error_msg = str(e) if any(word in str(e).lower() for word in ["unavailable", "service", "quota"]) else "AI service error. Please try again."
        
        return jsonify({
            "reply": error_msg,
            "tokens": 0,
            "seconds": latency,
        })


@app.route("/api/chat-upload-invoice", methods=["POST"])
def api_chat_upload_invoice():
    """
    Handle invoice upload from chat interface.
    
    The file and a record are kept whatever goes wrong with the reading. The reply
    never contains the free text on the bill (notes) or the text of an error.
    """
    user = get_current_user()
    if not user:
        return jsonify({"error": "Not logged in"}), 401
    
    # Check if file was uploaded
    if "invoice_file" not in request.files:
        return jsonify({"error": "No file uploaded"}), 400
    
    file = request.files["invoice_file"]
    user_message = request.form.get("user_message", "")
    
    if file.filename == "":
        return jsonify({"error": "No file selected"}), 400
    
    # Validate file extension
    allowed_extensions = {".jpg", ".jpeg", ".png", ".webp", ".pdf"}
    file_ext = Path(file.filename).suffix.lower()
    
    if file_ext not in allowed_extensions:
        return jsonify({
            "error": f"Invalid file type. Allowed: {', '.join(allowed_extensions)}"
        }), 400
    
    # Save uploaded file
    from src.invoice_reader import read_invoice
    from src.supplier_matcher import find_matching_suppliers
    from src.payment_processor import process_confirmed_invoice
    
    uploads_dir = Path("uploads")
    uploads_dir.mkdir(exist_ok=True)
    
    # Generate unique filename. The random part keeps two uploads in the same second apart.
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    safe_filename = f"{timestamp}_{uuid4().hex[:8]}_{Path(file.filename).name}"
    file_path = uploads_dir / safe_filename
    
    try:
        file.save(str(file_path))
        logger.info(f"Saved invoice file from chat: {file_path}")
        
        # Step 1: Read the invoice. A record is saved even if the reading failed.
        result = read_invoice(str(file_path), uploaded_by=user)
        invoice_id = result["invoice_id"]
        invoice_data = result["data"] or {}
        
        # Step 2: Auto-match supplier (EXACT MATCH ONLY - no fuzzy matching)
        matching_suppliers = find_matching_suppliers(invoice_data.get("supplier_name"), threshold=1.0)
        supplier_id = matching_suppliers[0]["supplier_id"] if matching_suppliers else None
        
        # Step 3: Auto-confirm invoice (since it's from chat)
        conn = get_connection()
        cursor = conn.cursor()
        
        try:
            cursor.execute("""
                UPDATE invoices
                SET supplier_id = ?,
                    owner_confirmed = 1,
                    confirmed_at = ?
                WHERE invoice_id = ?
            """, (
                supplier_id,
                datetime.utcnow().isoformat(),
                invoice_id
            ))
            
            conn.commit()
            logger.info(f"Auto-confirmed invoice {invoice_id} from chat by {user}")
            
        finally:
            conn.close()
        
        # Step 4: Choose the order and decide. The engine decides, and saves both.
        decision_result = process_confirmed_invoice(invoice_id)
        
        response = {
            "success": True,
            "invoice_id": invoice_id,
            "data": {**{field: invoice_data.get(field) for field in ("invoice_date", "amount", "language", "confidence")},
                     **{field: mask_text(invoice_data.get(field)) for field in ("supplier_name", "invoice_no")}},
            "matched_order_id": decision_result["matched_order_id"],
            "decision": decision_result["decision"],
            "decided_by": decision_result["decided_by"],
            "reason": decision_result["reason"],
            "matched_supplier": {field: matching_suppliers[0][field] for field in ("supplier_id", "name")} if matching_suppliers else None,
            "problem": result["problem"],
            "message": "Invoice processed successfully"
        }
        
        # A sentence for the owner. The chat page shows "message" if there is a "problem".
        explanation = decision_result["explanation"]
        first = decision_result["earlier_invoice_id"]
        if decision_result["decision"] == "blocked":
            response["is_duplicate"] = True
            response["message"] = (
                f"This bill is a duplicate of {f'invoice #{first}' if first else 'an earlier payment'}. "
                f"It is saved as invoice #{invoice_id} and Blocked. It will not be paid."
            )
        elif result["problem"]:
            response["message"] = (
                f"{result['problem']} The file is saved as invoice #{invoice_id}, waiting for your review."
            )
        elif not decision_result["success"]:
            logger.error(f"No decision was made for invoice {invoice_id}")
            response["problem"] = decision_result["error"]
            response["message"] = f"The file is saved as invoice #{invoice_id}, but no decision could be made."
        elif explanation != decision_result["reason"]:
            response["problem"] = response["message"] = explanation
        
        # The same view of the bill as on every page
        response["bill"] = saved_bill(invoice_id)
        return jsonify(response)
        
    except Exception as e:
        # The file is kept. Only the type of the error is logged, because its text may
        # contain something from the invoice.
        logger.error(f"Invoice upload from chat failed: {type(e).__name__}")
        return jsonify({
            "error": "The invoice could not be processed. The file is kept.",
            "success": False
        }), 500


# ============================================================
# Routes: Invoice Upload (Phase 1)
# ============================================================

@app.route("/invoices")
def invoices_page():
    """All bills, newest first, with a tab for each status."""
    user = get_current_user()
    if not user:
        return redirect(url_for("login_page"))
    
    conn = get_connection()
    try:
        bills, counts = latest_bills(conn, BILLS_ON_A_PAGE), bill_counts(conn)
    finally:
        conn.close()
    
    tabs = [("all", "All"), ("paid", "Paid"), ("waiting", "Waiting"), ("blocked", "Blocked"), ("rejected", "Rejected")]
    return render_template("invoices.html", bills=bills, counts=counts, tabs=tabs)


def saved_bill(invoice_id):
    """What may be shown for one bill, or None if there is no such bill."""
    conn = get_connection()
    try:
        row = conn.execute("SELECT * FROM invoices WHERE invoice_id = ?", (invoice_id,)).fetchone()
        return bill_view(conn, dict(row)) if row else None
    finally:
        conn.close()


def bill_page(template, invoice_id):
    """One bill on a page, or on a part of a page."""
    if not get_current_user():
        return redirect(url_for("login_page"))
    bill = saved_bill(invoice_id)
    return render_template(template, bill=bill) if bill else ("Invoice not found", 404)


@app.route("/upload-invoice")
def upload_invoice_page():
    """Pick a file. The page then shows what was read, the seven checks and the decision."""
    if not get_current_user():
        return redirect(url_for("login_page"))
    return render_template("upload_invoice.html")


@app.route("/invoice/<int:invoice_id>")
def invoice_detail_page(invoice_id):
    """One bill with its checks, its order and the buttons for the owner."""
    return bill_page("invoice_detail.html", invoice_id)


@app.route("/invoice/<int:invoice_id>/result")
def invoice_result_part(invoice_id):
    """The same bill without the frame of the page, for the upload page."""
    return bill_page("_result.html", invoice_id)


@app.route("/invoice/<int:invoice_id>/failed-checks")
def invoice_failed_checks_part(invoice_id):
    """The failed checks of a bill, for the approve box."""
    return bill_page("_failed_checks.html", invoice_id)


@app.route("/invoice-result")
def invoice_result_page():
    """The old address of the upload page, which now shows the result too."""
    user = get_current_user()
    if not user:
        return redirect(url_for("login_page"))
    
    return render_template("upload_invoice.html")


# ============================================================
# Routes: Dashboard (Module 6)
# ============================================================

@app.route("/dashboard")
def dashboard():
    user = get_current_user()
    if not user:
        return redirect(url_for("login_page"))
    
    from zoneinfo import ZoneInfo
    from src.dashboard import weekly_summary
    
    today = datetime.now(ZoneInfo("Asia/Kolkata"))
    conn = get_connection()
    try:
        config = conn.execute("SELECT * FROM shop LIMIT 1").fetchone()
        week = week_total(conn, today)  # the same total as the engine uses
        bills, counts = latest_bills(conn, 8), bill_counts(conn)
    finally:
        conn.close()
    
    # Every number on this page comes from the database
    summary = weekly_summary(week["payments"], week["held"], dict(config) if config else {}, today)
    return render_template("dashboard.html", summary=summary, bills=bills, counts=counts)


@app.route("/api/dashboard/export")
def api_export_dashboard():
    """Export dashboard data in CSV, Excel, or PDF format."""
    user = get_current_user()
    if not user:
        return jsonify({"error": "Not logged in"}), 401
    
    import io
    from datetime import datetime
    from zoneinfo import ZoneInfo
    
    # Get parameters
    export_format = request.args.get("format", "csv").lower()
    week_start = request.args.get("week_start", "")
    week_end = request.args.get("week_end", "")
    include_charts = request.args.get("include_charts", "false") == "true"
    
    # Get dashboard data
    from src.dashboard import (
        weekly_summary,
        get_held_invoices,
        get_blocked_invoices,
        get_recent_payments
    )
    
    ist = ZoneInfo("Asia/Kolkata")
    today = datetime.now(ist)
    
    held_invoices = get_held_invoices()
    blocked_invoices = get_blocked_invoices()
    recent_activity = get_recent_payments(limit=50)
    
    conn = get_connection()
    cursor = conn.cursor()
    cursor.execute("SELECT * FROM shop LIMIT 1")
    config_row = cursor.fetchone()
    week = week_total(conn, today)  # the same total as the engine uses
    conn.close()
    
    config = dict(config_row) if config_row else {}
    summary = weekly_summary(week["payments"], week["held"], config, today)
    
    # Export based on format
    if export_format == "csv":
        return export_csv(summary, week["payments"], held_invoices, recent_activity)
    elif export_format == "excel":
        return export_excel(summary, week["payments"], held_invoices, recent_activity)
    elif export_format == "pdf":
        return export_pdf(summary, week["payments"], held_invoices, recent_activity, include_charts)
    else:
        return jsonify({"error": "Invalid format"}), 400


def export_csv(summary, payments, held, recent_activity):
    """Export dashboard data as CSV."""
    import csv
    import io
    from flask import Response
    from src.dashboard import log_line
    
    output = io.StringIO()
    writer = csv.writer(output)
    
    # Summary section
    writer.writerow(["DASHBOARD SUMMARY"])
    writer.writerow(["Week", f"{summary['week_start']} to {summary['week_end']}"])
    writer.writerow(["Weekly Budget", f"Rs {summary['budget']:.2f}"])
    writer.writerow(["Total Paid", f"Rs {summary['paid']:.2f}"])
    writer.writerow(["Flagged for Review", f"Rs {summary['pending']:.2f}"])
    writer.writerow(["Remaining Budget", f"Rs {summary['remaining']:.2f}"])
    writer.writerow(["Over Budget", "Yes" if summary['over_budget'] else "No"])
    writer.writerow([])
    
    # Paid invoices this week
    writer.writerow(["PAID INVOICES THIS WEEK"])
    writer.writerow(["Invoice No", "Supplier", "Amount", "Paid At", "Decision"])
    for p in payments:
        writer.writerow([
            shown(p.get("invoice_no")),
            shown(p.get("supplier_name")),
            rupees(p.get("amount"), sign="Rs "),
            p.get("paid_at", "")[:19] if p.get("paid_at") else "",
            p.get("decision", "")
        ])
    writer.writerow([])
    
    # Flagged invoices
    writer.writerow(["FLAGGED FOR REVIEW"])
    writer.writerow(["Invoice No", "Supplier", "Amount", "Decision", "Reason", "Decided At"])
    for h in held:
        writer.writerow([
            shown(h.get("invoice_no")),
            shown(h.get("supplier_name")),
            rupees(h.get("amount"), sign="Rs "),
            h.get("decision", ""),
            h.get("reason", ""),
            h.get("decided_at", "")[:19] if h.get("decided_at") else ""
        ])
    writer.writerow([])
    
    # Audit log - Plain language payment decisions
    writer.writerow(["AUDIT LOG - PAYMENT DECISIONS"])
    writer.writerow(["Decision Summary"])
    for r in recent_activity:
        # Generate plain language line and remove emojis
        line = log_line(r)
        # Remove rupee symbol and emojis, replace with Rs
        line = line.replace("₹", "Rs ")
        # Remove common emojis
        line = line.replace("✅", "").replace("⏸️", "").replace("🚫", "")
        line = line.replace("🚩", "").replace("⚠️", "")
        line = line.strip()
        writer.writerow([line])
    
    output.seek(0)
    
    return Response(
        output.getvalue(),
        mimetype="text/csv",
        headers={
            "Content-Disposition": f"attachment; filename=dashboard_audit_export_{summary['week_start']}.csv"
        }
    )


def export_excel(summary, payments, held, recent_activity):
    """Export dashboard data as Excel."""
    try:
        import openpyxl
        from openpyxl.styles import Font, PatternFill, Alignment
        from openpyxl.utils import get_column_letter
        import io
        from flask import send_file
        from src.dashboard import log_line
        
        # Create workbook
        wb = openpyxl.Workbook()
        
        # Summary sheet
        ws_summary = wb.active
        ws_summary.title = "Summary"
        
        # Header style
        header_fill = PatternFill(start_color="10b981", end_color="10b981", fill_type="solid")
        header_font = Font(bold=True, color="FFFFFF", size=12)
        
        # Title
        ws_summary['A1'] = "DASHBOARD SUMMARY"
        ws_summary['A1'].font = Font(bold=True, size=14)
        ws_summary.merge_cells('A1:B1')
        
        # Summary data
        row = 3
        summary_data = [
            ["Week", f"{summary['week_start']} to {summary['week_end']}"],
            ["Weekly Budget", f"Rs {summary['budget']:.2f}"],
            ["Total Paid", f"Rs {summary['paid']:.2f}"],
            ["Flagged for Review", f"Rs {summary['pending']:.2f}"],
            ["Remaining Budget", f"Rs {summary['remaining']:.2f}"],
            ["Over Budget", "Yes" if summary['over_budget'] else "No"]
        ]
        
        for label, value in summary_data:
            ws_summary[f'A{row}'] = label
            ws_summary[f'A{row}'].font = Font(bold=True)
            ws_summary[f'B{row}'] = value
            row += 1
        
        # Paid Invoices sheet
        ws_paid = wb.create_sheet("Paid This Week")
        headers = ["Invoice No", "Supplier", "Amount", "Paid At", "Decision"]
        for col, header in enumerate(headers, 1):
            cell = ws_paid.cell(1, col, header)
            cell.fill = header_fill
            cell.font = header_font
            cell.alignment = Alignment(horizontal="center")
        
        for row, p in enumerate(payments, 2):
            ws_paid.cell(row, 1, shown(p.get("invoice_no")))
            ws_paid.cell(row, 2, shown(p.get("supplier_name")))
            ws_paid.cell(row, 3, rupees(p.get("amount"), sign="Rs "))
            ws_paid.cell(row, 4, p.get("paid_at", "")[:19] if p.get("paid_at") else "")
            ws_paid.cell(row, 5, p.get("decision", ""))
        
        # Adjust column widths
        for col in range(1, 6):
            ws_paid.column_dimensions[get_column_letter(col)].width = 20
        
        # Flagged Invoices sheet
        ws_flagged = wb.create_sheet("Flagged for Review")
        headers = ["Invoice No", "Supplier", "Amount", "Decision", "Reason", "Decided At"]
        for col, header in enumerate(headers, 1):
            cell = ws_flagged.cell(1, col, header)
            cell.fill = header_fill
            cell.font = header_font
            cell.alignment = Alignment(horizontal="center")
        
        for row, h in enumerate(held, 2):
            ws_flagged.cell(row, 1, shown(h.get("invoice_no")))
            ws_flagged.cell(row, 2, shown(h.get("supplier_name")))
            ws_flagged.cell(row, 3, rupees(h.get("amount"), sign="Rs "))
            ws_flagged.cell(row, 4, h.get("decision", ""))
            ws_flagged.cell(row, 5, h.get("reason", ""))
            ws_flagged.cell(row, 6, h.get("decided_at", "")[:19] if h.get("decided_at") else "")
        
        for col in range(1, 7):
            ws_flagged.column_dimensions[get_column_letter(col)].width = 20
        
        # Audit Log sheet - Plain language
        ws_audit = wb.create_sheet("Audit Log")
        ws_audit.cell(1, 1, "Payment Decision Summary (Plain Language)")
        ws_audit.cell(1, 1).font = header_font
        ws_audit.cell(1, 1).fill = header_fill
        ws_audit.column_dimensions['A'].width = 100
        
        for row, r in enumerate(recent_activity, 2):
            # Generate plain language line and remove emojis
            line = log_line(r)
            # Remove rupee symbol and emojis, replace with Rs
            line = line.replace("₹", "Rs ")
            # Remove common emojis
            line = line.replace("✅", "").replace("⏸️", "").replace("🚫", "")
            line = line.replace("🚩", "").replace("⚠️", "")
            line = line.strip()
            
            ws_audit.cell(row, 1, line)
            ws_audit.cell(row, 1).alignment = Alignment(wrap_text=True, vertical='top')
        
        # Save to BytesIO
        output = io.BytesIO()
        wb.save(output)
        output.seek(0)
        
        return send_file(
            output,
            mimetype="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            as_attachment=True,
            download_name=f"dashboard_audit_export_{summary['week_start']}.xlsx"
        )
        
    except ImportError:
        # If openpyxl not installed, fall back to CSV
        logger.warning("openpyxl not installed, falling back to CSV export")
        return export_csv(summary, payments, held, recent_activity)


def export_pdf(summary, payments, held, recent_activity, include_charts=False):
    """Export dashboard data as PDF."""
    try:
        from reportlab.lib import colors
        from reportlab.lib.pagesizes import letter, A4
        from reportlab.platypus import SimpleDocTemplate, Table, TableStyle, Paragraph, Spacer, PageBreak
        from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
        from reportlab.lib.units import inch
        from reportlab.lib.enums import TA_CENTER, TA_LEFT
        import io
        from flask import send_file
        from src.dashboard import log_line
        
        # Create PDF buffer
        buffer = io.BytesIO()
        doc = SimpleDocTemplate(buffer, pagesize=letter)
        elements = []
        styles = getSampleStyleSheet()
        
        # Custom styles
        title_style = ParagraphStyle(
            'CustomTitle',
            parent=styles['Heading1'],
            fontSize=24,
            textColor=colors.HexColor('#10b981'),
            spaceAfter=30,
            alignment=TA_CENTER
        )
        
        heading_style = ParagraphStyle(
            'CustomHeading',
            parent=styles['Heading2'],
            fontSize=16,
            textColor=colors.HexColor('#374151'),
            spaceAfter=12,
            spaceBefore=20
        )
        
        # Title
        elements.append(Paragraph("Dashboard Audit Export Report", title_style))
        elements.append(Paragraph(f"Week: {summary['week_start']} to {summary['week_end']}", styles['Normal']))
        elements.append(Spacer(1, 0.3*inch))
        
        # Summary section
        elements.append(Paragraph("Summary", heading_style))
        
        summary_data = [
            ['Metric', 'Value'],
            ['Weekly Budget', f"Rs {summary['budget']:.2f}"],
            ['Total Paid', f"Rs {summary['paid']:.2f}"],
            ['Flagged for Review', f"Rs {summary['pending']:.2f}"],
            ['Remaining Budget', f"Rs {summary['remaining']:.2f}"],
            ['Over Budget', 'Yes' if summary['over_budget'] else 'No']
        ]
        
        summary_table = Table(summary_data, colWidths=[3*inch, 3*inch])
        summary_table.setStyle(TableStyle([
            ('BACKGROUND', (0, 0), (-1, 0), colors.HexColor('#10b981')),
            ('TEXTCOLOR', (0, 0), (-1, 0), colors.whitesmoke),
            ('ALIGN', (0, 0), (-1, -1), 'LEFT'),
            ('FONTNAME', (0, 0), (-1, 0), 'Helvetica-Bold'),
            ('FONTSIZE', (0, 0), (-1, 0), 12),
            ('BOTTOMPADDING', (0, 0), (-1, 0), 12),
            ('BACKGROUND', (0, 1), (-1, -1), colors.beige),
            ('GRID', (0, 0), (-1, -1), 1, colors.black)
        ]))
        
        elements.append(summary_table)
        elements.append(Spacer(1, 0.3*inch))
        
        # Paid invoices
        if payments:
            elements.append(Paragraph("Paid Invoices This Week", heading_style))
            paid_data = [['Invoice No', 'Supplier', 'Amount', 'Paid At']]
            for p in payments[:10]:  # Limit to 10 for PDF
                paid_data.append([
                    shown(p.get("invoice_no")),
                    shown(p.get("supplier_name"))[:20],  # Truncate long names
                    rupees(p.get("amount"), sign="Rs "),
                    p.get("paid_at", "")[:10] if p.get("paid_at") else ""
                ])
            
            paid_table = Table(paid_data, colWidths=[1.5*inch, 2*inch, 1.5*inch, 1.5*inch])
            paid_table.setStyle(TableStyle([
                ('BACKGROUND', (0, 0), (-1, 0), colors.HexColor('#10b981')),
                ('TEXTCOLOR', (0, 0), (-1, 0), colors.whitesmoke),
                ('ALIGN', (0, 0), (-1, -1), 'LEFT'),
                ('FONTNAME', (0, 0), (-1, 0), 'Helvetica-Bold'),
                ('FONTSIZE', (0, 0), (-1, -1), 9),
                ('BOTTOMPADDING', (0, 0), (-1, 0), 12),
                ('BACKGROUND', (0, 1), (-1, -1), colors.lightgreen),
                ('GRID', (0, 0), (-1, -1), 1, colors.black)
            ]))
            elements.append(paid_table)
            elements.append(Spacer(1, 0.2*inch))
        
        # Flagged invoices
        if held:
            elements.append(Paragraph("Flagged for Review", heading_style))
            flagged_data = [['Invoice No', 'Supplier', 'Amount', 'Reason']]
            for h in held[:10]:  # Limit to 10 for PDF
                flagged_data.append([
                    shown(h.get("invoice_no")),
                    shown(h.get("supplier_name"))[:20],
                    rupees(h.get("amount"), sign="Rs "),
                    h.get("reason", "")[:30] if h.get("reason") else ""
                ])
            
            flagged_table = Table(flagged_data, colWidths=[1.5*inch, 1.8*inch, 1.2*inch, 2*inch])
            flagged_table.setStyle(TableStyle([
                ('BACKGROUND', (0, 0), (-1, 0), colors.HexColor('#f59e0b')),
                ('TEXTCOLOR', (0, 0), (-1, 0), colors.whitesmoke),
                ('ALIGN', (0, 0), (-1, -1), 'LEFT'),
                ('FONTNAME', (0, 0), (-1, 0), 'Helvetica-Bold'),
                ('FONTSIZE', (0, 0), (-1, -1), 9),
                ('BOTTOMPADDING', (0, 0), (-1, 0), 12),
                ('BACKGROUND', (0, 1), (-1, -1), colors.lightyellow),
                ('GRID', (0, 0), (-1, -1), 1, colors.black)
            ]))
            elements.append(flagged_table)
            elements.append(Spacer(1, 0.2*inch))
        
        # Audit Log - Plain Language
        if recent_activity:
            elements.append(PageBreak())
            elements.append(Paragraph("Audit Log - Payment Decisions (Plain Language)", heading_style))
            elements.append(Spacer(1, 0.2*inch))
            
            # Create paragraph style for audit log entries
            audit_style = ParagraphStyle(
                'AuditEntry',
                parent=styles['Normal'],
                fontSize=9,
                leading=12,
                spaceAfter=8,
                leftIndent=10
            )
            
            for r in recent_activity[:30]:  # Limit to 30 for PDF
                # Generate plain language line and remove emojis
                line = log_line(r)
                # Remove rupee symbol and emojis, replace with Rs
                line = line.replace("₹", "Rs ")
                # Remove common emojis
                line = line.replace("✅", "").replace("⏸️", "").replace("🚫", "")
                line = line.replace("🚩", "").replace("⚠️", "")
                line = line.strip()
                
                # Add status prefix
                if r.get("decision") == "autopaid":
                    line = "[PAID] " + line
                elif r.get("decision") in ["waiting_for_review", "flagged"]:
                    line = "[HELD] " + line
                elif r.get("decision") == "blocked":
                    line = "[BLOCKED] " + line
                
                elements.append(Paragraph(line, audit_style))
        
        # Build PDF
        doc.build(elements)
        buffer.seek(0)
        
        return send_file(
            buffer,
            mimetype="application/pdf",
            as_attachment=True,
            download_name=f"dashboard_audit_export_{summary['week_start']}.pdf"
        )
        
    except ImportError:
        # If reportlab not installed, fall back to CSV
        logger.warning("reportlab not installed, falling back to CSV export")
        return export_csv(summary, payments, held, recent_activity)


if __name__ == "__main__":
    app.run(host="127.0.0.1", port=8000, debug=True)
