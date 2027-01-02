# Module 1 code generation plan: decision rules

I tick each box in the same turn as I finish it. Step numbers match the execution plan. Step 9b is new.

**Changed by your approval message of 2026-12-30T15:09:00Z:** four changes, marked (change 1) to (change 4) below. They add one file, `src/invoice_reader.py`.

## Unit A: a test suite that can be trusted

- [x] **1. `src/db.py`**: `get_db_path()` returns `MUNIMAI_DB_PATH` if it is set, otherwise `munimai.db`.
- [x] **2. `tests/conftest.py`**, at the very top, before any app import:
  - [x] Set `GEMINI_API_KEY` to an empty string, unless `RUN_LIVE=1`.
  - [x] Point `MUNIMAI_DB_PATH` at a new temporary folder, always, even in a live run. Create the tables, load the sample data, and delete the folder at the end.
  - [x] Skip every test marked `live` unless `RUN_LIVE=1`.
- [x] **3. `src/rag.py`**: the stand-in branch of `embed_text()` counts words into 768 fixed positions, chosen by SHA-256 (a fingerprint that is the same on every computer).
- [x] **4. `tests/test_links.py`**: remove.
- [x] **5. Correct seven test files:**
  - [x] `test_decide_payment.py`: words `autopaid`, `waiting_for_review`, `blocked`; setting `autopay_limit`; tolerance values in the settings; an `active` supplier status; seven checks.
  - [x] `test_gemini.py`: an invented key for the eight offline tests, removed after each test.
  - [x] `test_auth.py` and `test_suppliers.py`: password first.
  - [x] `test_supplier_matcher.py`: exact names.
  - [x] `test_scope.py` and `test_agent.py`: seven `live` marks.
- [x] **6. `check.py`**: four small functions, one per line it prints. It checks files without creating new ones, and exits with 1 if any line fails. Hostname search: `app.py`, `check.py`, `src/` and `templates/`.

## Tests first, then stop

- [x] **7. `tests/test_module1.py`**: write every test in the execution plan's table. Each test that needs a database gets its own temporary one.
  - [x] (change 1) Through `process_confirmed_invoice()`: a saved invoice with no amount, a not-a-number amount and an infinite amount are each held by `FAIL_SAFE`. `validate_extraction()` rejects the last two.
  - [x] (change 2) With `SUP008`, which has no UPI: no UPI printed passes `PAY-006`, and a new UPI printed is held.
  - [x] (change 3) The engine does not import `src/bank_validator.py`, and no message or log line from processing holds a full account number.
  - [x] (change 4) When the only failed check is `not_checked`, `FAIL_SAFE` holds the invoice.
  - [x] Run it. Unit A's tests should pass, because Unit A is done. Unit B's tests should fail. If a guardrail test already passes, I name it and say what it protects.
  - [x] **Stop. Show the failures and wait for approval.** After that, these tests are not weakened.

## Unit B: one decision engine

- [x] **8. `src/decide_payment.py`**: `decide_payment()` keeps its name and its seven inputs.
  - [x] Each check returns `rule`, `passed`, `reason` (a short code) and `detail` (a plain sentence).
  - [x] A check that cannot run returns `passed: False` with the reason `not_checked`.
  - [x] Autopaid needs all seven to pass. Otherwise the first failure in order decides, passing over `not_checked` ones. So `PAY-002` blocks only when it found a duplicate.
  - [x] (change 4) If the only failed checks are `not_checked`, `FAIL_SAFE` holds the invoice, with the reason `not_checked`.
  - [x] Money becomes whole paise before any comparison.
  - [x] Remove the order-number patterns and the demo code at the bottom.

| Rule | Reason codes | Details that matter |
|---|---|---|
| `FAIL_SAFE` | `missing_data`, `invalid_amount`, `invalid_date`, `future_date`, `invalid_setting` | A tolerance above 1 (100%) is invalid, so the old `5.0` can never be used. |
| `PAY-002` | `duplicate` | Ignores case, spaces and hyphens. Slashes come in Module 3. |
| `PAY-001` | `unknown_supplier`, `supplier_suspended` | Any status other than `active` is held. |
| `PAY-006` | `bank_changed` | Names every field that differs, never its value. (change 2) An empty value and a missing value are the same. A detail printed on the invoice but not on file is held. A supplier with no account number on file fails. |
| `PAY-003` | `no_order`, `amount_mismatch` | An order that belongs to another supplier counts as no order. An order with no readable total cannot be compared, so it is `not_checked`. |
| `PAY-004` | `over_budget` | Uses the weekly total it is given. |
| `AUTO-001` | `over_limit`, `new_supplier`, `suspicious_text`, `low_confidence` | The first is the reason, and `detail` lists all that apply. Missing confidence counts as 0. |

- [x] **9. `src/payment_processor.py`**:
  - [x] Remove the two early exits. An unknown supplier reaches the engine with no supplier and no order.
  - [x] Pass only `payments` rows marked `paid`, and the `shop` row as it is. If there is no row, pass nothing and let the fail-safe hold.
  - [x] (change 1) Skip order matching when the amount is missing. Today that step crashes, and the invoice is left with no decision.
  - [x] Save the checks with `json.dumps`.
- [x] **9b. `src/invoice_reader.py`** (change 1): `validate_extraction()` rejects not-a-number and infinite amounts.
- [x] **10. `src/bank_validator.py`**: remove `flag_invoice_mismatch()` and (change 3) `validate_bank_details()`, after a search shows that nothing calls them. The engine has its own comparison and never imports this file. The three clean-up helpers stay, because `src/order_matcher.py` still uses them. `get_supplier_bank_details()` is already unused, so I will list it in Module 8 and ask you.
- [x] **11. `app.py`**:
  - [x] `POST /api/settings/autopay` only saves the limit. Its reply no longer contains `invoices_moved`.
  - [x] If the `shop` row is missing, the three settings routes answer "Shop settings are missing", and the dashboard and export show a budget of 0.
- [x] **12. `templates/settings.html`**: show the saved values only. After saving the limit, say that held invoices stay held until you approve them.

## Prove it

- [x] **13. Run everything:** `uv run pytest`, then `test_search_relevance` ten times in separate runs, then `uv run check.py`. Confirm that `munimai.db` was not created and that `uv.lock` is unchanged.
- [x] **14. Write `guide-docs/build/test-report.md`** with the real output, one line per success criterion, and `git diff --stat`.
- [x] **15. Prepare your browser check:** a separate test database outside the project, holding one held invoice, and the exact command to start the app with it. Then stop.

**If a step needs a file that is not named here, I stop and ask.**
