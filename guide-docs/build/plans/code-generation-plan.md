# Module 3 code generation plan: payment records

I tick each box in the same turn as I finish it. Step numbers match the execution plan.

**Changed by your approval message of 2026-12-31T10:13:29Z:** three changes, marked (change 1) to (change 3) below.

## Please read first: five things I found while writing this

**1. Two triggers are not enough to protect the audit trail.** A trigger is a rule inside the database. I planned one against changing a row and one against deleting it. SQLite has a third way in, `INSERT OR REPLACE`, which gets past both. I tried it on a throwaway database:

```text
INSERT OR REPLACE, two triggers: ACCEPTED; row 1 is now 'changed'
INSERT OR REPLACE, third trigger: refused: IntegrityError: no replace
```

So step 4 adds a third trigger, with its own test.

**2. One sentence in the execution plan is too strong.** Under Risks I wrote that after you restore an older database "it never pays twice". The gateway knows a bill only by its key, so that is true only if the key is the same. A bill without a number has another key than its numbered copy. With both current files in place, the database notices that copy. With an older `munimai.db` it cannot, and the copy could be paid again. **To be safe, always restore `munimai.db` and `munimai.gateway.db` together.**

**3. An upgrade could have hidden your payment history.** The app loads `data/payments.csv` only into an empty table. If the upgrade adds imported rows first, the table is no longer empty, and every supplier would look new. Step 4 looks only for `history` rows.

**4. One more old function goes.** `execute_payment()` in `src/payment_processor.py` marks a bill as paid without the gateway and invents a `TXN-` ID. Nothing calls it. Leaving it would leave a second way to pay.

**5. Reject gets a new address.** Today it is `DELETE /api/invoices/12/discard`. Because nothing is deleted any more, it becomes `POST /api/invoices/12/reject`. The old address goes. Only `templates/invoices.html` uses it.

## Before the tests

- [x] **0. `.gitignore`** (change 1): `*.db-journal`, `*.db-wal` and `*.db-shm`. These helper files of SQLite can hold old copies of rows, including full account numbers.

## Tests first, then stop

- [x] **1. `tests/test_module3.py`**: every test in the execution plan's table.
  - [x] Each test has its own database, gateway file and working folder. The stand-in for Gemini is the one from Module 2.
  - [x] New files such as `src/gateway.py` are imported inside the tests. So each test fails for its own reason, not all at once.
  - [x] "Paid, but not saved" is forced by a temporary database rule that refuses the audit entry with the `TEST-` ID. This works however the code is written.
  - [x] In the forced "same moment" cases, the test also checks that a request really stopped at the meeting point. Otherwise it could pass without testing anything.
  - [x] (change 2) The actor's e-mail, the record and order numbers and the `TEST-` ID can be read in full on the Audit page, even if they contain many digits. A real UPI ID in an invoice number is masked.
  - [x] (change 1) `git check-ignore` for the gateway's file and the helper files.
  - [x] One test for `INSERT OR REPLACE` (finding 1), and one for the history after an upgrade (finding 3).
- [x] **2. The three approved changes** in `tests/test_module2.py` and `tests/test_suppliers.py`, exactly as shown in the execution plan.
  - [x] Run everything. **Stop. Show the failures and wait for approval.** If a test already passes, I name it and say what it protects.

## Unit A: duplicates and the audit trail

- [x] **3. `src/masking.py`** (new): `mask_account()`, `mask_ifsc()`, `mask_upi()`, and `mask_text()` for anything in a text that looks like one of them. `app.py` imports them, so `from app import mask_account` still works.
- [x] **4. `src/db.py`**:
  - [x] `get_connection()` switches foreign keys on and waits up to 15 seconds for the lock. `locked()` is the one-at-a-time step: lock, do the work, save. On an error it undoes everything.
  - [x] The `audit_log` table with three triggers. The columns are in the first table below.
  - [x] Three unique rules on `invoices`: supplier and cleaned number; supplier, date and amount in paise; and order. The first two cover accepted bills and complete waiting bills. The third covers accepted bills only.
  - [x] `payments` gets `invoice_id`, `payment_key` (unique), `transaction_id` and `source`. A missing number or date is saved as empty text, so this table does not have to be rebuilt. `duplicate_detections` is rebuilt, because it does not allow an unknown supplier.
  - [x] The upgrade, in one locked step and in this order: look for accepted bills that break a rule, and if there are any, stop, name them and change nothing. Then copy the file, change the tables, add the `imported` rows and the `import_skipped` entries, mark older waiting copies as Blocked, copy the old audit entries masked, and add the unique rules. A version number in the file makes sure that this runs only once.
  - [x] `reset_db()` also removes the gateway's file.
- [x] **5. `src/audit.py`** (new): `record(conn, event, ...)`, with one named input for each allowed column. Python itself refuses any other name. It also refuses an event that is not in the list, a reason that is not one short code word, and an ID that does not start with `TEST-`. (change 2) It masks only `invoice_no`, `old_value` and `new_value`. The actor's e-mail, our own record and order numbers and the `TEST-` ID are saved exactly as they are. It never saves by itself: the caller does, together with the change. `entries()` reads them, newest first, in India time.
- [x] **6. `src/decide_payment.py`**: only `check_duplicate()`, `normalize_string()` and the line that chooses Blocked.
  - [x] `decide_payment()` gets an optional input, `earlier_bills`. The seven inputs that `tests/test_module1.py` uses stay as they are.
  - [x] A match with an accepted or waiting bill is `duplicate`: Blocked. A match with a rejected bill only is `rejected_before`: held.
  - [x] Two bills belong to the same supplier if their supplier numbers are equal. If one has no supplier number, their cleaned names must be equal.
- [x] **7. `src/order_matcher.py`**: `earlier_bills()` collects accepted, complete waiting and rejected bills. `choose_order()` can use the caller's connection. `check_duplicate_invoice()` goes.
- [x] **8. `src/duplicate_tracker.py`**: the log is written through the caller's connection. The supplier and the earlier bill's number may be missing.
- [x] **9. `src/auth.py`, `src/invoice_reader.py`, `app.py`**: write the entries of the second table below, each in the same transaction as its change. An order for an unknown supplier gets HTTP 400. `app.py` shows a plain sentence in place of `payment_mismatch`, `payment_failed` and `rejected_before`, so `invoice_detail.html` and `chat.html` need no change.
- [x] **10. `templates/audit.html`, `templates/invoices.html`**: the Audit page writes every value as text, never as HTML, and can filter by event. "Reject", "BLOCKED" and "REJECTED" labels. No layout changes.

| `audit_log` columns | What they hold |
|---|---|
| `at`, `event`, `actor` | Time in UTC, a word from the list, and the user's e-mail, `MunimAI`, or empty |
| `invoice_id`, `earlier_invoice_id`, `supplier_id`, `order_id` | Our own record numbers |
| `invoice_no` | Masked if it looks like bank details |
| `amount`, `earlier_amount` | The amount, and the old limit, the order's old total, or the gateway's amount |
| `decision`, `rule`, `reason` | Fixed words, such as `waiting_for_review`, `PAY-003`, `no_order` |
| `field`, `old_value`, `new_value` | Which detail of a supplier or order changed, masked |
| `transaction_id` | Only an ID that starts with `TEST-` |

| Where | Events |
|---|---|
| Login | `login`, `login_failed`, `logout`, `password_refused` |
| Upload | `upload`, `extraction`, then one of `decision`, `duplicate`, `payment_failed` or `payment_mismatch` |
| Owner | `approval`, `rejection`, `supplier_change`, `bank_details_viewed`, `order_change`, `settings_change` |
| Finishing and upgrading | `payment_recovered`, `payment_imported`, `import_skipped` |

## Unit B: the simulated payment

- [x] **11. `src/gateway.py`** (new): `pay(payee, amount, key)` saves the payment in its own file and returns the `TEST-` ID. A used key raises `KeyAlreadyUsed`. `find(key)` returns the earlier payment or nothing. `fail_payments = True` makes `pay()` fail before it saves anything. The file is created by the first payment, not by looking at a page.
- [x] **12. `src/payment_processor.py`**:
  - [x] `payment_key()`: supplier and cleaned number. Without a number: supplier, date and amount.
  - [x] `finish_old_business()` follows the third table below. It looks before it writes, so it never hides a database error.
  - [x] `process_confirmed_invoice()`, `approve_invoice()` and `reject_invoice()` each run in one locked step: finish old business, check, write the rows, pay, add the ID and the audit entry, save.
  - [x] If the step fails, everything in the database is undone. A new bill is then saved as waiting, with today's reason `not_checked`, so that it is never left without a decision. The owner sees a fixed sentence, not the error text.
  - [x] `reason_not_to_approve()` checks in this order: no usable amount, supplier not on file, neither number nor date, `payment_mismatch`, order already billed, same bill on file. The last one uses the engine's own `check_duplicate()`.
  - [x] `week_total()`: this week's payment rows, plus each waiting bill for which `reason_not_to_approve()` finds nothing.
  - [x] `execute_payment()` goes.
- [x] **13. `src/dashboard.py`**: `india_time()` is the only place that changes UTC to India time. `get_this_week_payments()` reads payment rows, and `weekly_summary()` uses `india_time()`.
- [x] **14. `app.py`**: the four routes call step 12. The upload no longer deletes a duplicate; it answers HTTP 200 with `is_duplicate`. The Dashboard and the three exports use `week_total()`. At start, the app finishes old business and holds bills that have no decision.
- [x] **15. `templates/dashboard.html`**: count and add up Blocked bills only.

| The gateway says about a key without a payment row | What the app does |
|---|---|
| Paid, same amount | Saves the row with the original ID and time. The bill is paid. Entry: `payment_recovered`. |
| Paid, other amount | Holds the bill as `payment_mismatch`. |
| Paid, but the same bill or order is already accepted here (only after restoring an older database) | Nothing. The normal checks then block it or refuse approval. |
| Not paid | Nothing. The bill keeps waiting. |

| If this goes wrong | The bill | The gateway | HTTP answer |
|---|---|---|---|
| The gateway fails during an upload | Held, `payment_failed` | No payment | 200, with a sentence |
| The gateway fails during an approval | Still held, `payment_failed` | No payment | 502 |
| Paid, but saving fails | Still held; the next step finishes it | One payment | Upload 200, approval 500, each with a sentence |
| A database rule refuses the bill | Held | No payment, because the rows are written first | The same |

## Prove it

- [x] **16a.** Run all tests, in parts at the same time, then `uv run check.py`. Confirm that `tests/test_module1.py`, `uv.lock` and `pyproject.toml` are unchanged, and that no `munimai.db`, `munimai.gateway.db` or `uploads/` appeared in the project.
- [x] **16b.** Run the three forced cases ten times each on the new code, next to the same ten tries on the old code.
- [x] **16c.** Write `guide-docs/build/test-report.md` with the real output, one line per success criterion, and `git diff --stat`.
- [x] **16d.** Prepare your browser check: a separate test database outside the project, and the exact command to start the app without a key. Then stop.

- [x] **16e.** (added by your message of 2026-12-31T10:40:06Z) On a copy outside the project, break the code in eight ways, one at a time, and show which tests notice. The results go into the test report.

## Already tried on a copy outside the project

- Today's code accepted two bills for one order in 10 of 10 tries, in all three forced cases.
- With the three unique rules and foreign keys on: `288 passed` and `166 passed`. The same after counting held bills towards the budget.
- While one step holds the lock, a page can still read (0.002 seconds), and a second writer waits and then goes on.

## Known limits

- (change 3) **Different numbers can look the same.** Without slashes, `1/12` and `11/2` both become `112`. If one supplier uses both, the second real bill is Blocked and can never be approved. Module 5 must give the owner a way out.
- **Someone who can open the database file** with another program can remove the triggers. They stop the app, and mistakes, from changing history. They do not stop a person who has the file.
- **Imported bills that were skipped** are not in the week's total, because the total reads only payment rows. The `import_skipped` entry names them.
- **The invoice pages still show times in UTC**, so a payment at 02:00 on Monday shows Sunday's date there. The Audit page, the week's total and the list of payments in the exports use India time. Module 6 corrects the pages.

**If a step needs a file that is not named here, I stop and ask.**
