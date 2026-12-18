# Module 5: Signed Approval Links - Interview Questions

## Context
When decide_payment() returns HOLD or BLOCK (with manager override allowed), we need secure approval/rejection links that:
- Cannot be forged
- Expire after 48 hours
- Work only once (first click wins)
- Include context (which invoice, which manager, decision reason)

## Questions

### 1. Token Structure
What should the token contain?

**Option A (Recommended):** `invoice_id|manager_email|action|expiry_timestamp` signed with HMAC-SHA256
- Clear structure, easy to parse
- All context in token
- Example: `inv123|meera@example.com|approve|1704124800|signature_here`

**Option B:** Random UUID stored in database with metadata
- Simpler token (just UUID)
- Requires database lookup
- More storage

**Option C:** JWT with claims
- Standard format
- Heavier (needs library)
- Overkill for simple use case

### 2. Signature Algorithm
How to sign tokens?

**Option A (Recommended):** HMAC-SHA256 with secret from environment
- Fast, secure for this use case
- Built into Python hashlib
- Secret in .env as APPROVAL_SECRET

**Option B:** RSA signatures
- More complex (key pairs)
- Overkill for server-to-server

**Option C:** Plain hash (SHA256)
- Not secure (anyone can recreate)
- No secret verification

### 3. Expiry Duration
How long should links remain valid?

**Option A (Recommended):** 48 hours (2 days)
- Reasonable for manager to review
- Not too long (security)
- Matches typical business cycle

**Option B:** 24 hours (1 day)
- More secure
- Might be too tight for busy managers

**Option C:** 7 days
- Too long (stale decisions)
- Security risk

### 4. Idempotency
How to prevent double-click?

**Option A (Recommended):** Store used tokens in database with timestamp
- First click records decision
- Later clicks show "already processed"
- Keep record for audit

**Option B:** Delete invoice after first approval
- Simple but loses audit trail
- Can't show "already processed"

**Option C:** No protection
- Dangerous (double processing)

### 5. Database Schema
What to store for approval tracking?

**Option A (Recommended):** New table `approval_decisions`
```sql
CREATE TABLE approval_decisions (
    id INTEGER PRIMARY KEY,
    token_signature TEXT UNIQUE NOT NULL,
    invoice_id TEXT NOT NULL,
    manager_email TEXT NOT NULL,
    action TEXT NOT NULL,  -- 'approve' or 'reject'
    decided_at TEXT NOT NULL,
    created_at TEXT NOT NULL
)
```

**Option B:** Add columns to invoices table
- Simpler (no new table)
- Clutters invoices schema
- Harder to track multiple approval attempts

**Option C:** JSON file
- No schema changes
- Not scalable or safe

### 6. URL Format
What should the approval URLs look like?

**Option A (Recommended):** `/approval/approve?token=...` and `/approval/reject?token=...`
- Clear action in URL
- Easy to understand in email
- Separate endpoints

**Option B:** `/approval?token=...&action=approve`
- Action in query string
- Single endpoint
- Less clear

**Option C:** `/a/<token>/approve`
- Action in path
- RESTful style
- Token exposed in path

### 7. Response After Click
What to show manager after clicking link?

**Option A (Recommended):** HTML page showing:
- Invoice details (supplier, amount, date)
- Action taken (approved/rejected)
- Timestamp
- Link to dashboard

**Option B:** JSON response
- For API clients
- Not human-friendly for email links

**Option C:** Redirect to dashboard
- Fast but no confirmation
- Manager might miss what happened

### 8. Invalid Token Handling
What to do with expired/invalid tokens?

**Option A (Recommended):** Show friendly error page explaining:
- Link expired (if > 48 hours)
- Already used (if duplicate click)
- Invalid signature (if tampered)
- Contact admin for new link

**Option B:** Generic 403 error
- Secure but not helpful

**Option C:** Redirect to login
- Confusing (manager not sure what happened)

### 9. Manager Verification
Should we verify manager permissions?

**Option A (Recommended):** Check manager email against allowed list in config
- managers_list = ["meera@gupta-stores.test", ...]
- Token must be for valid manager
- Reject if manager removed from list

**Option B:** No verification (trust token)
- Simpler but less secure
- Can't revoke manager access

**Option C:** Require login + token
- Most secure but adds friction
- Manager needs to login first

### 10. Email Integration
How to send links to manager?

**Option A (Recommended):** Return formatted email body from agent
- Agent includes approval links in response
- User copies to email manually (or we build email later)
- For now: show links in chat

**Option B:** Auto-send email
- Requires SMTP setup
- Out of scope for Module 5

**Option C:** Dashboard notification
- Requires Module 6 dashboard first

---

## Summary of Recommendations
1. Token: `invoice_id|manager|action|expiry` + HMAC-SHA256
2. Signature: HMAC-SHA256 with secret from .env
3. Expiry: 48 hours
4. Idempotency: Store used tokens in DB
5. Schema: New `approval_decisions` table
6. URL: `/approval/approve?token=...` and `/approval/reject?token=...`
7. Response: HTML page with invoice details + action confirmation
8. Invalid: Friendly error page explaining issue
9. Manager: Verify email against allowed list in config
10. Email: Return formatted text in chat (manual copy for now)

---

**Please confirm:** Should I proceed with all recommended options (A) for Module 5?
