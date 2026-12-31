# Module 3 test report: payment records

Run on 2026-12-31 (India time) with Python 3.12.16 and pytest 8.3.4. All output below is copied from the terminal. No Gemini call was made.

## Before and after

| | Before the code | After |
|---|---|---|
| `tests/test_module3.py`, 151 tests | 128 failed, 23 passed | 151 passed |
| The older tests | 5 failed (the approved changes), 449 passed, 12 skipped | 454 passed, 12 skipped |
| Three forced "same moment" cases, ten times each | 30 of 30 failed: `2 bills were accepted, not one` | 30 of 30 passed |

```text
$ uv run --frozen check.py
PASS  all Python files compile: 45 files
PASS  offline tests pass: 605 passed, 12 skipped, 2452 warnings in 383.24s (0:06:23)
PASS  no key-like text in project files
PASS  no forbidden hostname in application code
```

This run was slow because other test runs used the computer at the same time. The 12 skipped tests are the live ones.

The forced cases on the new code:

```text
the same bill uploaded twice    10 passed, 1500 deselected in 20.25s
two bills for one order         10 passed, 1500 deselected in 20.25s
two approvals for one order     10 passed, 1500 deselected in 50.33s
```

(The names on the left are mine. The rest is pytest's last line.)

## Success criteria

| # | Criterion | Result | Output |
|---|---|---|---|
| S1 | A number written in three ways is one bill | PASS | `test_a_number_written_differently_is_the_same_bill[KG-2024-0892] PASSED`, `[kg/2024/0892 ] PASSED`, `[KG 2024 0892] PASSED` |
| S2 | Two uploads at the same moment give one accepted bill | PASS | `test_the_same_bill_uploaded_twice_at_the_same_moment PASSED` |
| S3 | Two dairy bills on consecutive days are both kept | PASS | `test_two_dairy_bills_on_consecutive_days_are_both_paid PASSED` |
| S4 | One payment row, one `TEST-` ID, one entry; a failed gateway gives none | PASS | `test_an_autopaid_bill_makes_one_payment PASSED`, `test_a_failed_payment_during_an_upload_holds_the_bill PASSED` |
| S5 | An audit row cannot be updated or deleted | PASS | `test_an_audit_entry_cannot_be_changed_or_deleted[UPDATE] PASSED`, `[DELETE] PASSED`, `[INSERT OR REPLACE] PASSED` |
| S6 | Monday 02:00 in India counts in the new week | PASS | `test_the_week_starts_on_monday_in_india[Monday 02:00] PASSED`, `[Sunday 23:59] PASSED` |

After a failed payment there is no payment row, no ID and no entry that says "paid". There is one `payment_failed` entry, so that the failure itself is on record.

## Eight breaks on purpose

Each break was made in its own copy outside the project, without `.env`. All 151 Module 3 tests ran on each copy. A ninth copy without a break is the control: `0 failed, 151 passed of 151`.

| # | Break | Failed | One real message |
|---|---|---|---|
| 1 | No lock and no unique rules | 5 | `AssertionError: 2 bills were accepted, not one` |
| 2 | No unique rules | 3 | `Failed: DID NOT RAISE <class 'sqlite3.IntegrityError'>` |
| 3 | No third audit trigger | 1 | `Failed: DID NOT RAISE <class 'sqlite3.IntegrityError'>`, in the `INSERT OR REPLACE` case |
| 4 | No masking in `src/audit.py` | 4 | `'sharma@okbank' is contained here:` |
| 5 | Old business is not finished | 10 | `AssertionError: assert ('autopaid', 'AUTO-001', None) == ('waiting_for...ready_billed')` |
| 6 | The bill is saved without its audit entry | 9 | `AssertionError: assert 200 >= 500` |
| 7 | History is loaded only into an empty table | 1 | `AssertionError: assert 1 == (1 + 9)` |
| 8 | Every waiting bill counts towards the budget | 8 | `assert (0.0, 55000.0) == (0, 0)` |

**Every break is caught.** Two details:

- **Break 1.** "The same bill uploaded twice" still passed. The unique rule for payment keys stopped the second payment. With that rule removed too, the gateway refused the second payment (`KeyAlreadyUsed`), and the test failed because the copy was held instead of Blocked. The other two forced cases failed as they should.
- **The first control run showed 5 failures.** Those tests ask Git which files are ignored, and my copy was not a Git repository. I corrected the copy and repeated the control and breaks 1 to 3. The table shows the correct runs.

## Two mistakes that the tests did not catch

I found these in my own code while reading it again. Both are corrected.

1. **A bill lost its order when saving failed.** After an approval, the order stayed open, so a second bill for the same goods could be paid.
2. **After an older database was restored,** a payment was saved although its order was already billed. The plan says "Nothing".

Two scratch tests outside the project show it. Before the correction:

```text
AssertionError: a second bill for PO-006 was accepted
AssertionError: assert ('autopaid', ...overed', None) == ('waiting_for...ready_billed')
2 failed, 151 deselected in 7.71s
```

After it: `2 passed, 151 deselected in 10.09s`. The user approved them at Finish, and they are now in `tests/test_module3.py`. With them: `607 passed, 0 failed, 12 skipped`.

## The browser rehearsal

I went through the browser check in Chrome, without a window, with an empty key and a fixed reading in place of Gemini. Some of what it printed:

```text
first upload: AI Invoice approved and paid automatically! #3 AUTOPAID ...
same file again: AI This bill is a duplicate of invoice #3. It is saved as invoice #4 and Blocked. It will not be paid. ...
bill #3 shows a TEST- ID: true
JavaScript errors: none
```

## Files changed

`git diff --stat` ends with `22 files changed, 1759 insertions(+), 1553 deletions(-)`, taken before this report was written. The new files `src/audit.py`, `src/gateway.py`, `src/masking.py` and `tests/test_module3.py` are not in that count. All of them are in the approved plan. `uv.lock`, `pyproject.toml` and `tests/test_module1.py` are unchanged, and so are the approved tests.

## What this does not prove

- **A real payment company.** The gateway is a file on this computer. A real one can answer late or not at all.
- **An upgrade of a real shop.** The upgrade was tested on small invented databases.
- **Bank details outside the audit trail.** The page of a single bill still shows full bank details. Module 4 corrects that.
- **Time on every page.** The Audit page and the week's totals use India time. The page of a bill and "Recent Activity" still show UTC.
