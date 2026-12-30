# Module 1 test report: decision rules

Run on 2026-12-30 with Python 3.12.16 and pytest 8.3.4, with no API key. No call was made to Gemini. All output below is copied from the terminal.

## Before and after

| | Before Module 1 | After Module 1 |
|---|---|---|
| `pytest` | Stopped while loading: `1 error in 13.86s` | `288 passed, 9 skipped, 38 warnings in 49.77s` |
| All 24 sample orders billed once | 21 Autopaid (measured by the audit) | 0 Autopaid, 24 held |

## The documented commands

```text
$ uv run pytest
platform win32 -- Python 3.12.16, pytest-8.3.4, pluggy-1.7.0
collected 297 items
================ 288 passed, 9 skipped, 38 warnings in 49.77s =================

$ uv run check.py
PASS  all Python files compile: 39 files
PASS  offline tests pass: 288 passed, 9 skipped, 38 warnings in 42.73s
PASS  no key-like text in project files
PASS  no forbidden hostname in application code
exit code: 0
```

`test_search_relevance` used to pass about half the time. In ten separate runs it gave `1 passed` ten times.

## Success criteria

| # | Criterion | Result | Output |
|---|---|---|---|
| 1 | `uv run pytest` gives 0 failed and 0 errors, and live tests are skipped | PASS | `288 passed, 9 skipped` |
| 2 | Budget Rs 1: a matched Rs 12,750 invoice is held by `PAY-004` | PASS | `test_a_budget_of_one_rupee_holds_a_matched_invoice PASSED` |
| 3 | No order is held by `PAY-003`, even when all else passes | PASS | `test_no_order_is_held_when_everything_else_passes PASSED` |
| 4 | Saving the auto-pay limit changes no invoice | PASS | `test_saving_the_auto_pay_limit_changes_no_invoice PASSED` |
| 5 | One test per rule, one per boundary, one per neighbouring pair | PASS | 7 `test_each_rule_decides…`, 6 `test_the_earlier_of_two_neighbouring_rules…`, 16 `test_…_boundary` cases, plus 1 for rounding, all `PASSED` |

## Your four changes

| Change | Test | Result |
|---|---|---|
| 1. Unreadable amounts | `test_an_unreadable_amount_is_held_and_not_left_undecided` (3 cases), `test_the_reader_rejects_not_a_number_and_infinite_amounts` (5 cases) | Passed |
| 2. Empty and missing bank details | `test_sup008_has_no_upi_…` (3 cases) and 27 engine cases | Passed |
| 3. `bank_validator.py` | `test_the_functions_that_wrote_full_account_numbers_are_gone`, `test_the_engine_uses_no_ai_database_file_or_clock`, `test_no_full_bank_detail_is_saved_in_a_reason_or_written_to_the_log` | Passed |
| 4. Only `not_checked` failures | `test_only_not_checked_failures_are_held_by_the_fail_safe` | Passed |

The Module 1 test file did not change after it was approved: its fingerprint is `e2e6b558e143…` before the engine was written and after the last run.

## The real upload route, with invented readings

This ran in a separate database and folder. `400` means the upload was refused.

```text
200 KG-1         waiting_for_review PAY-004 over_budget
200 NT-1         waiting_for_review PAY-001 unknown_supplier
200 KG-2         waiting_for_review PAY-006 bank_changed
200 KG-3         waiting_for_review PAY-003 no_order
400 KG-4         None None None Invalid amount: nan
400 KG-1         None None None Duplicate invoice
```

The dashboard, Invoices, invoice detail, Settings and Audit pages and the CSV export all answered `200` afterwards.

## Files changed

`git diff --stat` ends with `17 files changed, 508 insertions(+), 1157 deletions(-)`. All 17 are named in the approved plan. New files: `check.py` and `tests/test_module1.py`. `uv.lock` and `pyproject.toml` are unchanged, and `munimai.db` was not created.

## At Finish

The user did the browser check by hand: Done (0) and Flagged (1), before and after saving the auto-pay limit.

One approved line changed in `.gitignore`: `build/` is now `/build/`, so Git no longer ignores this folder. `git check-ignore -v guide-docs/build/test-report.md` prints nothing. With `.gitignore` included, `git diff --stat` ended with `18 files changed, 509 insertions(+), 1158 deletions(-)`.

Both commands ran again after that change:

```text
$ uv run pytest
================ 288 passed, 9 skipped, 38 warnings in 24.26s =================

$ uv run check.py
PASS  all Python files compile: 39 files
PASS  offline tests pass: 288 passed, 9 skipped, 38 warnings in 38.57s
PASS  no key-like text in project files
PASS  no forbidden hostname in application code
exit code: 0
```

## What this does not prove

- **Real reading.** No test sent an invoice to Gemini.
- **The right order is chosen.** 3 of the 24 sample bills were held as `amount_mismatch`, because the old matcher picked another order. Module 2 fixes it.
- **Duplicates are kept.** Upload still refuses and deletes them until Module 3.
- **The warnings** are about `datetime.utcnow()`, an old way to read the clock that still works. Module 3 changes how times are stored.
