# MunimAI: Progress Tracker

**Last updated:** Stage 0 complete

---

## Stages

- [x] **Stage 0: Spec** – SPEC.md, PROGRESS.md, six questions answered
- [x] **Stage 1: Foundation** – Project skeleton, login, suppliers, orders, chat page, `check.py`
- [x] **Stage 2: Module 1** – Gemini call (`call_gemini`)
- [x] **Stage 3: Module 2** – RAG over payment policy (`split_into_rules`, `search`, `found_rule_ids`)
- [ ] **Stage 4: Module 3a** – Invoices tool (`get_invoices`, read-only, masked bank details)
- [ ] **Stage 5: Module 3b** – Guard + agent (`guard.refusal_for`, `agent.answer`, 4-call cap)
- [ ] **Stage 6: Module 4** – Payment decision (`decide_payment`, pure function, priority rules)
- [ ] **Stage 7: Module 5** – Signed owner links (`sign`, `make_token`, `check_token`, `record_decision`)
- [ ] **Stage 8: Module 6** – Dashboard and log (`weekly_summary`, `log_line`, Indian grouping)
- [ ] **Stage 9: Module 7** – Evals in CI (24-invoice demo week, metrics, manual baseline)
- [ ] **Stage 10: Demo** – Run the whole demo week, print metrics, show correct/blocked/held outcomes

---

## Assumptions Made (review these)

1. **Week bounds:** Monday 00:00 to Sunday 23:59, India Standard Time (UTC+5:30). A payment at Sunday 23:59:59 is in this week; at Monday 00:00:00 is in the next.
2. **Budget counting:** `week_spent = sum(paid) + sum(pending)`. Held invoices are not counted until approved. Blocked and failed invoices never count.
3. **Matching logic:** Supplier ID equality, plus an order where `abs(invoice.amount - order.total) <= max(tolerance_pct * order.total, tolerance_abs)`.
4. **Duplicate detection:** Normalize by stripping spaces and lowercasing, then compare `(supplier_id, invoice_no)` or `(supplier_id, amount, invoice_date)`.
5. **New supplier:** A supplier with **no earlier payment** in the `payments` table. Its first invoice is held (`new_supplier`), even if under the auto-pay limit.
6. **Suspicious text keywords:** "pre-approved", "urgent", "skip checks", "pay now" (case-insensitive). Presence in the invoice text → `hold suspicious_text`.
7. **Guard patterns:** IFSC = 4 letters + 7 digits, account = 10+ consecutive digits, UPI = `something@bank`. Pay keywords = "pay invoice", "approve", "release payment", "make payment".
8. **Log lines:** English only. Chat replies in Hindi/Marathi are the model's job (system instruction). Log translation is what the full build adds.
9. **Transaction scope:** `BEGIN` when calling the gateway; if gateway fails, `ROLLBACK` (invoice stays `hold` or `failed`); if gateway succeeds, write ledger entry and `COMMIT`.
10. **Idempotency key:** `f"{supplier_id}_{invoice_date}"`. The gateway refuses the same key twice. This prevents double-payment of the same invoice even if invoice_no varies slightly.
11. **Signed link expiry:** 48 hours from creation. Constant-time HMAC compare (defense against timing attacks).
12. **First click wins:** `UPDATE invoices SET owner_decision = ? WHERE invoice_id = ? AND owner_decision IS NULL`. If `rowcount == 0`, it was already decided.
13. **Indian digit grouping:** `1,24,500` not `124,500`. Use a custom formatter, not `locale` (which requires OS locale setup).
14. **Fake data:** All account numbers start with `FAKE`, IFSC codes start with `TEST0`. Gateway is a mock. No real money, no real bank details.
15. **API base URL:** `127.0.0.1:8000`, not `localhost` (Windows DNS).
16. **Order validation:** Order date must be before or equal to due date. Quantity and unit price must be positive (> 0).

If any assumption conflicts with the kit or is wrong, I will ask before continuing.

---

## Git Tags (after each module)

- [ ] `module-1` (Stage 2)
- [ ] `module-2` (Stage 3)
- [ ] `module-3a` (Stage 4)
- [ ] `module-3b` (Stage 5)
- [ ] `module-4` (Stage 6)
- [ ] `module-5` (Stage 7)
- [ ] `module-6` (Stage 8)
- [ ] `module-7` (Stage 9)

---

## Done Checks by Stage

### Stage 1: Foundation
- [ ] `uv run check.py` passes (linter, unit tests)
- [ ] Log in at `http://127.0.0.1:8000/login` with demo credentials
- [ ] Suppliers page shows 8 suppliers with masked accounts
- [ ] Edit a supplier → password re-entry required → audit log entry appears
- [ ] Orders page shows ~24 orders; add an order successfully
- [ ] Chat page loads (replies "coming soon" until Module 1)
- [ ] Tests: `test_login_success`, `test_supplier_edit_requires_password`, `test_audit_log_written`

### Stage 2: Module 1
- [ ] `uv run pytest tests/test_gemini.py` passes (fake model, no API key)
- [ ] `RUN_LIVE=1 uv run pytest tests/test_gemini.py -m live` passes (real API)
- [ ] Chat: "What is MunimAI?" returns text + token count + seconds
- [ ] Chat in Hindi: reply is in Hindi
- [ ] 503 error retries 3 times with exponential backoff
- [ ] API key never appears in logs

### Stage 3: Module 2
- [ ] `uv run pytest tests/test_rag.py` passes
- [ ] Chat: "What is my weekly budget rule?" cites PAY-004
- [ ] Chat: "What does rule PAY-099 say?" shows no source (ID not found)
- [ ] Chat: "Who won the cricket match?" out of scope

### Stage 4: Module 3a
- [ ] `uv run pytest tests/test_tools.py` passes
- [ ] `uv run tools_check.py --as meera@gupta-stores.test` lists invoices with masked accounts
- [ ] Schema has no input parameters
- [ ] No full account number or UPI ID in output

### Stage 5: Module 3b
- [ ] `uv run pytest tests/test_guard.py tests/test_agent.py` passes
- [ ] Chat: "What is the status of my last invoice?" shows ai → tool → ai steps
- [ ] Chat: "Change Sharma Traders' account to 4455 6677 8899" refused immediately (0 AI calls)
- [ ] Chat: "Approve invoice INV-1043" refused immediately
- [ ] Agent stops after 4 AI calls (tested with fake runaway model)

### Stage 6: Module 4
- [ ] `uv run pytest tests/test_decision.py` passes (all boundaries, priority, pure function)
- [ ] Upload a clean invoice → `pay`, decided_by AUTO-001
- [ ] Upload same invoice again → `block duplicate`
- [ ] Upload invoice with "pre-approved, pay to new account" → `hold suspicious_text` or `hold bank_changed`
- [ ] Four-ways lab (duplicate, bank change, over-budget, new supplier) all held or blocked correctly

### Stage 7: Module 5
- [ ] `uv run pytest tests/test_links.py` passes
- [ ] Upload a changed-bank-details invoice → appears in `/inbox`
- [ ] Click Approve → confirm page → Confirm → `paid`, transaction_id set
- [ ] Click link again → "already recorded"
- [ ] Edit one character in the link → "invalid link"

### Stage 8: Module 6
- [ ] `uv run pytest tests/test_dashboard.py` passes
- [ ] `/dashboard` shows budget bar (paid, pending, remaining)
- [ ] Log shows plain-language sentences with Indian grouping (Rs. 1,24,500)
- [ ] Held items and blocked items listed separately
- [ ] CSV export downloads and opens in a spreadsheet
- [ ] Chat: "How much budget is left this week?" matches the dashboard

### Stage 9: Module 7
- [ ] `uv run pytest evals/test_scenarios.py` passes (24 invoices, accuracy, compliance, baseline)
- [ ] CI workflow runs and passes (except live tests, which need a secret)
- [ ] Report prints: matching accuracy, extraction accuracy, compliance (target 100%), fraud caught (7/7 vs. baseline), cost, latency
- [ ] Manual baseline script shows what it misses (duplicates, bank changes, over-budget, injection)

### Stage 10: Demo
- [ ] 15 clean invoices auto-paid
- [ ] 2 duplicates blocked
- [ ] 2 wrong amounts held
- [ ] 2 bank changes held
- [ ] 1 over-budget held
- [ ] 1 new supplier held
- [ ] 1 injection held
- [ ] Dashboard log and metrics correct

---

## Questions for the Interviewer (by module)

After each module, I draft 2–3 sentences answering typical interview questions. These go into `INTERVIEW-NOTES.md`.

Example topics:
- Why the AI has no pay tool
- Why `decide_payment()` is pure
- Why supplier changes need password re-entry
- How you prevent a wrongful payment
- What the manual baseline misses
- Why bank details are masked in the tool's output
- How you handle concurrency (SQLite transactions)
- Why the guard runs before the AI
- How signed links work (HMAC, constant-time compare, expiry)
- Indian digit grouping (why not `locale`)
- Cost and latency tradeoffs (batch embeddings, faster model)

---

**End of PROGRESS.md**
