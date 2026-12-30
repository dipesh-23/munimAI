# Module 2 test report: reading and matching

Run on 2026-12-31 (India time) with Python 3.12.16 and pytest 8.3.4. All output below is copied from the terminal.

## Before and after

| | Before the code | After |
|---|---|---|
| `tests/test_module2.py`, as first approved | 131 failed, 29 passed | All pass |
| The nine tests for the later additions | `9 failed, 157 deselected in 17.08s` | `9 passed, 157 deselected in 22.33s` |
| All 24 sample bills | 21 found their own order | 24 find their own order |

## The offline checks

They ran with the real key present in `.env`. The tests set an empty key first, so they cannot use it.

```text
$ uv run check.py
PASS  all Python files compile: 41 files
PASS  offline tests pass: 454 passed, 12 skipped, 700 warnings in 70.55s (0:01:10)
PASS  no key-like text in project files
PASS  no forbidden hostname in application code
exit 0
```

`check.py` runs all tests in one go. They also ran in two parts at the same time: `288 passed, 12 skipped in 32.31s` and `166 passed in 37.86s`. The 12 skipped tests are the live ones.

## The three live calls

One run, one try for each bill, three calls in total. Nothing was repeated. `temperature` was not sent.

```text
$ RUN_LIVE=1 PYTHONUTF8=1 uv run --frozen pytest tests/test_module2_live.py -v -s -x
collecting ... collected 3 items

tests/test_module2_live.py::test_the_english_pdf_is_read_correctly 
english_pdf.pdf: tokens 1170, problem: none
  supplier_name: Sharma Traders
  invoice_no: ST/2024/0106
  invoice_date: 2024-01-17
  amount: 5400.0
  language: english
  confidence: 1.0
  bank details match the supplier record: True
PASSED
tests/test_module2_live.py::test_the_hindi_bill_is_read 
hindi_typed.jpg: tokens 1721, problem: none
  supplier_name: Patil Dairy
  invoice_no: पीडी-104
  invoice_date: 2024-01-15
  amount: 2500.0
  language: hindi
  confidence: 0.95
  bank details match the supplier record: True
  supplier_name: same (the bill says Patil Dairy)
  invoice_no: same (the bill says पीडी-104)
  invoice_date: same (the bill says 2024-01-15)
  amount: same (the bill says 2500)
  language: same (the bill says hindi)
PASSED
tests/test_module2_live.py::test_the_marathi_bill_is_read 
marathi_simple.jpg: tokens 1812, problem: none
  supplier_name: Kumar Groceries
  invoice_no: केजी-217
  invoice_date: 2024-01-24
  amount: 1100.0
  language: marathi
  confidence: 0.95
  bank details match the supplier record: True
  supplier_name: same (the bill says Kumar Groceries)
  invoice_no: same (the bill says केजी-217)
  invoice_date: same (the bill says 2024-01-24)
  amount: same (the bill says 1100)
  language: same (the bill says marathi)
PASSED

============================= 3 passed in 11.03s ==============================
```

## Success criteria

| # | Criterion | Result | Output |
|---|---|---|---|
| 1 | A Rs 12,000 Sharma Traders bill links to `PO-001`, not `PO-021` | PASS | `test_the_three_wrong_matches_are_right_after_an_upload[PO-001] PASSED` |
| 2 | A clean bill from a supplier with history is Autopaid by `AUTO-001` | PASS | `test_a_clean_bill_from_a_supplier_with_history_is_autopaid PASSED` |
| 3 | Confidence 0.79 is held and 0.80 passes | PASS | `test_low_or_impossible_confidence_is_held[0.79-0.79] PASSED`, `test_confidence_at_the_threshold_passes PASSED` |
| 4 | `२०२४-०१-२०` and `१२०००` are read as 2024-01-20 and 12000 | PASS | `test_devanagari_digits_are_converted_by_code PASSED` |
| 5 | The first live call reads one PDF correctly | PASS | `test_the_english_pdf_is_read_correctly`, `PASSED` in the live output above |

## Your four points from the start of the module

| Point | Test | Result |
|---|---|---|
| 1. Pages and exports cope with no amount | `test_every_page_opens_with_unread_invoices` (13 pages and routes), `test_every_export_works_with_unread_invoices` (3) | Passed |
| 2. A suspended supplier is reported as suspended | `test_a_suspended_supplier_is_not_called_unknown` (2) | Passed |
| 3. The three wrong matches | `test_the_three_wrong_matches_are_right_after_an_upload` (`PO-001`, `PO-005`, `PO-014`) | Passed |
| 4. No live call without approval | Three calls approved, three made | Done |

## The key check

It now also finds keys that start with `AQ.`. Tested outside the project with invented keys:

```text
new pattern finds:
has_new_key.txt
has_old_key.txt
old pattern finds:
has_old_key.txt
```

## The browser rehearsal

I went through the browser check in Chrome, without a window, on a copy of the test database and with no Gemini key active. The last lines it printed:

```text
confirm #4: Error: This bill has no readable amount, so it cannot be approved. Reject it and upload a clearer copy.
confirm #3:  | message box: Invoice confirmed and moved to Done!
JavaScript errors: none
```

## Files changed

Outside `guide-docs/`, `git diff --stat` ends with `23 files changed, 553 insertions(+), 781 deletions(-)`. Of these files, 17 are in the approved plan. The other six hold the key pattern, which you asked me to change: `check.py`, `.kiro/steering/guide_workflow.md` and four files in `kit/`. `uv.lock`, `pyproject.toml` and `tests/test_module1.py` are the same as in commit `ad61dac`.

After the tests were approved, two lines changed in `tests/test_module2.py`: the helper that builds the text of a failure message. No check changed.

## At Finish

The user did the browser check by hand, and it behaved as described. The checks ran once more:

```text
$ uv run check.py
PASS  all Python files compile: 41 files
PASS  offline tests pass: 454 passed, 12 skipped, 700 warnings in 59.08s
PASS  no key-like text in project files
PASS  no forbidden hostname in application code
```

## What this does not prove

- **Other bills.** Three clean, typed, invented bills were read. No photo from a phone, no handwriting, no crumpled paper. Module 8 measures 24 bills.
- **Confidence.** Gemini gave 1.0, 0.95 and 0.95. These three bills do not show whether it gives a low value to a bill it reads wrongly.
- **Two requests at the same moment.** Two uploads or approvals can still bill one order twice. Module 3 closes this.
- **The right order for a wrong amount.** The bill is held against the closest open order, which can be another order of the same supplier. In Module 5 the owner can choose the order.
