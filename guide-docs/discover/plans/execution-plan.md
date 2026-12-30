# Module 1 execution plan: decision rules

Two units of work, in this order. Unit A comes first because Unit B's tests need a safe test database.

**One extra stop.** After Unit A, I write the Module 1 tests, run them, show you that they fail for the right reason, and wait. I write the engine only after you approve those tests.

## Your approval is needed to remove one file

**`tests/test_links.py`** has 19 tests for signed approval links. That feature was replaced by password re-entry, and `src/links.py` no longer exists, so the file cannot load and it stops the whole suite. Nothing else uses it. Git keeps the old copy.

## Unit A: a test suite that can be trusted

| Step | File | Change |
|---|---|---|
| 1 | `src/db.py` | `get_db_path()` reads the optional `MUNIMAI_DB_PATH`. Without it, the path stays `munimai.db`. |
| 2 | `tests/conftest.py` | Before the app is imported: empty the Gemini key and use a temporary, seeded database. Skip live tests unless `RUN_LIVE=1`; only then is the real key left alone. |
| 3 | `src/rag.py` | Only the stand-in branch of `embed_text()`, which only tests use. It is built on Python's `hash()`, which changes on every run. Replace it with a fixed count of the words in the text, so "budget" really does match the budget rule. |
| 4 | `tests/test_links.py` | Remove. |
| 5 | Seven other test files | Correct them, as listed below. |
| 6 | `check.py` (new) | Four PASS or FAIL lines, file names only. It ends with an error code if any line fails. |

| Test file | Correction, and why |
|---|---|
| `test_decide_payment.py` | Use the outcome words the app stores, the setting name `autopay_limit`, tolerance from the settings, and seven checks, not five. One test says `!= "block"`, which could never fail once the words change, so it becomes `!= "blocked"`. |
| `test_gemini.py` | Eight tests fail without a key before they reach the stand-in model. Give them an invented key. The "key is not logged" test then checks a real value. |
| `test_auth.py`, `test_suppliers.py` | Pass the password first, as `verify_password` expects. |
| `test_supplier_matcher.py` | Names must match exactly: "Sharma Traders" is found, "Sharma" is not. |
| `test_scope.py`, `test_agent.py` | Mark four and three tests as live. |

## Unit B: one decision engine

| Step | File | Change |
|---|---|---|
| 7 | `tests/test_module1.py` (new) | Write the tests below, run them, show the failures. **Stop for approval.** |
| 8 | `src/decide_payment.py` | Seven checks, always all run. One place returns `autopaid`. Exact money in paise. The handbook's three warning phrases replace the order-number patterns. Messages never contain text or bank numbers from the invoice. The old demo code at the bottom goes, because tests replace it. |
| 9 | `src/payment_processor.py` | Send unknown suppliers and bank mismatches to the engine. Pass the `shop` row as it is, with no invented budget. Save the checks as JSON (a standard text format), so pages can read them. |
| 10 | `src/bank_validator.py` | Remove `flag_invoice_mismatch()`. It is a second place that decides, and nothing will call it. |
| 11 | `app.py` | Remove the approval loop from `POST /api/settings/autopay`. Remove invented settings from the three settings routes and the two dashboard routes. |
| 12 | `templates/settings.html` | Remove the "moved to Done" message and the invented form values (10000 and 50000). |

## Tests in `tests/test_module1.py`

| Covers | Tests |
|---|---|
| A1 to A4 | The database is a temporary file. No key is set. The stand-in search gives known values. `check.py` finds a planted key and a planted hostname, and prints only file names. |
| B1 | One per rule. Six neighbouring pairs. The Rs 1 budget with a Rs 12,750 invoice. No order, with all else passing. |
| B2 | At the limit and one paisa over, for tolerance (1% and Rs 50), budget and auto-pay. Confidence 0.79 and 0.80. Today and tomorrow. Zero, negative and not-a-number amounts. |
| B3 | Changing each setting changes the decision. A missing row or value holds. |
| B4 | An unknown supplier and a bank mismatch, processed from a saved invoice through to the stored result. |
| B5 | Saving the limit through the real route leaves a held invoice's row identical. |
| Guardrails | No failed check ever gives Autopaid. An unknown supplier is held, not blocked. The engine imports no AI, database, file or clock. The saved row holds no full account number. An honest invoice that prints `PO-001` is not suspicious. |

## What I will not do

- Change `uv.lock`, `pyproject.toml`, the handbook or the README, or call Gemini.
- Choose a better order, or add confidence or payment history (Module 2). A wrong order still means a hold, never a payment.
- Touch how upload deletes duplicates (Module 3), full bank numbers elsewhere (Module 4), or the Approve button (Module 5).
- Remove the invented limits in the assistant's policy text in `src/rag.py` (Module 7).

## Risks

- **More invoices will be held.** Until Module 2, every one is. That is expected.
- **Held invoices show short codes** such as `unknown_supplier` where one page showed a sentence. Plain words come in Module 5.
