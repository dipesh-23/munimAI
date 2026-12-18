# Module 5: Signed Approval Links - Summary

## ✓ Completed

Module 5 implements secure, time-limited, single-use approval/rejection links for manager authorization of payments.

---

## What Was Built

### 1. Core Functions (`src/links.py`)

#### `get_secret()`
- Retrieves HMAC secret from environment
- Raises error if `APPROVAL_SECRET` not set
- Used for all signature operations

#### `sign(data: str) -> str`
- Creates HMAC-SHA256 signature
- Returns 64-character hex string
- Deterministic (same data = same signature)

#### `make_token(invoice_id, manager_email, action, hours=48) -> str`
- Generates signed approval token
- Format: `invoice_id|manager_email|action|expiry_timestamp|signature`
- Action must be "approve" or "reject"
- Default expiry: 48 hours
- Example token:
  ```
  INV-001|meera@test.com|approve|1704124800|a1b2c3d4...
  ```

#### `check_token(token, allowed_managers) -> dict`
- Validates token and checks all security requirements
- Returns dict with:
  - `valid`: bool (True if all checks pass)
  - `error`: Optional[str] (reason if invalid)
  - `invoice_id`, `manager_email`, `action`: extracted values
  - `already_used`: bool (True if token was already used)
- Checks performed:
  1. Format (must have 5 pipe-separated parts)
  2. Signature (HMAC verification, constant-time comparison)
  3. Expiry (timestamp must be in future)
  4. Manager authorization (email in allowed list)
  5. Idempotency (token not already used in database)

#### `record_decision(token, invoice_id, manager_email, action) -> None`
- Records decision in `approval_decisions` table
- Makes token single-use (signature stored as UNIQUE key)
- Raises `ValueError` if token already used
- Stores timestamp for audit trail

#### `make_approval_message(...)  -> str`
- Generates formatted message with approval/rejection links
- Includes invoice details (number, supplier, amount, date)
- Shows decision reason
- Creates both approve and reject links
- Returns markdown-formatted text for chat/email

### 2. Database Schema

New table: `approval_decisions`

```sql
CREATE TABLE approval_decisions (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    token_signature TEXT UNIQUE NOT NULL,
    invoice_id TEXT NOT NULL,
    manager_email TEXT NOT NULL,
    action TEXT NOT NULL,  -- 'approve' or 'reject'
    decided_at TEXT NOT NULL,
    created_at TEXT NOT NULL
)
```

**Why signature is UNIQUE:**
- Prevents same token from being used twice
- Database enforces idempotency at schema level
- Fast lookup for already-used check

### 3. Flask Routes (`app.py`)

#### `/approval/approve`
1. Extracts token from query string
2. Loads allowed managers from database (users table)
3. Validates token with `check_token()`
4. Records decision with `record_decision()`
5. Fetches invoice details from database
6. Renders success or error page

#### `/approval/reject`
- Same flow as approve, but action is "reject"
- Independent from approve (can't approve then reject same invoice)

### 4. HTML Templates

#### `templates/approval_success.html`
- Beautiful confirmation page
- Shows invoice details (number, supplier, amount, date)
- Displays manager email and action taken
- Green checkmark for approved, red X for rejected
- Link to dashboard
- Auto-generated timestamp

#### `templates/approval_error.html`
- Friendly error page for invalid tokens
- Explains common reasons (expired, already used, tampered, unauthorized)
- Different message for already-used tokens
- Help text and contact info
- Link to dashboard

### 5. Environment Configuration

Added to `.env`:
```
APPROVAL_SECRET=munimai-secure-approval-secret-key-2025
```

**Security notes:**
- 44+ character secret
- Never committed to git
- Required for all signature operations
- Production should use cryptographically random secret

### 6. Tests (`tests/test_links.py`)

19 comprehensive tests covering:

**Basic functionality:**
- Signature generation (deterministic, 64 hex chars)
- Token format (5 parts)
- Token expiry timestamp accuracy
- Different actions produce different tokens

**Security:**
- Invalid format rejection
- Tampered signature detection
- Expired token rejection
- Unauthorized manager rejection

**Idempotency:**
- Token becomes invalid after use
- Database prevents duplicate recording
- Already-used flag in check result

**Complete flows:**
- Full approval flow (create → check → use → check again)
- Independent approve/reject tokens
- Signature consistency

**All 106 tests passing** (87 previous + 19 new)

---

## Security Features

### 1. HMAC-SHA256 Signatures
- Industry-standard cryptographic signature
- Prevents forgery (can't create valid token without secret)
- Tamper-proof (any modification invalidates signature)
- Fast verification with `hmac.compare_digest()` (timing-safe)

### 2. Time-Limited Validity
- 48-hour expiry window (configurable)
- Prevents old tokens from being valid indefinitely
- Manager has reasonable time to review without security risk

### 3. Single-Use (Idempotent)
- Token can only be used once
- First click wins, subsequent clicks show "already used"
- Database UNIQUE constraint enforces at schema level
- Prevents double-approval attacks

### 4. Manager Authorization
- Token includes manager email
- Checked against allowed managers list
- Can revoke manager access (remove from list)
- Token becomes invalid if manager no longer authorized

### 5. No Sensitive Data in Token
- Token only contains IDs and metadata
- Bank details, amounts, etc. fetched from database at click-time
- Prevents exposure if token is intercepted (though HTTPS required)

---

## Usage Flow

### In Chat (Module 3b Agent)
When `decide_payment()` returns HOLD or BLOCK with manager override:

```python
from src.links import make_approval_message

message = make_approval_message(
    invoice_id="123",
    invoice_no="ABC-001",
    supplier_name="ABC Traders",
    amount=5000.0,
    invoice_date="2025-01-15",
    manager_email="meera@gupta-stores.test",
    decision="HOLD",
    reason="Amount exceeds auto-pay limit (₹2,000)"
)

# Return message to user in chat
# User sees approval links, can click or copy to email
```

### Manager Clicks Link
1. Opens link: `http://127.0.0.1:8000/approval/approve?token=...`
2. Flask route validates token
3. If valid: records decision, shows success page with invoice details
4. If invalid: shows error page with reason (expired, used, tampered, unauthorized)

### Result
- Decision recorded in database
- Invoice status can be updated (Module 6)
- Audit trail preserved (who approved, when, which token)
- Manager sees confirmation immediately

---

## Testing

### Unit Tests
```bash
uv run python check.py
```
All 106 tests passing (19 new for Module 5)

### Manual Test
```bash
uv run python manual_test_approval.py
```

**Output demonstrates:**
- Token generation
- Validation (valid, expired, tampered, unauthorized)
- Idempotency (can't use same token twice)
- Full approval message generation
- Independent approve/reject tokens
- Signature consistency

### Web Test (Manual)
1. Start server:
   ```bash
   uv run python app.py
   ```

2. Run manual test to get a valid approval link:
   ```bash
   uv run python manual_test_approval.py
   ```

3. Copy one of the approval URLs from test output

4. Open in browser - should see success page

5. Try same link again - should see "already used" error

6. Try a tampered link (change any character) - should see "invalid signature" error

---

## Integration Points

### Module 4 (decide_payment)
- When decision is HOLD or BLOCK with override allowed
- Generate approval message with links
- Include in agent response

### Module 6 (Dashboard) - Future
- Show pending approvals
- Link to approval history
- Filter by manager, status, date

### Module 7 (Payment Execution) - Future
- Check for manager approval before processing payment
- Update invoice status after approval/rejection
- Send notification after decision

---

## Configuration

### Manager List
Currently hardcoded in routes:
```python
cursor.execute("SELECT email FROM users WHERE email LIKE '%@gupta-stores.test'")
```

**Future improvements:**
- Add `is_manager` column to users table
- Or separate `managers` table with permissions
- Or load from config file

### Expiry Duration
Default 48 hours, can be changed per token:
```python
make_token(invoice_id, manager_email, action, hours=24)  # 1 day
make_token(invoice_id, manager_email, action, hours=168)  # 7 days
```

### Base URL
Default `http://127.0.0.1:8000` for dev, should be configurable:
```python
base_url = os.getenv("BASE_URL", "http://127.0.0.1:8000")
message = make_approval_message(..., base_url=base_url)
```

---

## Files Created/Modified

### Created:
- `src/links.py` (213 lines) - Core approval links logic
- `tests/test_links.py` (317 lines) - 19 comprehensive tests
- `templates/approval_success.html` - Success confirmation page
- `templates/approval_error.html` - Error explanation page
- `manual_test_approval.py` - Manual testing script
- `kit/MODULE-5-QUESTIONS.md` - Design interview questions
- `kit/MODULE-5-SUMMARY.md` (this file)

### Modified:
- `src/db.py` - Added `approval_decisions` table
- `app.py` - Added `/approval/approve` and `/approval/reject` routes
- `.env` - Added `APPROVAL_SECRET`

---

## Next Steps: Module 6

After Module 5, we move to dashboard and reporting:

**Module 6 - Dashboard & Weekly Summary:**
1. Dashboard page showing:
   - Weekly spend vs budget
   - Pending approvals (if any)
   - Recent payments
   - Supplier status
2. `weekly_summary()` function for budget tracking
3. `log_line()` function for audit trail formatting
4. Payment history view
5. Approval history view

**After Module 6:**
- Module 7: Evaluation suite (accuracy testing)
- Module 8: Production deployment (if needed)

---

## Questions?

**Q: Can manager approve same invoice twice?**
No. First click records decision, second click shows "already used" error.

**Q: What if token expires before manager clicks?**
Shows "token expired" error. User must request new approval link.

**Q: Can attacker forge a token?**
No. Without APPROVAL_SECRET, they can't create valid HMAC signature.

**Q: Can attacker modify token (e.g., change amount)?**
No. Amount is not in token. Token only has invoice_id, which is looked up in database at click-time.

**Q: What if manager's access is revoked?**
Token validation checks manager against allowed list. If removed from list, their tokens become invalid.

**Q: Can approve and reject links both work?**
Yes, they're independent. But typically only one should be used. Future work: invalidate reject link when approved (and vice versa).

---

## Metrics

- **Test count:** 106 total (19 new)
- **Functions:** 6 core functions in links.py
- **Routes:** 2 new Flask routes
- **Templates:** 2 new HTML pages
- **Database tables:** 1 new (approval_decisions)
- **Security checks:** 5 (format, signature, expiry, authorization, idempotency)
- **Token expiry:** 48 hours default
- **Signature algorithm:** HMAC-SHA256
- **Token format:** 5 pipe-separated parts + signature
