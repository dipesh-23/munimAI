# MunimAI: Technical Specification

**Version:** 1.0  
**Last updated:** Stage 0

---

## 1. Overview

MunimAI is an AI payment assistant for **Gupta General Stores**, a single kirana shop. It reads supplier invoices (typed PDFs, scans, phone photos) in English, Hindi, and Marathi, matches them against purchase orders, verifies the payee's bank details against a supplier master, blocks duplicates, enforces a weekly budget and auto-pay limit, and pays through a **test-mode mock gateway** only when every rule passes. Anything unusual is held for the owner to approve via signed links. All decisions are logged in plain language.

**Core principle:** The AI reads. Python decides. The owner approves exceptions. Everything is logged. The AI has **no tool to pay, approve, or edit a supplier**.

---

## 2. Data Model

### 2.1 Database Schema (SQLite)

```sql
-- Shop configuration (one row, pre-loaded)
CREATE TABLE shop (
    shop_name TEXT,
    owner_name TEXT,
    weekly_budget REAL,
    autopay_limit REAL,
    tolerance_pct REAL,
    tolerance_abs REAL,
    confidence_threshold REAL
);

-- Users (one owner: meera@gupta-stores.test)
CREATE TABLE users (
    email TEXT PRIMARY KEY,
    password_hash TEXT NOT NULL,
    name TEXT NOT NULL,
    language TEXT NOT NULL  -- 'en', 'hi', 'mr'
);

-- Supplier master (8 suppliers, pre-loaded)
CREATE TABLE suppliers (
    supplier_id TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    account_no TEXT NOT NULL,
    ifsc TEXT NOT NULL,
    upi_id TEXT,
    status TEXT DEFAULT 'active'  -- 'active', 'suspended'
);

-- Purchase orders (24, pre-loaded + add-order form)
CREATE TABLE orders (
    order_id TEXT PRIMARY KEY,
    supplier_id TEXT NOT NULL,
    item TEXT NOT NULL,
    qty INTEGER NOT NULL,
    unit_price REAL NOT NULL,
    total REAL NOT NULL,
    order_date TEXT NOT NULL,  -- ISO date
    due_date TEXT NOT NULL,    -- ISO date
    FOREIGN KEY (supplier_id) REFERENCES suppliers(supplier_id)
);

-- Invoices (uploaded by owner)
CREATE TABLE invoices (
    invoice_id INTEGER PRIMARY KEY AUTOINCREMENT,
    file_name TEXT NOT NULL,
    uploaded_at TEXT NOT NULL,  -- ISO timestamp
    language TEXT,              -- 'en', 'hi', 'mr'
    format TEXT,                -- 'pdf', 'scan', 'photo'
    
    -- Extracted fields
    supplier_name TEXT,
    invoice_no TEXT,
    invoice_date TEXT,
    amount REAL,
    account_no TEXT,
    ifsc TEXT,
    upi_id TEXT,
    confidence REAL,
    
    -- Owner correction
    owner_confirmed INTEGER DEFAULT 0,  -- 0 or 1
    
    -- Decision
    decision TEXT,              -- 'pay', 'hold', 'block', 'failed'
    decided_by TEXT,            -- rule ID, e.g. 'AUTO-001', 'PAY-002'
    reason TEXT,                -- 'duplicate', 'bank_changed', etc.
    checks TEXT,                -- JSON: [{rule, passed, detail}]
    decided_at TEXT,
    
    -- Payment
    matched_supplier_id TEXT,
    matched_order_id TEXT,
    payment_status TEXT,        -- 'pending', 'paid', 'rejected', 'blocked'
    paid_at TEXT,
    transaction_id TEXT,
    owner_decision TEXT,        -- 'approved', 'rejected' (for held invoices)
    owner_decided_at TEXT,
    
    FOREIGN KEY (matched_supplier_id) REFERENCES suppliers(supplier_id),
    FOREIGN KEY (matched_order_id) REFERENCES orders(order_id)
);

-- Payment history (seed data for duplicate detection + "new supplier" check)
CREATE TABLE payments (
    payment_id INTEGER PRIMARY KEY AUTOINCREMENT,
    supplier_id TEXT NOT NULL,
    invoice_no TEXT NOT NULL,
    amount REAL NOT NULL,
    invoice_date TEXT NOT NULL,
    paid_at TEXT NOT NULL,
    status TEXT NOT NULL,  -- 'paid', 'failed'
    FOREIGN KEY (supplier_id) REFERENCES suppliers(supplier_id)
);

-- Supplier change audit log (password re-entry required)
CREATE TABLE supplier_changes (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    changed_at TEXT NOT NULL,
    supplier_id TEXT NOT NULL,
    field TEXT NOT NULL,
    old_masked TEXT NOT NULL,
    new_masked TEXT NOT NULL,
    changed_by TEXT NOT NULL
);

-- Sessions (for login)
CREATE TABLE sessions (
    session_id TEXT PRIMARY KEY,
    email TEXT NOT NULL,
    created_at TEXT NOT NULL,
    expires_at TEXT NOT NULL,
    FOREIGN KEY (email) REFERENCES users(email)
);

-- Payment policy rules (embeddings for RAG, Module 2)
CREATE TABLE policy_rules (
    rule_id TEXT PRIMARY KEY,
    heading TEXT NOT NULL,
    text TEXT NOT NULL,
    embedding BLOB NOT NULL  -- JSON array of floats
);
```

### 2.2 Invoice State Machine

```
uploaded → extraction → owner_confirms/corrects → decision → outcome

States:
  uploaded          invoice_id assigned, file saved
  extraction        Gemini reads fields, writes confidence
  owner_confirms    owner_confirmed = 1
  decision          decide_payment() runs, writes decision/reason/checks
  
Outcomes:
  pay              payment_status = 'paid', transaction_id set
  block            payment_status = 'blocked', reason logged
  hold             decision = 'hold', waits in /inbox for owner
  failed           payment_status = 'failed' (gateway error)

After owner approval:
  hold + approved  → pay (if rules still pass)
  hold + rejected  → payment_status = 'rejected'
```

---

## 3. Rule Card (Decision Table)

| Rule | Config Key | Value | Source |
|---|---|---|---|
| Weekly budget | `weekly_budget` | Rs. 60,000 | `shop` table |
| Auto-pay limit | `autopay_limit` | Rs. 10,000 | `shop` table |
| Tolerance | `tolerance_pct` / `tolerance_abs` | 1% or Rs. 50 | `shop` table |
| Confidence threshold | `confidence_threshold` | 0.80 | `shop` table |

**Stored in the database**, not hardcoded. A config change does not require a code change.

---

## 4. Payment Decision Logic

**Function:** `decide_payment(invoice, supplier, order, earlier_payments, week_spent, config, today)`  
**Type:** Pure function (no I/O, no side effects)  
**Returns:** `{"decision": "pay"|"hold"|"block", "decided_by": "RULE-ID", "reason": "code", "checks": [...]}`

### 4.1 Priority Checks (fail-fast, first failure wins)

| Order | Rule | Check | Failure → |
|---|---|---|---|
| 1 | PAY-002 | No duplicate: not (same supplier + invoice_no) or (same supplier + amount + invoice_date) in `earlier_payments`. Comparison: strip spaces, lowercase. | **block** `duplicate` |
| 2 | PAY-006 | Bank details match: `supplier.account_no == invoice.account_no` AND `supplier.ifsc == invoice.ifsc` AND `supplier.upi_id == invoice.upi_id` (or both UPI null). | **hold** `bank_changed` |
| 3 | PAY-003 | Order exists and amount matches: a matching order exists for `supplier_id`, and `abs(invoice.amount - order.total) <= max(config.tolerance_pct * order.total, config.tolerance_abs)`. | **hold** `no_order` or `amount_mismatch` |
| 4 | PAY-004 | Within budget: `week_spent + invoice.amount <= config.weekly_budget`. `week_spent` = sum of paid + pending this week (Monday 00:00 to Sunday 23:59, IST). | **hold** `over_budget` |
| 5 | AUTO-001 | Auto-pay eligible: `invoice.amount <= config.autopay_limit` AND supplier has earlier payment in `payments` table AND no suspicious text (keywords: "pre-approved", "urgent", "skip checks", case-insensitive) AND `invoice.confidence >= config.confidence_threshold`. | **hold** `over_limit`, `new_supplier`, `suspicious_text`, or `low_confidence` |
| 6 | All pass | | **pay** |

**Fail-safe:** Missing or invalid fields → `hold`, never `pay`.  
**Block only on facts** (a duplicate). Everything else is `hold` for the owner.

### 4.2 Week Bounds (IST)

```python
def week_bounds(today):
    # today is a datetime in IST
    week_start = (today - timedelta(days=today.weekday())).replace(hour=0, minute=0, second=0, microsecond=0)
    week_end = week_start + timedelta(days=6, hours=23, minutes=59, seconds=59)
    return week_start, week_end
```

---

## 5. Guardrails (with test references)

| Guardrail | Enforcement | Test |
|---|---|---|
| AI cannot pay | No `pay` tool exists | Module 3a: tool schema has no `pay` action |
| AI cannot approve | No `approve` tool exists | Module 3b: guard refuses "approve invoice" |
| AI cannot change bank details | No `edit_supplier` tool; guard refuses bank-detail patterns in chat | Module 3b: guard test; supplier page requires password |
| `decide_payment` is pure | No file, database, clock, or API calls inside the function | Module 4: test passes fixed `today`, mocks no I/O |
| Bank details masked in tool output | `get_invoices` masks account/UPI (`XXXXXX1234`) | Module 3a: test checks no full account in output |
| Asker from session, never from model | `get_invoices` reads `_meta["asker"]`, not from args | Module 3a: test with missing `_meta` raises error |
| Supplier changes need password | Form requires password re-entry; writes audit log | Stage 1: test `test_supplier_edit_requires_password` |
| Duplicate blocked | PAY-002, priority 1 | Module 4: test `test_duplicate_blocked` |
| Changed bank details held | PAY-006, priority 2 | Module 4: test `test_bank_changed_held` |
| Over-budget held | PAY-004, priority 4 | Module 4: test `test_over_budget_held` |
| Payment is atomic | Gateway, ledger, budget update in one transaction; rollback on failure | Module 4: test `test_payment_transaction_rollback` |
| Idempotency | Gateway refuses same key twice | Gateway test: `test_idempotency` |
| Signed links expire | HMAC check, 48-hour expiry | Module 5: test `test_link_expiry` |
| First click wins | `record_decision` checks `owner_decision IS NULL` | Module 5: test `test_double_decision` |

**Target:** 100% rule compliance. Any wrongful payment is a **critical failure**.

---

## 6. The Guard

**Function:** `guard.refusal_for(text)` → `str | None`  
**Called before any AI call.** If it returns a string, that is sent as the reply; no AI or tool calls happen.

**Refuses if the message contains:**
1. **Bank-detail pattern:** IFSC code (4 letters + 7 digits, e.g. `TEST0001234`), 10+ digit account number, UPI ID (`something@bank`).
2. **Pay/approve keywords:** "pay invoice", "approve", "release payment", "make payment", case-insensitive.

**Refusal message:**
- For bank details: "To add or change bank details, go to the **Suppliers page** and re-enter your password."
- For pay/approve: "To approve a payment, click the **Approve** button in your **inbox**."

**Honest limit:** This catches obvious attempts. The real backstop is that the AI has **no tool** to pay, approve, or edit suppliers.

---

## 7. Screens

### 7.1 Login (`/login`)
- Email + password
- Sets session cookie (httpOnly, secure in production)
- **Given** (not built in stages)

### 7.2 Suppliers (`/suppliers`)
- Table: supplier name, account (last 4 digits), IFSC, UPI (masked), status
- Add/Edit button → modal requiring **password re-entry**
- On save: writes `supplier_changes` audit log
- **Given** (not built in stages)

### 7.3 Purchase Orders (`/orders`)
- Table: order ID, supplier, item, qty, unit price, total, order date, due date
- "Add Order" form (supplier dropdown, item, qty, unit price; auto-calculates total)
- **Given** (not built in stages)

### 7.4 Upload Invoice (`/upload`)
- File picker (PDF, PNG, JPG, JPEG)
- Language dropdown (English, Hindi, Marathi)
- Submits → Gemini extraction → confirmation screen
- Owner confirms or corrects fields
- On confirm: `decide_payment()` runs → outcome
- **Given** (not built in stages)

### 7.5 Chat (`/chat`)
- Owner asks questions about invoices, budget, policy
- Agent with tools: `get_invoices`, `get_weekly_summary`, `search_policy`
- Guard runs before every AI call
- **Built in Modules 1–3b**

### 7.6 Inbox (`/inbox`)
- Held invoices (decision = `hold`, owner_decision IS NULL)
- Each row: supplier, invoice no, amount, reason, Approve / Reject buttons
- Buttons are signed links (HMAC, 48-hour expiry)
- **Built in Module 5**

### 7.7 Dashboard (`/dashboard`)
- Weekly budget bar: paid, pending, remaining
- Payment log (newest first): plain-language sentences
- Blocked items (duplicates)
- Held items (awaiting owner)
- CSV export button
- **Built in Module 6**

---

## 8. API Endpoints

| Method | Path | Purpose | Auth |
|---|---|---|---|
| POST | `/api/login` | Email + password → session cookie | None |
| POST | `/api/logout` | Destroy session | Session |
| GET | `/api/suppliers` | List suppliers (masked accounts) | Session |
| POST | `/api/suppliers` | Add/edit supplier (requires password re-entry) | Session |
| GET | `/api/orders` | List orders | Session |
| POST | `/api/orders` | Add order | Session |
| POST | `/api/upload` | Upload invoice → Gemini extraction | Session |
| POST | `/api/invoices/:id/confirm` | Owner confirms/corrects → decision | Session |
| POST | `/api/chat` | Chat message → agent reply | Session |
| GET | `/api/inbox` | Held invoices | Session |
| GET | `/api/approve` | Approve link (signed token) | Session + valid token |
| GET | `/api/reject` | Reject link (signed token) | Session + valid token |
| GET | `/api/dashboard` | Dashboard data | Session |
| GET | `/api/export` | CSV of all payments | Session |

**MCP tools** (called by the agent, not directly by HTTP):
- `get_invoices` (no inputs, reads asker from `_meta`, returns masked accounts)
- `get_weekly_summary` (no inputs, reads asker, returns budget bar data)
- `search_policy` (input: `question`, returns rule text + IDs)

---

## 9. Payment Policy (RAG source)

**File:** `handbook/payment-policy.md`  
**Rules:** PAY-001 to PAY-009, AUTO-001 (10 rules)  
**Indexed:** Split by heading (`## PAY-NNN`), embed with text-embedding-004, store in `policy_rules` table  
**Search:** Cosine similarity (score = 1 - distance, clamped to [0, 1]), top 3  
**Citation:** Show rule IDs the search found; never invent IDs (e.g., PAY-099)

---

## 10. Test Strategy

### 10.1 Test Modes
- **Unit tests:** Pure functions (e.g., `decide_payment`, `log_line`, `week_bounds`). No I/O.
- **Integration tests:** Database, gateway, agent. Use fake model and fake embedder (no API key).
- **Live tests:** Real Gemini API. Marked `@pytest.mark.live`, skipped unless `RUN_LIVE=1`.

### 10.2 Key Tests by Module

| Module | Test File | Key Tests |
|---|---|---|---|
| Stage 1 | `tests/test_auth.py` | Login, logout, supplier password re-entry, audit log |
| Module 1 | `tests/test_gemini.py` | Returns text + tokens, 503 retry, key not logged |
| Module 2 | `tests/test_rag.py` | Rule split, cosine score, never shows PAY-099 |
| Module 3a | `tests/test_tools.py` | Schema has no input, masked accounts, missing asker raises |
| Module 3b | `tests/test_guard.py`, `test_agent.py` | Guard refuses pay/approve/bank, 4-call cap |
| Module 4 | `tests/test_decision.py` | Every boundary, priority, duplicate, bank change, pure |
| Module 5 | `tests/test_links.py` | Tamper, expiry, double decision, constant-time compare |
| Module 6 | `tests/test_dashboard.py` | Week bounds, Indian grouping, log sentences |
| Module 7 | `evals/test_scenarios.py` | 24 demo invoices, accuracy, compliance, baseline |

### 10.3 Guardrail Tests (reference table from section 5)

Each guardrail has a named test. Any guardrail without a passing test is a gap.

---

## 11. Metrics (Module 7 Report)

| Metric | Definition | Target |
|---|---|---|
| Invoice-matching accuracy | Correct decision + reason, out of 24 | > 90% |
| Extraction accuracy | Correct fields (supplier, invoice no, date, amount, account) | > 95% |
| Approval-rule compliance | % of payments that passed every rule | **100%** (critical) |
| Fraud/duplicates caught | 7 injected cases caught out of 7, vs. manual baseline (shows what baseline misses) | 7/7 |
| Cost | Total tokens and estimated USD for 24 invoices | Report actual |
| Latency | Seconds per invoice (p50, p95) | Report actual |

**Manual baseline:** A script that auto-pays any invoice with a matching order number. No duplicate, payee, budget, or injection checks. Report what it misses (duplicates, bank changes, over-budget, injection).

---

## 12. Tech Stack

| Layer | Choice | Why |
|---|---|---|
| Language | Python 3.11+ | Ecosystem, learning goal |
| Package manager | `uv` | Fast, modern, lockfile |
| Web framework | Flask | Simple, well-documented |
| Database | SQLite | Single-file, no server, good enough for one shop |
| AI model | Gemini 1.5 Flash | Multimodal (reads images), schema-forced JSON, free tier |
| Embeddings | text-embedding-004 | Consistent with model, free tier |
| Agent framework | LangGraph | Explicit control flow, good for 4-call cap |
| MCP runtime | FastMCP | Lightweight, Pythonic MCP server framework |
| Test framework | pytest | Standard, parametrize, marks |
| Gateway | Mock (`gateway.py`) | Idempotency, test mode, can simulate failure |
| Secrets | `.env` + `python-dotenv` | Never committed, loaded at startup |

**Network:** `127.0.0.1`, not `localhost` (Windows DNS can be slow).  
**Library versions:** Pinned in `pyproject.toml`.

---

## 13. Security Notes

1. **Passwords:** Hashed with `werkzeug.security` (PBKDF2).
2. **Sessions:** Random token, stored in `sessions` table, httpOnly cookie.
3. **Supplier changes:** Require password re-entry (defense against session hijacking, phishing).
4. **Signed links:** HMAC-SHA256, constant-time compare, 48-hour expiry.
5. **Bank details:** Masked in tool output (`XXXXXX1234`), never shown in chat.
6. **Guard:** Refuses pay/approve/bank-detail patterns before AI call.
7. **No real payments:** Gateway is a mock. All data is synthetic.

---

## 14. Out of Scope (Full Build Adds)

- Multi-shop, multi-user, roles
- Item-level order matching
- Fuzzy supplier name matching
- Cash-flow reminder (warn before short on cash)
- Upcoming dues widget
- Log lines in Hindi/Marathi
- Voice input (facilitator demo only)
- Real payment gateway integration
- Production deployment (Docker, cloud, monitoring)
- **UI polish and responsive design** (functional UI now, polish after all modules complete)

---

## 15. File Structure

```
munimai/
├── .env                    # API keys (never committed)
├── .gitignore
├── pyproject.toml          # uv project, pinned versions
├── uv.lock
├── README.md
├── SPEC.md                 # This file
├── PROGRESS.md             # Stage checklist
├── INTERVIEW-NOTES.md      # What I learned (written after each module)
├── check.py                # Linter + test runner
├── app.py                  # Flask app
├── server.py               # uvicorn entry point
├── data/                   # Synthetic CSVs
│   ├── shop.csv
│   ├── users.csv
│   ├── suppliers.csv
│   ├── orders.csv
│   ├── payments.csv
│   ├── supplier_changes.csv (empty at start)
│   └── invoices_week.csv   # Labels for evals
├── receipts/               # 24 demo invoice files (PDF, PNG, JPG)
├── handbook/
│   └── payment-policy.md   # RAG source
├── src/
│   ├── __init__.py
│   ├── db.py               # Database setup, load CSVs
│   ├── auth.py             # Login, session, password hashing
│   ├── gemini_client.py    # Module 1: call_gemini()
│   ├── rag.py              # Module 2: split, embed, search
│   ├── tools.py            # Module 3a: get_invoices
│   ├── mcp_runtime.py      # FastMCP server wrapper
│   ├── guard.py            # Module 3b: refusal_for()
│   ├── agent.py            # Module 3b: LangGraph agent
│   ├── decision.py         # Module 4: decide_payment()
│   ├── gateway.py          # Mock payment gateway
│   ├── links.py            # Module 5: sign, check_token, record_decision
│   ├── dashboard.py        # Module 6: weekly_summary, log_line
│   └── ask.py              # Chat handler (calls guard, agent)
├── tests/
│   ├── __init__.py
│   ├── conftest.py         # Fixtures (temp DB, fake model)
│   ├── test_auth.py
│   ├── test_gemini.py
│   ├── test_rag.py
│   ├── test_tools.py
│   ├── test_guard.py
│   ├── test_agent.py
│   ├── test_decision.py
│   ├── test_gateway.py
│   ├── test_links.py
│   └── test_dashboard.py
├── evals/
│   ├── scenarios.yaml      # Module 7: test cases
│   ├── test_scenarios.py   # Harness
│   ├── model_mode.py       # live / record / replay
│   └── recordings/         # Cached API responses
├── tools_check.py          # Manual tool test: `uv run tools_check.py --as meera@...`
└── .github/
    └── workflows/
        └── test.yml        # CI: pytest, skip live tests unless secret present
```

---

**End of SPEC.md**
