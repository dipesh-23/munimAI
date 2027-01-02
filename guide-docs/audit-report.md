# MunimAI repository audit

Dec 30, 2026 · @kvs

MunimAI runs end to end, but it is not yet safe or complete: a matched purchase order pays an invoice without checking the weekly budget or the auto-pay limit.

## Fix these first

Seven problems can approve a wrong payment, expose data or hide what happened. Each was reproduced by running the real app code in a scratch copy, with Gemini’s answers replaced by fixed test data.

| # | What happens | What the run showed | Where |
| --- | --- | --- | --- |
| 1 | A matched purchase order pays at once. The weekly budget and auto-pay limit are never checked. | With budget Rs 1 and limit Rs 1, a Rs 12,750 invoice was Autopaid. Of 24 sample orders, 21 were Autopaid for Rs 1,13,250 against a Rs 60,000 budget. | `src/decide_payment.py:343-350` |
| 2 | Saving the auto-pay limit approves flagged invoices with no password, no re-check and no audit entry. | An invoice for Rs 9,300 against a Rs 9,000 order was held. Re-saving the same limit marked it paid. | `app.py:244-280` |
| 3 | The same bill can be paid more than once. | Autopaid again after: changing `/` to `-` in the number and moving the date two days, billing one order three times, discarding a paid invoice and re-uploading it, and uploading twice at the same moment. | `src/order_matcher.py:385-428`, `app.py:1060-1134` |
| 4 | Text printed on an invoice can run as code in the owner’s browser. This is called cross-site scripting (XSS). | A supplier name containing a script changed the weekly budget from 60,000 to 7,77,777. | `templates/chat.html:457, 520, 531-554` |
| 5 | Full supplier bank details leave the server. | A bank mismatch puts the registered account number in the API reply, dashboard, invoice pages, CSV export and server log. | `src/bank_validator.py:125-150`, `app.py:1513` |
| 6 | Automatic payments and duplicates leave no audit entry. | One Autopaid invoice wrote 0 audit rows. A duplicate is deleted, and logging it crashes on an undefined variable. | `app.py:1363, 1375` |
| 7 | Rule `AUTO-001` can never pass, so the auto-pay limit does nothing useful. | A clean Rs 500 invoice was held: “exceeds auto-pay limit Rs 0”. The database says `autopay_limit`, the engine reads `auto_pay_limit`. | `src/decide_payment.py:207` |

> ⚠️ Fix 1 and 7 together. If only the setting name in 7 is corrected, the engine will Autopay invoices that have no purchase order, or that disagree with their order, once history and confidence exist. A direct run of the engine confirmed both cases.

## G.U.I.D.E. status

The active stage is **Start (repository audit)**, delivered and waiting for review. No G.U.I.D.E. stage has ever been completed in this repository, because none has an approval record.

- **Recorded stage before the audit:** none. `guide-docs/`, `guide-history/` and `.kiro/` were not in the ZIP.
- **Created now:** `guide-docs/guide-state.md` and `guide-docs/audit.md`. Nothing else in the repository changed.
- **Next stage:** Requirements (Discover). It needs written approval before any work starts.

| Required record | Found | Verdict |
| --- | --- | --- |
| Requirements and verification questions | `kit/MODULE-*-QUESTIONS.md` cover single modules. No approved requirements file. | Missing |
| User stories | None | Missing. Decide if they are needed. |
| Execution plan | `kit/00-MODULE-PLAN.md` is a course plan, not an approved plan for this code. | Missing |
| Code generation plan | `kit/INVOICE-IMPLEMENTATION-ROADMAP.md`, not approved or ticked off. | Missing |
| Code and test report | Module summaries claim passes that no longer hold. | Missing |
| Finish entry and approvals | None | Missing |

### Work wrongly marked complete

- `kit/MODULE-5-STATUS.md` says signed approval links are complete with 19 passing tests. `src/links.py` does not exist, and the approval routes return 404.
- `MODULE-6-COMPLETE.md` says 134 of 134 tests pass. The audit run gave 98 passed, 26 failed and 3 skipped, and 2 files could not load.
- `PROGRESS.md` ticks its Stages 0 to 3 but leaves every “done check” under them unticked. Modules 3a to 6 have “complete” documents yet are unticked there.

### Conflicts with older instructions

- `kit/templates/steering/core-workflow-cr.md` is an older copy of the workflow. It writes “Student said” in the log and requires `checklists/module-N.md` and `check.py`. Neither exists. The current instructions were followed.
- `kit/01-GUIDE-FACTORY-PROMPT.md` defines a different Stage 0 to 8 sequence for building a course. It was not used.
- `SPEC.md` holds unmatched and mismatched orders for the owner (`PAY-003`). `README.md` pays on a match and skips the rest. The requirements stage must settle which is right.

## Completion assessment

The pieces mostly exist. What is missing is correct wiring between them, and tests that would have caught the wiring faults. No percentage is given, because these statuses do not add up to one honest number.

**Working, shown by a run**

- Login, logout, 24-hour sessions, and a login check on every data route.
- Upload through chat, exact supplier matching, and holding an invoice whose account, IFSC or UPI differs.
- Owner approve and discard with password re-entry, and an audit entry for each.
- Masked supplier list, purchase-order list, and CSV, Excel and PDF export.
- The decision function uses no AI and gave one identical answer across 200 repeats.
- No code path moves real money.

**Close to complete**

- Duplicate detection: the check runs, but its logging, number clean-up and database protection are missing.
- Supplier management: the API works, but the page’s Add and Edit forms both fail to save.
- Audit log: the tables exist, but most events never reach them.

**Incomplete**

- The AI assistant reads six invented invoices from `src/invoices_store.py`, not the shop’s records.
- The “Upload New Invoice” button leads to a 404 page, so the owner cannot confirm or correct what the AI read.
- Extraction confidence is never requested, stored or used.
- Several dashboard metrics are fixed values.

**What prevents completion**

- `SPEC.md`, `README.md`, the policy handbook and the code disagree on the payment rules, so there is no single target to build to.
- The tests for the decision engine still describe the older, safer behaviour, and 17 of 22 fail.
- Hindi, Marathi and PDF reading have no evidence: all 29 sample invoices are English PNG images.

**Risks to handle first:** items 1 to 7 above, in the order given in the Remaining work tab.

## Submission deck claims the code contradicts

The Incursion 2027 deck states several things a judge could disprove in minutes. Two of its own screenshots show the faults.

| Slide | The deck says | The code does |
| --- | --- | --- |
| 4 | Only invoices that pass all 5 checks reach Autopay | An order match pays after 3 checks |
| 4 | No matching order: flag | With no order, `PAY-003` is skipped, not failed |
| 4 | An uploaded invoice first passes a safety guard | The guard reads chat text only. Uploads never reach it. |
| 4 | Policy vectors are stored in SQLite | They live in memory. The `policy_rules` table stays empty. |
| 4, 5 | Gemini 3.5 Flash | `gemini-3.5-flash-lite` |
| 5, 7 | Passwords use bcrypt | Werkzeug scrypt. bcrypt is not installed or in the lockfile. |
| 5 | Tailwind CSS | No Tailwind in any template. The CSS is hand-written. |
| 5, 7 | The full suite runs without an API key | `pytest` stops on load errors. 4 tests call live Gemini, and 8 more fail without a key. |
| 6 | Screenshot 1, metrics | Shows “1₹” fraud prevented, a fixed “+28.5%”, and “No rules fired yet” |
| 6 | Screenshots 3 and 4 | Show the supplier’s full registered account number |
| 7 | Bank details are masked on screen | True on the Suppliers page only |
| 7 | Every action is saved in an audit log | Only approve, discard and supplier edits are |
| 7 | Low-confidence or unreadable invoices always go to the owner | Confidence is not collected. Unreadable invoices are rejected and deleted. |
| 8 | Exportable payment log is a next step | It already works, as CSV, Excel and PDF |

## Stop checklist

Thirteen checks pass and three fail. The failures are limits of this audit and one approval that only you can give.

| # | Check | Result | Evidence |
| --- | --- | --- | --- |
| 1 | Original ZIP unchanged | PASS | `sha256sum` starts `3f8130a6b6112950baae` before and after |
| 2 | Application files unchanged | PASS | Output: `0 of 130 original files changed` |
| 3 | Only `guide-docs/` was added | PASS | `git status --short` new files: `?? guide-docs/` |
| 4 | Lockfile unchanged | PASS | `uv.lock` hash starts `9004ea74ddbc30b554ca` before and after |
| 5 | State file exists and matches the repository | PASS | `guide-docs/guide-state.md:4`: “**Active stage:** 1. Start (repository audit).” |
| 6 | Audit log has a first entry with a real time | PASS | `guide-docs/audit.md:5`: “## Repository Audit, 2026-12-30T14:06:42Z” |
| 7 | First message quoted in full | PASS | `guide-docs/audit.md:9` onward. It was copied out by Claude, so compare it with your prompt. |
| 8 | `guide-history/` untouched | PASS | `ls: cannot access 'guide-history': No such file or directory` |
| 9 | `.env` never opened | PASS | `ls: cannot access '.env': No such file or directory` |
| 10 | No live AI or payment call | PASS | `google-generativeai is not installed` in the test log. No payment API exists in the code. |
| 11 | All 13 feature groups and 9 discrepancies covered | PASS | Feature matrix tab, sections 1 to 13. Discrepancies 1 to 9. |
| 12 | Real test output shown | PASS | `26 failed, 98 passed, 3 skipped, 9 warnings, 2 errors in 1.33s` |
| 13 | Nothing installed for the audit | PASS | `ModuleNotFoundError: No module named 'google.api_core'` was reported, not fixed |
| 14 | Tests run on the pinned versions | FAIL | Output: `Python 3.13.18, pytest-9.1.1`. Pinned: Python 3.12, pytest 8.3.4. |
| 15 | Gemini reading and chat verified | FAIL | Not run. Needs your key and your approval. |
| 16 | User approval of this stage | FAIL, pending | `guide-docs/guide-state.md`: “None recorded yet.” |

**Next:** the Requirements stage waits for your written approval. Please review the three choices at the top of the Remaining work tab first.

# Code map

## Repository overview

The project root is `munimAI/` inside the ZIP: 130 files plus Git history (2 commits, 18 and 20 December 2026). There are no uncommitted content changes, only Windows line endings.

```
munimAI/
├── app.py                    Flask app: all 35 routes, exports, startup (2,097 lines)
├── src/                      17 modules of business logic, AI and data access
│   └── munimai/              empty package stub
├── templates/                13 HTML pages, each with its own CSS and JavaScript
├── data/                     seed CSV files (payments.csv is missing)
├── handbook/payment-policy.md   policy text used for search
├── receipts/                 29 sample invoices, all English PNG
├── tests/                    15 test files, conftest.py, fake_gemini.py, fixtures/
├── kit/                      course plans, module notes, older workflow template
├── README.md  SPEC.md  PROGRESS.md  PPT_SUMMARY.md  MODULE-*.md
├── HOW_MATCHING_WORKS.md  SECURITY_IMPROVEMENTS.md
├── test_api.html  test_formatting.html   manual test pages
├── pyproject.toml  uv.lock  .python-version (3.12)
└── .env.example  .gitignore
```

Excluded from the source audit: `.git/`. The ZIP contains no `.env`, virtual environment, database or cache folder.

### Entry points

- **Backend:** `python app.py` starts Flask on `127.0.0.1:8000` (`app.py:2096-2097`).
- **Frontend:** `/login`, then `/dashboard`.
- **Database:** `init_db()` and `load_all_data()` run whenever `app.py` is imported (`app.py:26-27`).
- **AI:** `call_gemini_vision()` reads invoices, `call_gemini()` answers chat, and `embed_text()` powers policy search.

### Source files

| File | Responsibility | Main functions | Used by | State |
| --- | --- | --- | --- | --- |
| `app.py` | Routes, upload pipeline, masking, exports | 35 routes, `mask_account`, `export_csv/excel/pdf` | Browser | Incomplete: mixes routing with payment logic |
| `src/db.py` | Tables and seed loading | `init_db`, `load_csv`, `get_connection` | Almost everything | Works. Foreign keys are declared but not switched on. |
| `src/auth.py` | Passwords and sessions | `login`, `create_session`, `get_session_user` | `app.py` | Complete for one user |
| `src/invoice_reader.py` | Ask Gemini for fields, validate, save | `read_invoice`, `validate_extraction` | `app.py` | Incomplete: no confidence |
| `src/gemini_client.py` | Gemini calls with retries | `call_gemini`, `call_gemini_vision` | Reader, agent, `app.py` | Not verified live. PDF branch looks broken. |
| `src/supplier_matcher.py` | Exact supplier name match | `find_matching_suppliers` | `app.py` | Works. Returns full bank details. |
| `src/order_matcher.py` | Score orders, find duplicates | `find_matching_orders`, `check_duplicate_invoice`, `link_invoice_to_order` | `app.py`, processor | Partly broken: linking always fails |
| `src/bank_validator.py` | Compare bank details | `validate_bank_details`, `flag_invoice_mismatch` | Processor | Works. Leaks full numbers. |
| `src/payment_processor.py` | Gather data, call the engine, save | `process_confirmed_invoice`, `match_purchase_order`, `execute_payment` | `app.py` | Incomplete. `execute_payment` is unused. |
| `src/decide_payment.py` | Payment rules | `decide_payment` and five check functions | Processor | Conflicts with `SPEC.md` |
| `src/duplicate_tracker.py` | Duplicate log and counts | `log_duplicate_detection`, `get_duplicate_stats` | `app.py` | Never receives a record |
| `src/dashboard.py` | Week totals, log sentences | `week_bounds`, `weekly_summary`, `log_line` | `app.py`, processor | Works. Time-zone fault at the week edge. |
| `src/invoices_list.py` | Invoice lists and counts | `get_all_invoices`, `get_invoice_stats` | `app.py` | Works |
| `src/invoices_store.py` | Six invented invoices | `get_all_invoices` | Agent, MCP server | Mock data |
| `src/agent.py` | Chat answers | `answer` | `app.py` | Incomplete: mock data, one AI call |
| `src/guard.py` | Refuse risky chat commands | `refusal_for` | Agent | Partial patterns |
| `src/rag.py` | Policy search | `load_policy`, `search`, `embed_text` | `app.py` | Not verified live |
| `src/mcp_server.py` | MCP tool wrapper (a standard way to offer tools to an AI) | `get_invoices` | Nothing | Unused |

## Architecture

Every invoice enters through one route, `POST /api/chat-upload-invoice`, and payment decisions are made in four different places, not only in the engine.

```
UPLOAD
Browser (chat.html)
  → POST /api/chat-upload-invoice         login cookie + file extension check
  → save to uploads/<time>_<name>
  → invoice_reader.read_invoice           → Gemini vision, call 1 → validate → INSERT invoices
  → supplier_matcher (exact name)
  → order_matcher.check_duplicate_invoice
        duplicate → DELETE row and file → HTTP 400            [decision A]
  → order_matcher.find_matching_orders    result overwritten later
  → Gemini vision, call 2 (description)   page never shows it
  → owner_confirmed = 1                   set by code, not by the owner
  → payment_processor.process_confirmed_invoice
        supplier unknown → waiting_for_review                 [decision B]
        bank_validator: account or IFSC differs → flagged     [decision B]
        match_purchase_order (5% or Rs 100, newest first)
        decide_payment: PAY-002 → PAY-006 → PAY-003 → PAY-004 → AUTO-001   [decision C]
  → UPDATE invoices → JSON → chat card

LIMIT CHANGE
Browser (settings.html) → POST /api/settings/autopay
  → UPDATE shop → UPDATE flagged invoices to autopaid         [decision D]

OWNER REVIEW
Browser (invoices.html) → password → confirm-flagged or discard
  → UPDATE or DELETE invoices + INSERT invoice_audit_log

CHAT
Browser (chat.html) → POST /api/chat → policy search (in memory)
  → guard → invoices_store (6 invented invoices) → Gemini text → reply
```

### The 17 steps traced

1. **Start.** Importing `app.py` creates tables, loads CSV files and, if a key exists, sends each policy rule to Gemini for embedding. So tests that import `app` can call Gemini (`app.py:26-42`).
2. **Login and sessions.** The password is checked with scrypt. A random token is stored in `sessions` for 24 hours and sent as an HttpOnly cookie. `Secure` and `SameSite` are not set (`app.py:124`).
3. **Requests.** Pages use `fetch()` with JSON. Each route calls `get_current_user()` itself. `require_login()` is an empty function (`app.py:61-69`).
4. **File storage.** Only the extension is checked. The name is reduced to its last part, so a path like `../../x.png` stayed inside `uploads/`. There is no size limit: a 60 MB file was accepted.
5. **Extraction.** `read_invoice()` sends the image and a fixed prompt at temperature 0 and asks for JSON (`src/invoice_reader.py:18-51`).
6. **Validation.** Supplier, number, date and amount must exist. Negative, zero and future-dated values pass (`src/invoice_reader.py:110-150`).
7. **Matching.** Supplier names must match exactly, ignoring case. Orders are matched twice by two functions that can disagree. The second one wins.
8. **Duplicates.** One database query on exact number, or same amount within Rs 1 and one day (`src/order_matcher.py:403-421`).
9. **Bank details.** Compared twice: first with clean-up of spaces and case, then strictly inside the engine.
10. **Engine.** Five checks in order. See the Feature matrix tab.
11. **Reaching the owner.** Flagged invoices show on the dashboard and the Invoices page. There is no notification.
12. **Confirm or reject.** Both need the password. Confirm sets the invoice to paid without re-checking any rule. Reject deletes the row.
13. **Audit log.** Two tables: `invoice_audit_log` (approve, discard) and `supplier_changes`. The Audit page shows only the first.
14. **Chat.** Guard, then six invented invoices as context, then one Gemini call.
15. **Policy search.** Runs only if the message contains “rule”, “policy”, “PAY-” or “AUTO-”. Citations are any rule IDs found in the reply text. They are not checked against the search results.
16. **Database work.** Every step opens its own connection and commits alone. One upload is several separate transactions, so a crash can leave a half-processed invoice.
17. **Test mode.** No payment provider exists in the code. “Paid” is only a database value.

## Disconnected, duplicate and unused parts

| Part | Problem | Evidence |
| --- | --- | --- |
| Owner confirm-and-correct screen | Links point to `/upload-invoice`, which has no route | `templates/invoices.html:9`, 404 in the run |
| Two order matchers | `find_matching_orders` picked PO-001, then `match_purchase_order` saved PO-021 for the same invoice | `src/payment_processor.py:64-83` |
| Three tolerance rules | 5% or Rs 100, a 5% score, and 1% or Rs 50 | `payment_processor.py:43`, `order_matcher.py:31`, `decide_payment.py:18` |
| Two duplicate checks | The engine’s check reads the `payments` table, which nothing ever writes to | `src/payment_processor.py:222-227` |
| Two invoice sources | Pages read the database. Chat reads `_INVOICES`. | `src/agent.py:7` |
| `link_invoice_to_order` | Updates a column, `updated_at`, that does not exist, so it always fails quietly | `src/order_matcher.py:367` |
| `execute_payment` | Never called | `src/payment_processor.py:328` |
| Signed approval links | Module removed. Its table, two templates, tests and guard messages remain. | `src/guard.py:85, 101` |
| `invoice_result.html` | Nothing sends a user to it | `app.py:1607` |
| `MAX_AI_CALLS = 4` | Defined but never used. The agent makes one call. | `src/agent.py:18` |
| `langgraph`, `langchain-google-genai`, `pypdf` | Pinned but never imported | `pyproject.toml` |
| `/test-api` | Debug page, open without login | `app.py:651-654` |
| Matched-order panel | JavaScript expects a list but the API returns an object. Shows “Failed to load order details”. | `templates/invoice_detail.html:271-274` |

## API endpoints

There are 35 routes: 23 API endpoints and 12 page routes. The README claims 25+ API endpoints. Every data route returned 401, or redirected to login, when called without a session.

| Group | Method and path | Purpose | Protection |
| --- | --- | --- | --- |
| Auth | `POST /api/login` | Start a session | Open. No limit on attempts. |
| Auth | `POST /api/logout` | End a session | Open |
| Invoices | `POST /api/chat-upload-invoice` | Upload, read and decide | Login |
| Invoices | `GET /api/invoices` | List all, no paging | Login |
| Invoices | `POST /api/invoices/<id>/confirm-flagged` | Approve | Login + password |
| Invoices | `DELETE /api/invoices/<id>/discard` | Delete, even if already paid | Login + password |
| Audit | `GET /api/invoices/audit`, `GET /api/audit-log` | Same data twice, last 100 | Login |
| Suppliers | `GET /api/suppliers` | Masked list | Login |
| Suppliers | `POST /api/suppliers` | Add or edit | Login + password |
| Suppliers | `POST /api/suppliers/<id>/details` | Full bank details | Login + password. Viewing is not logged. |
| Suppliers | `GET /api/suppliers/audit` | Last 50 changes | Login. No page uses it. |
| Orders | `GET /api/orders`, `POST /api/orders` | List, create | Login |
| Orders | `PUT /api/orders/<id>` | Edit | Login. No password or audit entry. |
| Orders | `POST /api/orders/match`, `GET /api/orders/<id>/invoices` | Match, linked invoices | Login. No page uses them. |
| Settings | `GET /api/settings` | Read settings | Login |
| Settings | `POST /api/settings/autopay` | Change limit **and approve invoices** | Login only |
| Settings | `POST /api/settings/budget` | Change budget | Login only |
| Reports | `GET /api/metrics/duplicates` | Duplicate counts, always 0 | Login |
| Reports | `GET /api/dashboard/export` | CSV, Excel, PDF. Ignores the week asked for. | Login |
| Chat | `POST /api/chat` | Ask the assistant | Login |

Page routes: `/`, `/login`, `/dashboard`, `/invoices`, `/invoice/<id>`, `/invoice-result`, `/suppliers`, `/orders`, `/settings`, `/audit`, `/chat`, `/test-api`.

**Validation and errors.** Text sent as a budget gives HTTP 500. The value `NaN` (not a number) is accepted, and the dashboard then fails with HTTP 500. Orders can be created for suppliers that do not exist.

## Database

The database is one SQLite file, `munimai.db`. `init_db()` creates 11 tables. A twelfth, `invoice_audit_log`, is created inside four different routes.

| Table | Holds | Rows after first start | Notes |
| --- | --- | --- | --- |
| `shop` | Budget, limits, tolerance | 1 | Tolerance values are never read by the engine |
| `users` | Login | 1 | README says 2 |
| `suppliers` | Bank details, plain text | 8 |  |
| `orders` | Purchase orders | 24 | No “used” or “closed” state |
| `invoices` | Everything about an invoice | 0 | No unique rule on supplier and number |
| `payments` | Past payments | 0 | README says 6. Seed file is missing. |
| `supplier_changes` | Supplier edits, masked | 0 |  |
| `invoice_audit_log` | Approve, discard | 0 | Created late |
| `duplicate_detections` | Blocked duplicates | 0 | Never filled |
| `sessions` | Login sessions | 0 | Expired rows are never removed |
| `policy_rules` | Policy vectors | 0 | Never used |
| `approval_decisions` | Signed-link decisions | 0 | Left over |

- **Relationships:** foreign keys are written in the table definitions, but `PRAGMA foreign_keys` returned 0, so SQLite ignores them.
- **Indexes:** only the automatic ones for primary and unique keys.
- **Migrations:** none. Changing a table means deleting the database.
- **README differences:** it lists a `policy_embeddings` table that does not exist and omits `approval_decisions`.

# Feature matrix

## Payment rules as implemented

The engine has five rules plus one fail-safe, all in `src/decide_payment.py`. It imports no AI, database or clock code, and 200 repeats of one input gave one identical result.

| Order | Rule | Condition | Outcome and reason | Stops here? | Function and line | Tests |
| --- | --- | --- | --- | --- | --- | --- |
| 0 | `FAIL_SAFE` | Supplier ID, number, amount or date missing | Hold, `missing_data` | Yes | `decide_payment`, 300-312 | 1, failing on the outcome word |
| 1 | `PAY-002` | Same supplier and number, or same supplier, amount and date, in the `payments` table | Block, `duplicate` | Yes, if found | `check_duplicate`, 35 | 4: 1 passes, 3 fail on the word |
| 2 | `PAY-006` | Account, IFSC or UPI differs in any character | Hold, `bank_changed` | Yes, if different | `check_bank_details`, 79 | 3, failing on the word |
| 3 | `PAY-003` | An order was supplied and the amount is within 1% or Rs 50 | **Autopaid** | **Yes, on success** | `check_order_match`, 123, and 339-350 | 4: 2 pass, 2 fail on behaviour |
| 4 | `PAY-004` | Paid this week + this invoice is over budget | Hold, `over_budget` | Yes, if over | `check_budget`, 161 | 3, all fail on behaviour |
| 5 | `AUTO-001` | Amount within limit, supplier paid before, no order-like text, confidence reached | Autopaid, or hold with `over_limit`, `new_supplier`, `suspicious_text`, `low_confidence` | Last | `check_auto_pay_eligibility`, 189 | 5: 1 fails on the word, 4 on behaviour |

No rule decision is written to an audit table. The outcome is saved on the invoice row only.

### What this means in the running app

- **`PAY-002` never fires.** The `payments` table is empty and nothing writes to it. Duplicates are caught earlier, in `app.py`, and deleted. So no invoice ever shows as Blocked.
- **`PAY-003` success skips two mandatory checks.** Failure does not hold the invoice. It just moves on to the budget check.
- **`AUTO-001` always fails**, for three separate reasons: the limit reads as 0, payment history is always empty, and confidence is never supplied.
- **The suspicious-text check looks for the wrong words.** The handbook lists “urgent”, “pre-approved” and “skip checks”. The code looks for “PO-123”, “order 12” and “purchase order”, and only the invoice number ever reaches it.
- **Two rules have no code:** `PAY-001` exists as an unnumbered supplier check, and `PAY-005` appears only in the README.

## Features 1 to 5

“Run” means the audit drove the real code offline with canned AI answers. “Browser” means it was clicked through in Chrome. “Read” means source only.

### 1. Authentication and security

| Feature | Status | What exists | What is missing | Evidence | Verification |
| --- | --- | --- | --- | --- | --- |
| Login, logout | VERIFIED COMPLETE | Form, API, session row | Attempt limit. 30 wrong tries in a row were all accepted for checking. | `app.py:106-138` | Run, `test_login_success`, `test_logout` pass |
| Password hashing | CONFLICTING | Werkzeug scrypt, with a salt | README and deck say bcrypt | `src/auth.py:10-23` | Run. Two tests fail because they pass arguments in the wrong order. |
| Sessions | VERIFIED COMPLETE | Random token, 24-hour expiry | Clean-up of expired rows | `src/auth.py:26-74` | `test_session_expiry` passes |
| Cookie security | PARTIALLY IMPLEMENTED | `HttpOnly` | `Secure`, `SameSite`, and protection from forged cross-site requests on upload | `app.py:124` | Run, header inspected |
| Protected endpoints | VERIFIED COMPLETE | Check in every data route | `/test-api` is open | `app.py:651` | Run over all 35 routes |
| Password re-entry | PARTIALLY IMPLEMENTED | Approve, discard, supplier edit and view | Limit and budget changes, order edits | `app.py:208, 300, 808` | Run |
| Authorization (roles) | NOT IMPLEMENTED | One owner account | Not needed for one shop | `data/users.csv` | Read |
| Bank-detail masking | PARTIALLY IMPLEMENTED | Supplier list and chat context | Upload reply, reasons, pages, export, log | `app.py:1513`, `src/bank_validator.py:125` | Run |
| Input validation | PARTIALLY IMPLEMENTED | Orders, required invoice fields | Settings, suppliers, amounts, dates | `app.py:217, 309, 440` | Run |
| Output safety (XSS) | NOT IMPLEMENTED on chat | Server templates escape text | Chat, supplier, order and audit pages insert raw text | `templates/chat.html:520` | Browser: script ran |
| Error handling | PARTIALLY IMPLEMENTED | Try and except in most routes | Internal error text is returned to the browser | `app.py:294, 1528` | Read |
| File-upload security | PARTIALLY IMPLEMENTED | Extension list, content type check before Gemini | Size limit, retention rule for stored bills | `app.py:1293-1312` | Run |
| Path traversal | VERIFIED COMPLETE | Only the last part of the name is kept | - | `app.py:1311` | Run |
| Chat command refusal | PARTIALLY IMPLEMENTED | Pattern guard | Misses “Pay Sharma Traders 5000” and Hindi. Wrongly refuses “What do I need to pay this week?” | `src/guard.py:73-95` | Run, 9 tests pass |
| Safe server mode | NOT IMPLEMENTED | - | `debug=True` exposes a code console if the port is reachable | `app.py:2097` | Read |

### 2. Invoice management and extraction

| Feature | Status | What exists | What is missing | Evidence | Verification |
| --- | --- | --- | --- | --- | --- |
| JPG, JPEG, PNG upload | IMPLEMENTED, NOT VERIFIED | Accepted, sent to Gemini | A recorded live result | `app.py:1293` | Upload path run with canned answers |
| PDF upload | BLOCKED / UNVERIFIABLE | Code branch | Calls `genai.types.Part` and `Blob`, which the pinned library’s `content_types.py` does not define. Likely fails every time. | `src/gemini_client.py:281` | Needs the library installed |
| Upload from Invoices page | NOT IMPLEMENTED | Button | The `/upload-invoice` page | `templates/invoices.html:9` | Browser: 404 |
| Upload limits | NOT IMPLEMENTED | - | Size limit | `app.py` | Run: 60 MB accepted |
| Supplier, number, date, amount | IMPLEMENTED, NOT VERIFIED | Prompt and validation | Accuracy measurement | `src/invoice_reader.py:18-51` | 15 parsing tests pass, none reads an image |
| Account, IFSC, UPI | IMPLEMENTED, NOT VERIFIED | Prompt | Accuracy measurement | `src/invoice_reader.py:36-38` | Same |
| Tax and total | PARTIALLY IMPLEMENTED | Total only | Tax. Not required by `SPEC.md`. | `src/invoice_reader.py:35` | Read |
| English | IMPLEMENTED, NOT VERIFIED | Prompt, 29 samples | Recorded results | `receipts/` | Not run live |
| Hindi, Marathi | IMPLEMENTED, NOT VERIFIED | Prompt text only | Any sample invoice | `tests/fixtures/invoices/README.md` lists files that do not exist | None |
| Devanagari numerals | IMPLEMENTED, NOT VERIFIED | A line in the prompt | Conversion in code. A date in Devanagari digits was rejected. | `src/invoice_reader.py:27` | Run |
| Extraction confidence | NOT IMPLEMENTED | A setting and an engine check | Request, storage, use | `src/payment_processor.py:251-261` | Read |
| Low confidence, missing fields | NOT IMPLEMENTED | Error message | Owner review. The file is deleted and no record is kept. | `app.py:1321-1328` | Run |
| Owner confirms what was read | NOT IMPLEMENTED | Column `owner_confirmed` | The screen. Code sets the flag itself. | `app.py:1453-1470` | Run |

### 3. Supplier management

| Feature | Status | What exists | What is missing | Evidence | Verification |
| --- | --- | --- | --- | --- | --- |
| List and search | VERIFIED COMPLETE | Masked cards | - | `app.py:350-374` | Run, browser |
| Create | PARTIALLY IMPLEMENTED | API | Form hides the password box, sends no ID, and fails | `templates/suppliers.html:365-441` | Browser: “Network error” |
| Edit | PARTIALLY IMPLEMENTED | API | Form sends `PUT /api/suppliers/<id>`, which has no route | `templates/suppliers.html:437-438` | Browser: “Network error” |
| Deactivate | NOT IMPLEMENTED | A dropdown | The API ignores `status` | `app.py:486-493` | Run |
| Field checks | NOT IMPLEMENTED | - | A supplier with a blank ID and name was saved | `app.py:440-444` | Run |
| Identity matching | VERIFIED COMPLETE | Exact name, any case | Handling of spelling differences | `src/supplier_matcher.py:91` | Run |
| Bank, IFSC, UPI storage | IMPLEMENTED, NOT VERIFIED | Plain-text columns | Encryption, if real data is ever used | `src/db.py:62-69` | Read |
| Bank verification | VERIFIED COMPLETE | Any difference is held | One clear message instead of two paths | `src/bank_validator.py` | Run |
| Change history | PARTIALLY IMPLEMENTED | Masked log | Any page showing it, payment history | `app.py:519` | Run |

### 4. Purchase orders

| Feature | Status | What exists | What is missing | Evidence | Verification |
| --- | --- | --- | --- | --- | --- |
| List and filter | VERIFIED COMPLETE | 24 rows, filters | - | `templates/orders.html` | Browser |
| Create, edit | PARTIALLY IMPLEMENTED | API with checks | Any form or button. Supplier existence check. | `app.py:744-869` | Run, browser |
| Matching | PARTIALLY IMPLEMENTED | Two matchers | One correct choice. A Rs 12,000 bill was saved against a Rs 12,600 order although an exact one existed. | `src/payment_processor.py:64-83` | Run |
| Tolerance | CONFLICTING | Three fixed values | Use of the `shop` settings | See Discrepancy 3 | Run |
| Partial billing | NOT IMPLEMENTED | - | Tracking of amount left on an order | - | Read |
| Used or closed orders | NOT IMPLEMENTED | - | One order was billed and paid three times | `src/db.py:74-84` | Run |
| Missing order | CONFLICTING | Passes to later checks | A hold, as the handbook requires | `src/decide_payment.py:340` | Run |

### 5. Duplicate detection

Duplicates are checked in backend code only. The page and the database add no protection.

| Feature | Status | What exists | What is missing | Evidence | Verification |
| --- | --- | --- | --- | --- | --- |
| By invoice number | PARTIALLY IMPLEMENTED | Exact text match | Ignoring case, spaces and hyphens | `src/order_matcher.py:403-407` | Run |
| By supplier, amount, date | PARTIALLY IMPLEMENTED | Within Rs 1 and one day | Exact date. A genuine next-day dairy bill for the same amount was rejected and deleted. | `src/order_matcher.py:415-421` | Run |
| Against payment records | NOT IMPLEMENTED in practice | Engine check | Any row in `payments` | `src/payment_processor.py:222` | Run |
| Unknown suppliers | NOT IMPLEMENTED | - | The same bill was stored twice | `app.py:1345` | Run |
| Detection log | PARTIALLY IMPLEMENTED | Table, API, dashboard card | Working call. `supplier_name` is undefined. | `app.py:1363` | Run: 0 rows |
| Database rule | NOT IMPLEMENTED | - | Unique rule on supplier and number | `src/db.py:89-120` | Run |
| Simultaneous uploads | NOT IMPLEMENTED | - | Both copies were Autopaid | `app.py:1343-1476` | Run |

## Features 6 to 13

### 6. Decision engine

| Feature | Status | What exists | What is missing | Evidence | Verification |
| --- | --- | --- | --- | --- | --- |
| Independent of AI | VERIFIED COMPLETE | Plain function | - | `src/decide_payment.py:1-5` | Run: 200 identical results |
| Rule order and safety | CONFLICTING | Five rules | All mandatory checks before payment | `src/decide_payment.py:339-350` | Run, 9 tests fail on behaviour |
| One place for decisions | PARTIALLY IMPLEMENTED | Engine | Three other code paths also decide | See Code map | Run |

### 7. Budget and auto-pay

| Feature | Status | What exists | What is missing | Evidence | Verification |
| --- | --- | --- | --- | --- | --- |
| Weekly total from the database | PARTIALLY IMPLEMENTED | Sums Autopaid invoices | Pending amounts, which `SPEC.md` counts | `src/dashboard.py:399-445` | Run |
| Monday to Sunday | VERIFIED COMPLETE | `week_bounds` | - | `src/dashboard.py:11-49` | 6 tests pass |
| India time | PARTIALLY IMPLEMENTED | Week edges in IST | Stored times are UTC. A payment at 02:00 on Monday counted in the previous week. | `src/dashboard.py:417-440` | Run |
| Budget exceeded | PARTIALLY IMPLEMENTED | Hold | Applies only when no order matches | `src/decide_payment.py:352` | Run |
| Auto-pay limit | PARTIALLY IMPLEMENTED | Setting, page | Engine reads the wrong name and gets 0 | `src/decide_payment.py:207` | Run |
| Supplier history | PLACEHOLDER / MOCK | Check in the engine | Payment rows | `src/db.py:276` | Run: 0 rows |
| Confidence threshold | NOT IMPLEMENTED in practice | Setting | A confidence value | `src/decide_payment.py:247` | Run |
| Suspicious text | PARTIALLY IMPLEMENTED | Order-like patterns | The handbook’s words, and invoice text to search | `src/decide_payment.py:231-244` | Run |

### 8. Owner review

| Feature | Status | What exists | What is missing | Evidence | Verification |
| --- | --- | --- | --- | --- | --- |
| Flagged list with reasons | VERIFIED COMPLETE | Tab with reason | Plain wording. Shows codes such as `over_limit`. | `templates/invoices.html:123-183` | Run |
| Blocked invoices visible | NOT IMPLEMENTED in practice | Table section | Any blocked row. Duplicates are deleted. | `app.py:1375` | Run: 0 rows |
| Confirm | PARTIALLY IMPLEMENTED | Password, status check, audit | Re-check of budget and duplicates | `app.py:953-1057` | Run: no password 400, wrong 401, right 200, repeat 400 |
| Reject | PARTIALLY IMPLEMENTED | Password, audit | Keeping the record. Refusing paid invoices. | `app.py:1060-1151` | Run: a paid invoice was deleted |
| Status badges | PARTIALLY IMPLEMENTED | List page | Detail page checks for `PAY`, `hold`, `BLOCK`, which are never stored | `templates/invoice_detail.html:30-41` | Browser |

### 9. Dashboard and analytics

| Feature | Status | What exists | What is missing | Evidence | Verification |
| --- | --- | --- | --- | --- | --- |
| Budget, paid, flagged, remaining | VERIFIED COMPLETE | Database values | Remaining also subtracts invoices that will never be paid | `src/dashboard.py:115-122` | Run, browser |
| “+28.5%” badge | PLACEHOLDER / MOCK | Fixed text | A calculation | `templates/dashboard.html:359` | Browser |
| Average per week | PLACEHOLDER / MOCK | This week divided by 4 | A real average | `templates/dashboard.html:361` | Read |
| Matching accuracy | PLACEHOLDER / MOCK | Share of invoices with an order. 100% when empty. | A comparison with correct answers | `templates/dashboard.html:887-890` | Browser |
| Rules compliance | PLACEHOLDER / MOCK | Always 100% | A calculation | `templates/dashboard.html:942-945` | Browser |
| Fraud prevented | PARTIALLY IMPLEMENTED | Database value | Correct arguments. Shows the amount plus 1, so 0 appears as “1₹”. | `templates/dashboard.html:940, 1073` | Browser |
| Rules and fraud breakdown | PARTIALLY IMPLEMENTED | Panels | The API omits `decided_by` and `reason`, so they stay empty or 0 | `app.py:604-609` | Browser |
| Status chart | IMPLEMENTED, NOT VERIFIED | Real data | Offline copy of the chart library | `templates/dashboard.html:661-752` | Library blocked in the audit |
| Spending trend | PARTIALLY IMPLEMENTED | Real data | Autopaid invoices. They have no `paid_at`, so they are left out. | `templates/dashboard.html:755` | Run |
| Recent activity, payment log | VERIFIED COMPLETE | Real rows, plain sentences | Order and bank details. Checks are saved in a form the page cannot read. | `src/payment_processor.py:295` | Run |
| “This month” button | PLACEHOLDER / MOCK | Button | Any action | `templates/dashboard.html:299` | Read |
| Export | VERIFIED COMPLETE | CSV, Excel, PDF | Week choice, charts, safe handling of `=` and `<` in names | `app.py:1674-2093` | Run |

### 10. AI assistant and policy search

| Feature | Status | What exists | What is missing | Evidence | Verification |
| --- | --- | --- | --- | --- | --- |
| Chat page | IMPLEMENTED, NOT VERIFIED | Page and route | A recorded live reply | `app.py:1167-1272` | Run with a stand-in reply |
| Invoice answers | PLACEHOLDER / MOCK | Six invented invoices | Real records, budget and suppliers | `src/invoices_store.py:8-105` | Run: a real invoice was not in the context |
| Read-only | VERIFIED COMPLETE | No pay, approve or edit function is reachable | - | `src/agent.py` | Read, run |
| Maximum 4 AI calls | PLACEHOLDER / MOCK | An unused constant | Not needed while only one call is made | `src/agent.py:18` | Read |
| Policy loading and embeddings | IMPLEMENTED, NOT VERIFIED | Five rules, `gemini-embedding-2` | Live check. Refresh when settings change. | `src/rag.py:168-230` | 8 tests use random stand-in vectors. One passes only about half the time. |
| Vector storage | NOT IMPLEMENTED | Memory only | Use of `policy_rules` | `src/rag.py:234` | Run |
| Retrieval | IMPLEMENTED, NOT VERIFIED | Top three rules | A cut-off for poor matches | `src/rag.py:115-149` | Not run live |
| Citations | PARTIALLY IMPLEMENTED | Rule IDs found in the reply | Check against retrieved rules. `found_rule_ids` is unused. | `app.py:1242-1248` | Read |
| No key or quota | IMPLEMENTED, NOT VERIFIED | Friendly error, retries | - | `src/gemini_client.py:139-190` | Stand-in library only |

### 11. Audit logging

| Event | Status | Evidence |
| --- | --- | --- |
| Owner approval and rejection | VERIFIED COMPLETE | `app.py:1025, 1117` |
| Supplier and bank changes | PARTIALLY IMPLEMENTED: saved and masked, but not on the Audit page | `app.py:476-511` |
| Automatic decisions, flags | NOT IMPLEMENTED: saved on the invoice row only | Run: 0 audit rows |
| Duplicates | NOT IMPLEMENTED: logging crashes, row deleted | `app.py:1363` |
| Uploads, extraction, login, logout | NOT IMPLEMENTED | Run |
| Limit and budget changes | NOT IMPLEMENTED: server text log only | `app.py:242, 334` |
| Order edits, viewing bank details | NOT IMPLEMENTED | Run |
| Protection from change | NOT IMPLEMENTED: ordinary rows, no database guard | Run: no triggers |

### 12. Payment execution and test mode

| Question | Answer | Evidence |
| --- | --- | --- |
| What does Autopaid do? | It sets `decision` to `autopaid`. `payment_status`, `paid_at` and `transaction_id` stay empty. | Run |
| What does owner approval do? | Also sets `payment_status` to `completed` and `paid_at`. No transaction ID. | `app.py:1001-1010` |
| Is there a payment API? | No. `execute_payment` would invent an ID, and nothing calls it. | `src/payment_processor.py:328-399` |
| Is there a mock gateway? | No. `SPEC.md` requires one with protection from paying twice. | `gateway.py` is missing |
| Status | PLACEHOLDER / MOCK. Every “Paid” is a simulated decision, not a transaction. |  |

### 13. Database and API

| Feature | Status | What is missing |
| --- | --- | --- |
| Tables and start-up | VERIFIED COMPLETE | `payments.csv` seed file |
| Links between tables | PARTIALLY IMPLEMENTED | Switching foreign keys on |
| Indexes and unique rules | NOT IMPLEMENTED | Unique supplier and invoice number |
| Transactions | PARTIALLY IMPLEMENTED | One transaction per payment decision |
| Migrations | NOT IMPLEMENTED | A way to change tables safely |
| Paging and filtering | PARTIALLY IMPLEMENTED | Server-side paging. Filters run in the browser. |
| Consistent errors | PARTIALLY IMPLEMENTED | Bad settings values give HTTP 500 |

# Tests and discrepancies

## Test results

The documented command, `pytest`, runs no tests at all: two files fail to load and it stops. Forcing it past those files gave 98 passed, 26 failed and 3 skipped.

| Measure | Count |
| --- | --- |
| Test files | 15 |
| Test functions | 157 |
| Could be loaded | 127 |
| Could not be loaded | 30 (19 in `test_links.py`, 11 in `test_gemini.py`) |
| Passed / failed / skipped | 98 / 26 / 3 |

**Conditions.** Tests ran in a scratch copy, with no API key. Nothing was installed, as you asked. The workspace had Python 3.13, Flask 3.1.3 and pytest 9.1.1, not the pinned 3.0.3 and 8.3.4, and no Google library. Rerun on your own machine to confirm.

### Real output, documented command

Both outputs are cut to the lines that matter. No line was reworded.

```
$ pytest
collected 127 items / 2 errors
tests/test_gemini.py:7: in <module>
    from google.api_core import exceptions as google_exceptions
E   ModuleNotFoundError: No module named 'google.api_core'
tests/test_links.py:8: in <module>
    from src.links import sign, make_token, check_token, record_decision, make_approval_message
E   ModuleNotFoundError: No module named 'src.links'
!!!!!!!!!!!!!!!!!!! Interrupted: 2 errors during collection !!!!!!!!!!!!!!!!!!!!
============================== 2 errors in 0.23s ===============================
```

### Real output, continuing past load errors

```
$ pytest --continue-on-collection-errors -v --tb=line
======== 26 failed, 98 passed, 3 skipped, 9 warnings, 2 errors in 1.33s ========
```

`src.links` is missing from the repository, so `test_links.py` fails everywhere. `google.api_core` is missing only from the audit workspace.

| File | Passed | Failed | Skipped | Why it failed |
| --- | --- | --- | --- | --- |
| `test_decide_payment.py` | 5 | 17 | 0 | 8 expect old words such as `hold`. 9 expect checks that `PAY-003` now skips. |
| `test_scope.py` | 0 | 4 | 0 | Calls live Gemini and is not marked as live |
| `test_supplier_matcher.py` | 5 | 3 | 0 | Needs `munimai.db` to exist. With it, one still fails because it expects loose matching. |
| `test_auth.py` | 7 | 1 | 0 | Test passes password and hash in the wrong order |
| `test_suppliers.py` | 3 | 1 | 0 | Same wrong order |
| `test_agent.py` | 3 | 0 | 3 | Skipped without a key |
| `test_dashboard.py` | 28 | 0 | 0 |  |
| `test_invoice_reader.py` | 15 | 0 | 0 |  |
| `test_guard.py` | 9 | 0 | 0 |  |
| `test_invoices_tool.py` | 9 | 0 | 0 |  |
| `test_rag.py` | 8 | 0 | 0 | One test is random: it passed 15 of 30 fresh runs |
| `test_orders.py` | 5 | 0 | 0 |  |
| `test_citation.py` | 1 | 0 | 0 |  |

### What the passes do not prove

- `test_orders.py` checks Python arithmetic and raw SQL. It never calls the app.
- `test_audit_log_written` inserts its own audit row, then finds it.
- `test_read_invoice_success` never calls `read_invoice`.
- `test_citation.py` tests a function defined inside the test file.

### Coverage of the test suite

| Question | Answer |
| --- | --- |
| Fake Gemini service? | Yes, `tests/fake_gemini.py`, used by `test_gemini.py` only |
| Isolated database? | Partly. `temp_db` is in memory, but `test_links.py`, `test_supplier_matcher.py` and importing `app` use the real `munimai.db`. |
| Needs an API key? | Yes for 4 scope tests. With a stand-in library and no key, 8 of 9 offline Gemini tests also failed. |
| Can plain `pytest` call Gemini? | Yes, if a key is set: scope tests, 3 agent tests, 2 “live” tests and `app` start-up. `RUN_LIVE` is never checked. |
| Payment decisions? | 22 unit tests, 17 failing |
| Security? | Guard, hashing and masking helpers only. No route, upload or XSS test. |
| Integration or browser tests? | None. No test sends a request to a route. |
| Edge cases? | Good boundary cases for amounts and weeks. None for repeats, bad values or simultaneous use. |
| Not covered at all | `app.py` routes, `payment_processor`, `order_matcher`, `bank_validator`, `duplicate_tracker`, `invoices_list`, `mcp_server` |

## What the audit runs showed

These runs used the unmodified app code in a scratch copy. Gemini was replaced by fixed answers, so they prove what the code does with a reading, not how well Gemini reads. Lines are shortened and account numbers are hidden.

```
Budget Rs 1, auto-pay limit Rs 1, invoice Rs 12,750
  decision=autopaid decided_by=PAY-003

24 invoices, one per sample order, budget Rs 60,000
  autopaid 21 of 24, total Rs 113250

Same bill, number edited, two days later
  'KG/2024/0892'  autopaid
  'KG-2024-0892'  autopaid
  'kg/2024/0892 ' autopaid

Three bill numbers against order PO-012
  autopaid, autopaid, autopaid

Paid invoice discarded, then uploaded again
  first: autopaid   discard: success   again: autopaid

One invoice uploaded twice at the same moment
  parallel: autopaid   parallel: autopaid

Bill Rs 9,300 against order Rs 9,000, limit re-saved at its current value, no password
  before: waiting_for_review (AUTO-001, over_limit)
  {'autopay_limit': 10000, 'invoices_moved': 1, 'success': True}
  after: autopaid, payment_status=completed, audit rows: 0

Small clean bill, Rs 500, supplier paid before
  waiting_for_review: 'Amount Rs 500.0 exceeds auto-pay limit Rs 0'

Duplicate upload
  HTTP 400 Duplicate invoice   duplicate_detections rows: 0   metrics total_count: 0

Changed bank account
  decision=flagged   full supplier account in API reply: True
  /dashboard True   /invoices True   CSV export True   server log True

Payment on Monday at 02:00 India time
  counted this week: 0 (should be 1)   counted in previous week: 1 (should be 0)

Script in a supplier name, uploaded in the browser
  budget before: 60000   script ran: True   budget after: 777777
```

### Not checked

- **Live Gemini.** No calls were made, so reading accuracy, speed, chat quality and policy search quality are unknown.
- **PDF reading.** The pinned Google library is not installed here. To check it, run `python -c "import google.generativeai as g; print(hasattr(g.types,'Part'), hasattr(g.types,'Blob'))"`. Two `False` answers mean PDF reading cannot work.
- **MCP server.** `fastmcp` is not installed here, and nothing in the app uses the server.
- **Test coverage percentage.** The README’s coverage command fails, because `pytest-cov` is not a listed dependency.

## Known discrepancies

All nine reported issues were checked. Seven are confirmed as described, and two are confirmed with a different answer than expected.

### 1. Order matching skips later checks: confirmed

- **Documents say:** `README.md:135` says “AUTO-APPROVE (skip further checks)”. `SPEC.md:188-197`, the handbook and the deck require every check to pass.
- **Code does:** returns Autopaid as soon as the order matches (`src/decide_payment.py:343-350`). Duplicates and bank details are still checked first.
- **Correct later:** make a match one required check, then update the README.

### 2. Rule count: confirmed

- **Documents say:** seven rules (`README.md:31, 1244, 1369`), five in the README’s own table (602-608), ten in `SPEC.md:331`.
- **Code does:** five rule IDs plus a fail-safe. The handbook also has five, but a different five: it has `PAY-001` and lacks `PAY-006`. So the assistant cannot explain a bank mismatch.
- **Correct later:** agree one list, and use it in code, handbook, README and deck.

### 3. Tolerance: confirmed, and there are three

- **1% or Rs 50, whichever is greater:** `src/decide_payment.py:30-32`. Also `README.md:133, 360`, `SPEC.md:175`, handbook line 40, `data/shop.csv` and the deck. This one decides payment.
- **5% or Rs 100, either one:** `src/payment_processor.py:43, 81`. Also `README.md:616, 1049, 1207`, `HOW_MATCHING_WORKS.md:36` and defaults in `app.py:194, 238, 330`. This one picks the order.
- **5% score:** `src/order_matcher.py:31`. This one picks the order shown in the chat reply.
- **Correct later:** read the two values from the `shop` table, once, in one function.

### 4. Owner name: confirmed

- **Meera Gupta:** `data/shop.csv`, `data/users.csv`, `kit/`, `tests/test_scope.py`. This is what runs.
- **Ramesh Gupta:** `README.md:1046, 1204`, and fallback values at `app.py:191, 238, 330`. `README.md:241` also claims a second login for Ramesh that does not exist.
- **Also found:** sample invoices are billed to “MunimAI Restaurant” in Mumbai, not Gupta General Stores.
- **Correct later:** use Meera Gupta everywhere.

### 5. Bank-detail masking: partly fixed, still leaking

- **Documents say:** `README.md:887` shows a full number in `GET /api/suppliers`. `SECURITY_IMPROVEMENTS.md:374` says everything is masked.
- **Code does:** `GET /api/suppliers` is now masked. Full numbers still leave through the upload reply (`app.py:1499, 1513`), mismatch reasons (`src/bank_validator.py:125-150`), the invoice page (`templates/invoice_detail.html:102`), exports and logs.
- **Correct later:** mask in one shared function, and never build a message from the raw number.

### 6. Unmeasured claims: confirmed, no evidence for any

| Claim | Where | Finding |
| --- | --- | --- |
| 85%+ coverage | `README.md:1365` | Never measured. The coverage tool is not installed. |
| 100% duplicate detection | `README.md:1371` | False. Four ways past it were shown. |
| 3 to 5 seconds per invoice | `README.md:1370` | No timing recorded. Each upload makes two Gemini calls. |
| 100+ tests | `README.md:1253` | 157 exist, but `pytest` runs none of them as documented |
| 90%+ reading accuracy, 85% time saved, 99.9% uptime | `PPT_SUMMARY.md` | No measurement in the repository |

**Correct later:** remove these, or replace them with numbers from the 24-invoice demo week.

### 7. Problem-statement features: confirmed, with one surprise

- **Exportable payment log:** works as CSV, Excel and PDF. The deck wrongly lists it as a next step.
- **Voice input:** planned only. No code.
- **Cash-flow reminder:** planned only. No code.

### 8. Payment processor: confirmed placeholder

- **Code does:** `execute_payment` has a `TODO` and would invent a transaction ID (`src/payment_processor.py:361-364`). Nothing calls it.
- **Correct later:** add the mock gateway `SPEC.md` describes, or state plainly that Autopaid is a simulated decision.

### 9. Gemini model name: confirmed

- **Documents say:** Gemini 1.5 Flash (`README.md:175`, `SPEC.md:388`), and Gemini 3.5 Flash (deck).
- **Code does:** calls `gemini-3.5-flash-lite` for both reading and chat (`src/gemini_client.py:83, 253`), and `gemini-embedding-2` for search (`src/rag.py:87`).
- **Also check:** Google’s [model page](https://ai.google.dev/gemini-api/docs/models/gemini-3.5-flash-lite) lists this name. Its [migration guide](https://ai.google.dev/gemini-api/docs/generate-content/latest-model) says these models need the `temperature` setting removed, and the code still sends it. Confirm with one live call.
- **Correct later:** put the name in one setting and quote it exactly.

## Other discrepancies found

| Topic | Documents | Code |
| --- | --- | --- |
| Password hashing | bcrypt | Werkzeug scrypt |
| Styling | Tailwind CSS | Hand-written CSS |
| Atomic payment | “Single transaction” (`README.md:693`) | Several separate commits |
| Foreign keys | “Enforced” (`README.md:699`) | Not switched on |
| Budget | Counts paid and pending (handbook line 52) | Counts paid only |
| Discard | `POST` (`README.md:842`) | `DELETE` |
| Seed data | 2 users, 6 payments | 1 user, 0 payments |
| Setup steps | Lists 5 packages, without Pillow or the file-type library | Without Pillow, the code turns off all Gemini reading and chat (src/gemini\_client.py:10-18) |
| Linux setup | “uv recommended” | `uv sync` fails on Linux: `python-magic-bin` has no Linux build |
| Missing files named in documents | `check.py`, `src/links.py`, `gateway.py`, `evals/`, `data/payments.csv` | Not in the repository |
| Hostname rule | Use `127.0.0.1` only | `SECURITY_IMPROVEMENTS.md:232` and `tests/test_links.py:239` break it |

# Remaining work

Items are listed in the order they should be built. Nothing here has been started.

## Decide first

Three choices shape most of the work. They belong in the Requirements stage.

1. **Must every check pass before Autopay?** `SPEC.md`, the handbook and the deck say yes. The README and code say an order match is enough. Recommended: yes.
2. **What happens with no matching order?** The handbook says hold. The code lets it continue. Recommended: hold.
3. **What does Autopaid mean?** Recommended: a mock gateway records one simulated payment with an ID, clearly marked as test mode.

## P0: critical

| # | Component | Now, and what is missing | Files | Depends on | Tests needed | Done when |
| --- | --- | --- | --- | --- | --- | --- |
| 1 | Test baseline | `pytest` stops at load. Needs loadable files, current outcome words, a separate test database, and live tests that run only on request. | `tests/`, `pyproject.toml` | - | The suite itself | `pytest` finishes offline with no key and calls nothing outside |
| 2 | Decision engine | An order match pays at once. Every check must run, a missing or mismatched order must hold, and the handbook’s warning words must hold. | `src/decide_payment.py`, `src/payment_processor.py` | Choices 1 and 2, item 1 | One per rule, and one per pair of rules | Budget Rs 1 holds a matched invoice with `PAY-004` |
| 3 | Auto-pay inputs | Limit reads as 0. History and confidence never arrive. | `src/payment_processor.py`, `src/decide_payment.py`, `data/payments.csv` | Build with item 2, never before it | Limit at, above and below. New supplier. | A clean Rs 500 bill from a known supplier with an order is Autopaid by `AUTO-001` |
| 4 | Order matching | Two matchers, three tolerances, and orders never close. Needs one matcher, closest order first, tolerance from settings, and tracking of what is already billed. | `src/order_matcher.py`, `src/payment_processor.py`, `src/db.py` | Item 2 | Exact order beats a near one. Second bill on a full order holds. | Rs 12,000 links to PO-001, and a second bill is held |
| 5 | Auto-pay limit change | Approves invoices with no password, re-check or audit. Must only save the setting. Flagged invoices go back through the engine. | `app.py:208-347`, `templates/settings.html` | Items 2 and 9 | Wrong password. Mismatched invoice stays held. | Re-saving the limit approves nothing by itself |
| 6 | Duplicate protection | Exact text match in code only. Needs cleaned-up numbers, a unique database rule, and safety for simultaneous uploads. A next-day bill for the same amount must be held, not deleted. | `src/order_matcher.py`, `src/db.py`, `app.py:1343-1406` | Item 1 | Case, spaces and hyphens. Two threads. Dairy case. Unknown supplier. | Of two simultaneous uploads, exactly one is accepted |
| 7 | Reject instead of delete | Discard removes the row, even a paid one. Must mark it rejected and refuse paid invoices. | `app.py:1060-1151`, `src/invoices_list.py` | Item 6 | Reject paid. Re-upload after reject. | A rejected bill stays visible, and re-uploading it is caught |
| 8 | Script injection (XSS) | Invoice text is inserted as page code. Must be inserted as plain text. | `templates/chat.html`, `suppliers.html`, `orders.html`, `audit.html`, `invoice_result.html`, `invoice_detail.html:231` | - | Browser test with a script in each field | The script shows as text and the budget does not change |
| 9 | Audit trail | Records approve, discard and supplier edits only. Needs one table and one function for every event listed in the Feature matrix. | `src/db.py`, new `src/audit.py`, `app.py`, `templates/audit.html` | - | One per event. Rows cannot be edited or deleted. | An upload, its decision and a duplicate each show on the Audit page |
| 10 | Bank-detail leaks | Full numbers in replies, reasons, pages, export and logs. | `app.py`, `src/bank_validator.py`, `src/supplier_matcher.py`, `templates/invoice_detail.html` | - | Search every reply, page, export and log for a known number | The number appears only in the password-protected view |

## P1: core completion

| # | Component | Now, and what is missing | Files | Depends on | Tests needed | Done when |
| --- | --- | --- | --- | --- | --- | --- |
| 11 | Confirm-and-correct screen | Buttons lead to a 404, and code confirms for the owner. Unreadable bills are deleted. | New route and page, `app.py:1275-1530`, `src/invoice_reader.py` | P0 items 2, 6 and 9 | Correct a field, then decide. Missing amount reaches the owner. | No decision runs before the owner confirms |
| 12 | Extraction confidence | Never requested or stored. | `src/invoice_reader.py`, `src/db.py`, `src/payment_processor.py` | Item 11 | At, above and below 0.80 | A low-confidence bill is held with that reason |
| 13 | Mock payment record | Autopaid writes no payment, time or ID. Needs a fake gateway that refuses to pay twice, inside one transaction. | New `src/gateway.py`, `src/payment_processor.py`, `src/db.py` | Choice 3, item 6 | Pay twice. Fail halfway. | One Autopaid invoice gives one payment row, one ID and a time |
| 14 | Weekly budget | Counts paid only and mixes UTC with India time. | `src/dashboard.py`, `src/payment_processor.py` | Item 13 | Sunday 23:59, Monday 00:00 and 02:00 | A Monday 02:00 payment counts in the new week |
| 15 | Owner approval | Pays without re-checking. Blocked bills never appear. | `app.py:953-1057`, `templates/invoices.html`, `invoice_detail.html` | Items 2, 6 and 7 | Approve a bill that is now over budget | The owner sees each failed check before approving |
| 16 | Supplier forms | Add and Edit fail. Status is ignored. Blank values are accepted. | `templates/suppliers.html`, `app.py:429-516` | Item 9 | Add, edit, deactivate, blank, bad IFSC | Each action works in the browser and is logged |
| 17 | Order forms | No Add or Edit on the page. | `templates/orders.html`, `app.py:744-869` | Item 4 | Unknown supplier. Edit after payment. | An order made in the browser matches a bill |
| 18 | Assistant data | Answers from six invented invoices. Citations are not checked. Old “inbox links” wording. | `src/agent.py`, `src/invoices_store.py`, `src/rag.py`, `src/guard.py`, `handbook/` | Rules agreed | Real invoice in context. Unknown rule ID is not cited. “What do I need to pay this week?” is allowed. | Asking about a real invoice gives its real status |
| 19 | PDF reading | Uses names the pinned library probably lacks. | `src/gemini_client.py:274-290` | The one-line check | PDF through a stand-in, then one live run | One PDF bill is read correctly |
| 20 | Hindi and Marathi evidence | A prompt line, no samples. Digits are not converted in code. | `src/invoice_reader.py`, `receipts/`, `tests/fixtures/` | Item 12 | Devanagari digits in date, amount and number | Results recorded for sample bills in each language |
| 21 | Honest dashboard | Fixed 100%, +28.5%, wrong rupee value, empty panels. | `templates/dashboard.html`, `app.py:593-620` | Items 9 and 13 | Known data gives known numbers | Every number can be traced to a query, or is removed |
| 22 | Demo-week measurement | No accuracy, compliance or timing results. | New `evals/`, labelled sample bills | Items 2 to 20 | 24 labelled bills against a manual baseline | A report prints the measured numbers |
| 23 | Documents and deck | Claims disagree with the code. | `README.md`, `SPEC.md`, handbook, `HOW_MATCHING_WORKS.md`, `SECURITY_IMPROVEMENTS.md`, `PPT_SUMMARY.md` | Everything above | Reviewer checks each claim | Every claim names a file, a test or a measurement |

## P2: quality and reliability

| # | Component | Now, and what is missing | Files | Depends on | Tests needed | Done when |
| --- | --- | --- | --- | --- | --- | --- |
| 24 | Safe server mode | `debug=True`, and an open `/test-api` page. | `app.py:651, 2097` | - | Start with default settings | Debug is off unless asked for |
| 25 | Login hardening | No attempt limit. Cookie lacks `SameSite` and `Secure`. | `app.py:106-138`, `src/auth.py` | Item 9 | Repeated wrong passwords. Cookie flags. | Attempts slow down and are logged |
| 26 | Upload limits | 60 MB accepted. Files are kept forever. | `app.py` | - | Oversize, empty and wrong-content files | A large file is refused with a clear message |
| 27 | Input checks | Text budget gives HTTP 500. `NaN` breaks the dashboard. Negative and future-dated bills pass. | `app.py:208-347`, `src/invoice_reader.py` | - | Each bad value | Every bad value gives HTTP 400 |
| 28 | Database rules | Foreign keys off, no indexes, many small commits. | `src/db.py`, `src/payment_processor.py` | Items 6 and 13 | Unknown supplier on an order. Crash halfway. | A failed step leaves no partial record |
| 29 | Route and browser tests | None exist. | `tests/` | Item 1 | Upload to decision, approve, reject, settings | Coverage is measured and the real number is quoted |
| 30 | Export safety | Ignores the chosen week. `=` in a name can run as a spreadsheet formula. `<` in a name breaks the PDF. | `app.py:1674-2093` | - | Both characters. A past week. | The export matches the week asked for |
| 31 | Setup on any computer | `uv sync` fails on Linux. README steps miss packages. | `pyproject.toml`, `uv.lock`, `README.md` | Your approval to change the lockfile | Fresh install on Windows and Linux | A new user can start from the README alone |
| 32 | Clean-up | Unused modules, templates, tables and packages. A second Gemini call whose answer is never shown. | See Code map | Items 11, 13 and 18 | Suite still passes | Each part is used or removed |
| 33 | Matched-order panel | “Failed to load order details”. Status badges never show. | `templates/invoice_detail.html` | - | Browser | The order details appear |

## P3: optional, not needed for this prototype

- Voice input and voice replies
- Cash-flow reminder
- Real UPI or Razorpay payments
- Email and WhatsApp alerts
- Signed approval links
- Several shops, roles, GST and Tally
