# Module 3 execution plan: payment records

**Changed by your message of 2026-12-31T10:13:29Z:** the helper files and `.gitignore` (steps and Risks). The four differences you approved with the code generation plan are written in here too: the third trigger, `execute_payment()`, the address for Reject, and restoring an older database.

Two units of work, in this order. Unit A (duplicates and the audit trail) comes first, because every payment in Unit B needs the database rules and an audit entry.

**One extra stop in the code stage:** after I write the tests and run them, so that you can check that they fail for the right reason.

I tried the three riskiest parts on a copy outside the project:

- **Two requests at the same moment.** Held after each check, today's code accepted two bills for one order in 10 of 10 tries, in all three cases.
- **The three database rules.** With them added, all 454 existing tests still pass.
- **A slow reading.** Another upload finished in 0.07 seconds while one was running. The database is already free at that time, and the test keeps it that way.

## Your approval is needed for these

### 1. Three existing tests get new expected results

**`tests/test_module2.py`, the two tests you named.** Both get the same ending, in one new helper:

```python
def assert_copy_is_blocked(reply, first, payments_before):
    """Module 3: the copy is never paid, and stays as a Blocked record with its file."""
    assert reply.status_code == 200, told(reply)
    assert reply.get_json()["decision"] == "blocked"
    assert reply.get_json()["is_duplicate"] is True
    rows = invoices()
    assert [row["invoice_id"] for row in rows] == [first, first + 1]
    assert decision_of(rows[1]) == ("blocked", "PAY-002", "duplicate")
    assert rows[1]["paid_at"] is None and rows[1]["transaction_id"] is None
    assert rows[1]["file_name"] in stored_files()
    assert run_sql("SELECT * FROM payments") == payments_before
```

| Test | Today | New |
|---|---|---|
| `test_a_copy_is_refused_if_the_incomplete_bill_was_accepted` (3 cases) | HTTP 400, `is_duplicate`, and one record in total | `first = save_record(decision="autopaid", **{field: None})`, note the payment rows, upload, then `assert_copy_is_blocked(reply, first, payments_before)` |
| `test_a_copy_of_a_complete_held_bill_is_still_refused` | HTTP 400 and `is_duplicate` | `first = save_record()`, then the same three steps |

They become stricter: today neither test looks at the payment rows or the file.

**`tests/test_suppliers.py`, one line that I found only now.** `test_supplier_masking` expects the fault that your point 1 forbids:

```python
assert mask_upi("noatsign") == "XX@noatsign"   # today: the whole ID is shown
assert mask_upi("noatsign") == "****"          # new
```

`tests/test_module1.py` does not change.

### 2. Old code that goes or moves

- `check_duplicate_invoice()` in `src/order_matcher.py` goes. The engine decides about duplicates instead.
- `reason_not_to_approve()` moves from `app.py` to `src/payment_processor.py`, so that the approval and the week's total share it. The mask functions move to `src/masking.py`.
- The code that deletes a duplicate or a rejected bill goes. Reject gets the address `POST /api/invoices/<number>/reject`, and the old `discard` address goes.
- `execute_payment()` in `src/payment_processor.py` goes. Nothing calls it, and it marks a bill as paid without the gateway.

### 3. Three side effects

- **`python src/db.py`** starts again with an empty shop, as today. It will also remove the gateway's file. Otherwise the gateway would remember payments that the new database does not have. Only you can start it; the app never does.
- **The Dashboard** adds Blocked bills and the duplicate log together. Once both work, every duplicate would count twice, so it will count Blocked bills only.
- **An older database** can hold two *waiting* copies of one bill, which the new rule forbids. The engine's own duplicate check marks the later one as Blocked, with an audit entry. No payment is involved.

## Your four points

| Point | How it works | Test |
|---|---|---|
| 1. The lock is short | The order is: save the file, call Gemini, save the reading, **then** lock, check, pay, save, unlock. Checking the password also comes before the lock. | While one reading is held open, the test takes the database lock itself, and another upload and an approval finish. This passes today, and protects it. |
| 2. `payment_mismatch` | The bill is held. The owner reads: "The test gateway already paid Rs 5,400.00 for this invoice number, but this bill says Rs 5,000.00. It cannot be approved. If the amount was misread, reject this bill and upload a clearer copy. If the bill really is different, reject it and ask the supplier for a new invoice number." It does not count towards the budget. If the clearer copy shows the same amount as the gateway, the app records the earlier payment and pays nothing. | Both amounts are in the message. Approval gives HTTP 400, the week's total leaves it out, Reject works, and the clearer copy ends with the original ID and one payment. |
| 3. The upgrade | An accepted bill gets a payment row marked `imported`, with no `TEST-` ID. A bill with no supplier on file, no amount, or neither number nor date gets none: the bill is not changed, and the audit entry `import_skipped` names it and says what is missing. The app starts normally. | A Module 2 database with one good bill and one of each kind. A second start adds no row and no entry. |
| 4. The gateway's file | The name comes from the database: `munimai.db` gives `munimai.gateway.db`. | The test runs `git check-ignore` on that name. |

```text
$ git check-ignore -v munimai.gateway.db
.gitignore:19:*.db	munimai.gateway.db
```

## First: the tests

| Step | File | Change |
|---|---|---|
| 1 | `tests/test_module3.py` (new) | Write the tests below. |
| 2 | `tests/test_module2.py`, `tests/test_suppliers.py` | Only the changes shown above. Run everything and show the failures. **Stop for approval.** |

## Unit A: duplicates and the audit trail

| Step | File | Change |
|---|---|---|
| 2b | `.gitignore` | Three more lines: `*.db-journal`, `*.db-wal` and `*.db-shm`. Done with the plan changes, before the tests. |
| 3 | `src/masking.py` (new) | One place that masks an account number, an IFSC and a UPI ID, and anything in a text that looks like one. |
| 4 | `src/db.py` | The audit table, with one column for each allowed field and three triggers (rules inside the database) that refuse changes, deletions and `INSERT OR REPLACE`. The three unique rules. Foreign keys on. Payment rows get the bill, the key, the `TEST-` ID and a source: `history`, `gateway` or `imported`. The upgrade: copy the file, then do everything in one step or nothing. |
| 5 | `src/audit.py` (new) | `record()`, the only function that writes an entry. It uses the caller's transaction, so the change and its entry are saved together. |
| 6 | `src/decide_payment.py` | Only `PAY-002`: slashes are ignored in numbers, earlier bills are one more optional input, unknown suppliers are compared by name, and there is a new reason, `rejected_before`, which holds. |
| 7 | `src/order_matcher.py` | Find the earlier bills for the engine. `choose_order()` can work inside the caller's transaction. |
| 8 | `src/duplicate_tracker.py` | Write the log in the same transaction as the Blocked record, also for an unknown supplier (P5). |
| 9 | `src/auth.py`, `src/invoice_reader.py`, `app.py` | Audit entries for login, failed login, logout, upload, extraction, supplier changes, viewing bank details, order changes and settings changes. Reject marks a bill and never deletes it. An order for an unknown supplier gives HTTP 400. |
| 10 | `templates/audit.html`, `templates/invoices.html` | The Audit page shows every event in India time, as plain text. "Discard" becomes "Reject". Blocked and Rejected get their own labels. |

## Unit B: the simulated payment

| Step | File | Change |
|---|---|---|
| 11 | `src/gateway.py` (new) | `pay()`, and `find()` to ask about a key. Its own file. A switch that makes `pay()` fail, for tests. |
| 12 | `src/payment_processor.py` | The locked step: finish old business, check, decide, pay, save. Rows are written before the gateway is asked, so that a database rule can stop a bill before it is paid. Also `reason_not_to_approve()` and the week's total. |
| 13 | `src/dashboard.py` | Read this week's payments from payment rows. One function changes UTC to India time. |
| 14 | `app.py` | Upload, approve, reject, Dashboard and exports use step 12. At start, the app finishes old business. |
| 15 | `templates/dashboard.html` | Count a duplicate once. |
| 16 | - | Run all tests and `uv run check.py`. Write the test report. Prepare your browser check, without a key. **Stop.** |

## Tests in `tests/test_module3.py`

| Covers | Tests |
|---|---|
| A1, A2 | The three spellings. Dairy bills on two days. The same day with another number. An unknown supplier twice. The Blocked record, its file and one log row. A duplicate counts once on the Dashboard. |
| A3 | A bill with no number is approved, then its numbered copy is Blocked. A copy that has no number either is held as `missing_data` and cannot be approved. No number and no date: HTTP 400. |
| A4 | Reject keeps the row. Paid and Blocked bills cannot be rejected. `rejected_before` is held and can be approved. A rejected unreadable bill does not count. |
| A5 | The three forced cases, and three direct writes that the database refuses. Point 1. |
| A6, A8 | One test per event, all on the Audit page. `UPDATE` and `DELETE` fail. If the entry cannot be saved, the change is undone. |
| A7 | Every action once with marked values, then a search of every audit row. A password typed as the e-mail. An account number read as the invoice number. A field that is not allowed. |
| B1, B2 | The ID, the refused key, also after a restart. No network import. One row, one ID and one "paid" entry, for Autopaid and for approval. For each failed check: no payment. |
| B3, B4 | Gateway failure during upload and during approval, then a later success. Payment made but not saved, followed by each of the five next steps. A second failure stops new decisions. Point 2. |
| B5 | Every reason to refuse, checked in the approval route and in the total. A bill with no order. Rs 55,000 from an unknown supplier. A held bill before and after approval. The engine, Dashboard and exports agree. |
| B6, B7 | Sunday 23:59, Monday 00:00 and 02:00. The upgrade, twice. Two old accepted bills for one order: the app stops and nothing changes. Points 3 and 4. |

**How the forced cases work.** Both requests go through the function that looks up closed orders, and today also the one that looks for duplicates. The test stops each request right after these. It continues when both have arrived, or after one second, because in the new code the second request is still waiting for the lock.

## What I will not do

- Change `uv.lock`, `pyproject.toml`, `SPEC.md`, the handbook or the README.
- Mask account numbers on pages and in replies, or ask for a password when a limit changes (Module 4).
- Run all checks again at approval, or build tabs for Blocked and Rejected (Module 5).
- Make a live Gemini call.

## Risks

- **A copied or restored database.** If you put back an older `munimai.db` but keep the newer gateway file, the gateway knows payments that the database does not. The app then records them with their original ID, or shows `payment_mismatch`. The gateway knows a bill only by its key, so a bill without a number and its numbered copy could then both be paid. Always restore `munimai.db` and `munimai.gateway.db` together.
- **Helper files can hold secrets.** While it writes, SQLite makes a file such as `munimai.db-journal`. It holds old copies of rows, so that a half-finished change can be undone. Those rows can include **full account numbers**. The file normally goes away when the change is saved, but after a crash it can stay. In another mode SQLite uses `-wal` and `-shm` files instead. All three kinds are now in `.gitignore`, so that they are never committed by accident.
- **Waiting.** Requests that check and pay go one at a time. A request that waits longer than 15 seconds gets an error and changes nothing.
