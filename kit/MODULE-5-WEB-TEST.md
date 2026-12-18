# Module 5: Approval Links - Web Testing Guide

## Quick Start

1. **Start the server:**
   ```bash
   cd c:\Users\Dipesh\OneDrive\Desktop\munimai
   uv run python app.py
   ```

2. **Generate test links:**
   ```bash
   # In another terminal
   uv run python manual_test_approval.py
   ```

3. **Copy approval links from output** (look for section 8)

4. **Test in browser**

---

## Test Scenarios

### Scenario 1: Valid Approval Link ✓

**Steps:**
1. Run `manual_test_approval.py`
2. Copy the **Approve Payment** link from section 8
3. Paste in browser
4. Expected: Success page with green checkmark showing:
   - Invoice ABC-123
   - Supplier: ABC Traders
   - Amount: ₹5,000.00
   - Manager: meera@gupta-stores.test
   - "Payment approved" message

### Scenario 2: Valid Rejection Link ✓

**Steps:**
1. Generate a fresh token (modify manual test or use Python shell)
2. Use the **Reject Payment** link
3. Expected: Success page with red X showing:
   - Same invoice details
   - "Payment rejected" message

### Scenario 3: Already Used Link (Idempotency) ✓

**Steps:**
1. Click the same approve link from Scenario 1 again
2. Expected: Error page showing:
   - "Token already used"
   - Explanation that decisions can only be made once
   - Link to dashboard

### Scenario 4: Expired Link ✓

**Steps:**
1. Generate expired token in Python:
   ```python
   from src.links import make_token
   from dotenv import load_dotenv
   load_dotenv()
   
   expired = make_token("INV-999", "meera@gupta-stores.test", "approve", hours=-1)
   print(f"http://127.0.0.1:8000/approval/approve?token={expired}")
   ```

2. Open link in browser
3. Expected: Error page showing:
   - "Token expired"
   - Explanation about 48-hour validity
   - Help text to request new link

### Scenario 5: Tampered Link (Invalid Signature) ✓

**Steps:**
1. Take any valid approval link
2. Change one character in the signature (last part after last `|`)
3. Open in browser
4. Expected: Error page showing:
   - "Invalid signature"
   - Security warning about modified link

### Scenario 6: Unauthorized Manager ✓

**Steps:**
1. Generate token for unauthorized manager:
   ```python
   from src.links import make_token
   from dotenv import load_dotenv
   load_dotenv()
   
   unauth = make_token("INV-999", "hacker@evil.com", "approve")
   print(f"http://127.0.0.1:8000/approval/approve?token={unauth}")
   ```

2. Open link in browser
3. Expected: Error page showing:
   - "Manager not authorized"
   - Explanation about permissions

### Scenario 7: Missing Token ✓

**Steps:**
1. Open: `http://127.0.0.1:8000/approval/approve`
2. Expected: Error page showing:
   - "Missing approval token"
   - 400 Bad Request

---

## Visual Checks

### Success Page Should Have:
- ✓ White card with colored icon (green for approve, red for reject)
- ✓ Invoice details in gray box
- ✓ Manager info in blue box
- ✓ "Go to Dashboard" button
- ✓ Timestamp at bottom
- ✓ Gradient purple background

### Error Page Should Have:
- ✓ White card with red warning icon
- ✓ Error message in pink/red box
- ✓ Help text with bullet points
- ✓ "Go to Dashboard" button
- ✓ Contact info at bottom
- ✓ Gradient purple background

---

## Database Verification

After clicking approval links, check database:

```bash
uv run python
```

```python
from src.db import get_connection

conn = get_connection()
cursor = conn.cursor()

# Check recorded decisions
cursor.execute("SELECT * FROM approval_decisions ORDER BY decided_at DESC LIMIT 5")
for row in cursor.fetchall():
    print(dict(row))

conn.close()
```

**Expected fields:**
- `id` - Auto-increment
- `token_signature` - 64 hex chars (UNIQUE)
- `invoice_id` - e.g., "INV-005"
- `manager_email` - e.g., "meera@gupta-stores.test"
- `action` - "approve" or "reject"
- `decided_at` - ISO timestamp
- `created_at` - ISO timestamp (should match decided_at)

---

## Integration Test: Full Flow

This simulates the complete approval process from chat to click:

**1. User asks about an invoice requiring approval:**

Start server and login to chat (http://127.0.0.1:8000/chat)

Ask: "What invoices need approval?"

**2. AI generates approval message (simulated):**

```python
from src.links import make_approval_message
from dotenv import load_dotenv
load_dotenv()

message = make_approval_message(
    invoice_id="TEST-001",
    invoice_no="TEST-INV-001",
    supplier_name="Test Supplier Co.",
    amount=7500.0,
    invoice_date="2025-01-20",
    manager_email="meera@gupta-stores.test",
    decision="HOLD",
    reason="Amount exceeds weekly budget remaining (₹2,500 left of ₹10,000)"
)

print(message)
```

**3. Manager clicks link:**

Copy the **Approve Payment** URL from output and open in browser.

**4. Verify decision recorded:**

```python
from src.db import get_connection

conn = get_connection()
cursor = conn.cursor()
cursor.execute("SELECT * FROM approval_decisions WHERE invoice_id = ?", ("TEST-001",))
print(dict(cursor.fetchone()))
conn.close()
```

**5. Try to approve again:**

Click the same link - should see "already used" error.

---

## Common Issues

### Issue: "APPROVAL_SECRET not set"
**Fix:** Make sure `.env` file has:
```
APPROVAL_SECRET=munimai-secure-approval-secret-key-2025
```

### Issue: "Invoice not found" after valid token
**Fix:** Test invoices don't exist in database. Use:
```python
# Add test invoice
from src.db import get_connection
conn = get_connection()
cursor = conn.cursor()
cursor.execute("""
    INSERT INTO invoices (invoice_no, supplier_name, amount, invoice_date, uploaded_at)
    VALUES (?, ?, ?, ?, ?)
""", ("TEST-INV-001", "Test Supplier Co.", 7500.0, "2025-01-20", "2025-01-20T10:00:00"))
conn.commit()
conn.close()
```

### Issue: Template not found
**Fix:** Check `templates/approval_success.html` and `templates/approval_error.html` exist.

### Issue: 404 on approval routes
**Fix:** Make sure Flask routes are added to `app.py` (search for `/approval/approve`).

---

## Security Testing

### ✓ Test: Can't forge token without secret
1. Try to create signature manually without knowing APPROVAL_SECRET
2. Result: `check_token()` will reject with "Invalid signature"

### ✓ Test: Can't reuse token
1. Use token once
2. Try again
3. Result: "Token already used" error

### ✓ Test: Can't use expired token
1. Generate token with `hours=-1`
2. Try to use
3. Result: "Token expired" error

### ✓ Test: Can't modify token data
1. Take valid token, change invoice_id or amount
2. Signature becomes invalid
3. Result: "Invalid signature" error

### ✓ Test: Timing-safe signature comparison
- Uses `hmac.compare_digest()` to prevent timing attacks
- Not testable in browser but code review confirms

---

## Performance Testing

**Token generation speed:**
```python
import time
from src.links import make_token
from dotenv import load_dotenv
load_dotenv()

start = time.time()
for i in range(1000):
    make_token(f"INV-{i}", "meera@test.com", "approve")
elapsed = time.time() - start
print(f"1000 tokens in {elapsed:.2f}s = {elapsed/1000*1000:.2f}ms per token")
```

**Expected:** < 1ms per token

**Token validation speed:**
```python
import time
from src.links import make_token, check_token
from dotenv import load_dotenv
load_dotenv()

tokens = [make_token(f"INV-{i}", "meera@test.com", "approve") for i in range(100)]

start = time.time()
for token in tokens:
    check_token(token, ["meera@test.com"])
elapsed = time.time() - start
print(f"100 validations in {elapsed:.2f}s = {elapsed/100*1000:.2f}ms per validation")
```

**Expected:** < 5ms per validation (includes DB query)

---

## Next: Module 6

After testing Module 5, proceed to Module 6 (Dashboard) which will:
- Show pending approvals
- Display approval history
- Integrate with payment decisions
- Weekly budget tracking
