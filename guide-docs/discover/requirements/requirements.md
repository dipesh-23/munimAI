# Module 1 requirements: decision rules

**Goal:** one function, `decide_payment()`, decides every invoice by running every check, and a test suite you can trust proves it.

**Your answers:** 1A, 2A, 3A, 4A, 5A, 6A. They do not conflict. This module uses 1, 2 and 6. Answer 4 is built in Module 2, and answers 3 and 5 in Module 3.

## Unit A: a test suite that can be trusted

| # | Requirement | How it is tested |
|---|---|---|
| A1 | `uv run pytest` finishes with no API key and no network, and never touches `munimai.db`. | 0 failed, 0 errors. A test confirms that the database path is a temporary file. |
| A2 | Tests that call Gemini run only when `RUN_LIVE=1`. | All 9 show as skipped in a normal run. |
| A3 | Wrong tests are corrected, not weakened. Stand-in search data is the same on every run. | The execution plan names each changed test and why. `test_search_relevance` passes 10 runs in a row. |
| A4 | `uv run check.py` prints PASS or FAIL for four things: files compile, tests pass, no key-like text in tracked files, no forbidden hostname in application code. | Run it once clean, and once with a planted fault for each text search. |

## Unit B: one decision engine

Checks run in this order. All results are saved, and the first failure decides.

| Order | Rule | Fails when | Result |
|---|---|---|---|
| 1 | Fail-safe | Invoice number, date or amount is missing. The amount is zero, negative or not a number. The date is after today in India. A shop setting is missing or invalid. | Hold |
| 2 | `PAY-002` | An earlier payment to the same supplier has the same number, or the same amount and date. | Block |
| 3 | `PAY-001` | The supplier is unknown or suspended. | Hold |
| 4 | `PAY-006` | The account, IFSC or UPI ID differs, or is on file but not on the invoice. | Hold |
| 5 | `PAY-003` | There is no order, or the difference is more than 1% of the order or Rs 50, whichever is larger. | Hold |
| 6 | `PAY-004` | This week's total plus this invoice is over the weekly budget. | Hold |
| 7 | `AUTO-001` | The amount is over the auto-pay limit, the supplier was never paid, a warning word appears, or confidence is under 0.80. | Hold |

| # | Requirement | How it is tested |
|---|---|---|
| B1 | Each rule works alone and in the right order. | One test per rule, and one for each of the 6 neighbouring pairs. Two named cases: with the budget at Rs 1, a matched Rs 12,750 invoice is held by `PAY-004`; an invoice with no order is held by `PAY-003` when everything else passes. |
| B2 | Limits are exact. | Exactly at the limit passes, and one paisa over is held: tolerance, budget, auto-pay. Confidence 0.79 is held and 0.80 passes. Today passes, and tomorrow is held. |
| B3 | Limits come from the `shop` row. No code invents a value if the row is missing. | Change each value and see the decision change. Remove the row and see a hold. |
| B4 | Unknown suppliers and bank mismatches go through the engine. | Process one of each. They are held by `PAY-001` and `PAY-006`. |
| B5 | Saving the auto-pay limit changes no invoice. | Save it with a held invoice stored, and compare the row before and after. |

## Guardrails

| Must never happen | How code prevents it | Test |
|---|---|---|
| An invoice is Autopaid after a failed or skipped check | Autopaid is returned in one place, only when all seven results passed. A check that cannot run is saved as failed. | Fail each check in turn. None is Autopaid. |
| An honest bill is blocked without proof | `PAY-002` blocks only when it finds a duplicate. If it cannot compare, the invoice is held. | An unknown supplier is held, not blocked. |
| The AI decides | The engine uses no AI, database, file or clock. | A test reads its imports. |
| A full account number or UPI ID appears in a saved reason or check | The engine names the field that differs, never its value. | Search the saved row for the test account number. |

## Not in this module

- **Every invoice will be held** until Module 2 adds confidence and payment history. That is safe and expected.
- Choosing the closest order comes in Module 2, duplicate storage in Module 3, a password for limit changes in Module 4, and plain-word reasons for the owner in Module 5.

**Your browser check:** save the auto-pay limit while an invoice is held, and see that it stays held.
