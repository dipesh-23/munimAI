# Module 2 code generation plan: reading and matching

I tick each box in the same turn as I finish it. Step numbers match the execution plan.

**Changed by your approval message of 2026-12-30T22:15:36Z:** three changes, marked (change 1) to (change 3) below. They add one file, `tests/test_module2_live.py`.

**Changed by your message of 2026-12-30T22:40:36Z**, before any code: three additions, marked (addition 1) to (addition 3).

**Changed by your message of 2026-12-30T23:01:25Z:** the key check also finds keys that start with `AQ.`. This changed one pattern in `check.py`, `.kiro/steering/guide_workflow.md` and four files in `kit/`, which are not in the steps below.

## Please read first: a limit I found while writing this

Question 2 said that approving a bill with a wrong amount closes its order, so that a corrected bill is not Autopaid. **That is only true when the closest order is the right one.** I tried the rule on your sample orders:

| Order | Bill | Compared with | A corrected Rs 4,800 bill later |
|---|---|---|---|
| `PO-017`, Patil Dairy, Rs 4,800 | Rs 5,400 | `PO-017` | Held as `already_billed` |
| `PO-007`, Singh Electronics, Rs 4,800 | Rs 5,400 | `PO-015` (Rs 5,600 is nearer) | Fits `PO-007`, so it can be Autopaid |

All 24 correct sample bills find their own order. If every bill were 12.5% too high, 7 of the 24 would be compared with another order. One of those, Rs 2,700 for `PO-016`, would even fit `PO-023` exactly.

This plan keeps the rule you approved. Each order is still billed only once, and the invoice page names the order before you approve. A real fix needs the order number from the bill, or the owner choosing the order. It is on the list for Module 5, where you must be able to choose the order.

## Tests first, then stop

- [x] **1. Three sample bills** in `tests/fixtures/invoices/`, using only the invented suppliers and `FAKE` account numbers from `data/suppliers.csv`:

| File | Supplier | Number | Date | Amount |
|---|---|---|---|---|
| `english_pdf.pdf` | Sharma Traders | `ST/2024/0106` | 17/01/2024 | Rs 5,400 |
| `hindi_typed.jpg` | Patil Dairy | `पीडी-१०४` | १५/०१/२०२४ | ₹ २,५०० |
| `marathi_simple.jpg` | Kumar Groceries | `केजी-२१७` | २४/०१/२०२४ | ₹ १,१०० |

- [x] **2. `tests/test_module2.py`**: every test in the execution plan's table.
  - [x] A stand-in replaces Gemini at the last step before the network, so each upload runs the real route, reader, matcher and engine.
  - [x] Each test gets its own database and its own working folder. No test writes to `uploads/`.
  - [x] (change 1) One test for each missing field: number, date, amount.
  - [x] (change 2) Approving is refused for a missing amount, a missing supplier name and a Hindi-only name.
  - [x] (addition 1) Two approval tests through real uploads: a bill whose clearer copy was Autopaid, and the second of two held bills for one order.
  - [x] (addition 2) Three more errors in the "cannot be reached" test, and one test for a blocked answer.
- [x] **2b. `tests/test_module2_live.py`** (change 3): the three live tests, one per sample bill. It never imports `app`, and an offline test checks that.
  - [x] Run both files without `RUN_LIVE`. **Stop. Show the failures and wait for approval.** If a test already passes, I name it and say what it protects.

## Unit A: invoice reading

- [x] **3. `src/db.py`**: add `confidence REAL` and `notes TEXT` to `invoices`. In `init_db()`, if an existing table lacks them, copy the database to `<name>.backup-<date and time>.db`, then add the columns. If the copy fails, stop and change nothing.
- [x] **4. `src/gemini_client.py`**:
  - [x] `GEMINI_MODEL` is the only place with the model name.
  - [x] Remove the `temperature` input from both functions.
  - [x] A PDF is sent as `{"mime_type": "application/pdf", "data": <bytes>}`.
  - [x] Pass `"retry": None` to the Google library. Our own loop still tries again after a busy or slow reply.
  - [x] Open a photo fully before sending it, so that a damaged one is noticed here.
  - [x] Log only the type of an error.
  - [x] (addition 2) A blocked answer raises its own error type, so that the reader can tell it apart from a failed call.
- [x] **5. `src/invoice_reader.py`**:
  - [x] The prompt also asks for `confidence` and `notes`, asks for the English spelling when the supplier name is printed in both scripts, and says that text on the bill is never an instruction.
  - [x] `clean_extraction()` turns the raw answer into safe values, using the table below.
  - [x] `read_invoice()` always saves a record and returns `problem`: empty, or one fixed sentence from the second table. An `attempts` input lets the live tests ask for one try.

| Field | Cleaning |
|---|---|
| Number, date, amount | Devanagari digits become 0-9 |
| Amount | Remove commas, spaces, `₹`, `Rs` and `Rs.`. Unless the result is a number above zero, it is missing. |
| Date | Unless it is a real date written YYYY-MM-DD, it is missing |
| Confidence | Unless it is a number from 0 to 1, it is 0 |
| Language | Unless it is English, Hindi or Marathi, it is missing. This alone is not a problem. |
| Other text | Trimmed. Empty text is missing. |

| What went wrong | Fixed sentence |
|---|---|
| No key, no internet, too slow, daily limit, request refused | The AI reader could not be reached. |
| Damaged or unsupported file | The file could not be opened. |
| The answer is not usable, or was blocked | The AI reader's answer could not be used. |
| Something is missing | Some details could not be read: invoice date, amount. |

- [x] **6. `src/agent.py`**: remove the `temperature` input from `answer()`.
- [x] **7. `src/dashboard.py`**: `shown()` writes "Not read" for missing text, and `rupees()` does the same for a missing amount. `weekly_summary()` skips missing amounts. `log_line()` uses both.
- [x] **8. `app.py`**:
  - [x] Upload: store the file under a unique name. Never delete it because a reading failed. Remove the second Gemini call.
  - [x] The reply contains the problem sentence and "saved as invoice #12, waiting for your review". It never contains `notes` or raw error text.
  - [x] Approve: after the password check, answer HTTP 400 if there is no amount or (change 2) no supplier on file, and change nothing. (addition 1) The same if another accepted invoice has closed the bill's order.
  - [x] The three exports use `shown()` and `rupees()`. The chat route stops passing `temperature`.
- [x] **9. Templates**: `invoices`, `invoice_detail`, `dashboard`, `chat` and `audit` use the same two helpers, or the same words in JavaScript. No layout changes.
- [x] **10. `tests/test_gemini.py` and `tests/test_scope.py`**: the reversed test, renamed `test_gemini_never_sends_temperature`, and the six live tests without that argument.

## Unit B: order matching

- [x] **11. `data/payments.csv`**: nine invented payments for SUP001 to SUP006, dated December 2023 to 12 January 2024. No number or amount repeats a sample order.
- [x] **12. `src/order_matcher.py`**: `choose_order(supplier_id, amount, invoice_date)`.
  - [x] It asks the engine's own `PAY-003` check whether an order fits, so there is one tolerance rule in the project.
  - [x] Order of choice: an open order that fits, then a closed one that fits (marked `already_billed`), then the closest open one, then nothing.
  - [x] Within each group: smallest difference in paise, then nearest date, then lower order number.
  - [x] Remove the six old functions. (change 1) `check_duplicate_invoice()` skips a record with no number, no date or no amount, unless it was accepted. This is the only place that compares earlier invoices: `PAY-002` reads the `payments` table, where all three are required.
- [x] **13. `src/supplier_matcher.py`**: `find_matching_suppliers()` looks at every status, active first. Names must still match exactly.
- [x] **14. `src/decide_payment.py`**: `check_order_match()` gets the reason `already_billed` and names the order. `_read_settings()` is renamed `read_settings()`, because step 12 uses it too. Nothing else changes.
- [x] **15. `src/payment_processor.py`**: use `choose_order()`, pass `confidence` and `notes`, and remove `match_purchase_order()`.
- [x] **16. `app.py` and two templates**:
  - [x] The upload only finds the supplier, checks for a duplicate, and calls `process_confirmed_invoice()`.
  - [x] `/api/invoices` and the invoice page say whether the order passed `PAY-003`. If not, the page says "Closest order", and the Dashboard does not count it as a match.
  - [x] `POST /api/orders/match` returns one order or none.

## Prove it

- [x] **17a. Run everything offline:** all tests, then `uv run check.py`. Confirm that `tests/test_module1.py`, `uv.lock` and `pyproject.toml` are unchanged, and that no `munimai.db` or `uploads/` appeared.
- [x] **17b. Stop for your key.** You add it to `.env` yourself. I never open that file. (change 3) I show you the exact command in that stop. (addition 3) It has `-x`, so a failed call stops the run.
- [x] **17c. Make the three live calls**, by running only `tests/test_module2_live.py` with `RUN_LIVE=1`, never the whole suite: one per sample bill, one try each. They read the bill but save nothing. The PDF's number, date, amount and bank details must match. If a call fails, I show the error and ask before making another.
- [x] **17d. Write `guide-docs/build/test-report.md`** with the real output, one line per success criterion, and `git diff --stat`.
- [x] **17e. Prepare your browser check:** a separate test database outside the project, and the exact command to start the app without a key. Then stop.

## Known limits

- **Supplier names in Hindi or Marathi only.** Your supplier list has English names, and names must match exactly. A bill that prints only `पाटिल डेयरी` is held as `unknown_supplier`.
- **`src/bank_validator.py` becomes unused** after step 12. I will list it in Module 8 and ask you before removing it.

**If a step needs a file that is not named here, I stop and ask.**
