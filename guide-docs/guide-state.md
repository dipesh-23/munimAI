# G.U.I.D.E. state

**Last updated:** 2026-12-31T12:48:13Z
**Active module:** Demo sprint. It replaces Modules 4 to 8 and has no stage stops, see the audit entry of 2026-12-31T11:20:03Z
**Active stage:** All parts of the demo sprint are done. The results are in the last entry of `guide-docs/audit.md`.
**Last completed stage:** Demo sprint, Parts 0 to 6 and the final check.
**Next step:** the user records the video with `DEMO.md`. After that, the "Later" list in `README.md`.

## Module 3 stage record

| # | Stage | Phase | Status | Evidence |
|---|---|---|---|---|
| 1 | Start | - | Done as part of Requirements, as the user asked | `guide-docs/audit.md`, entry 2026-12-30T23:52:30Z |
| 2 | Requirements | Discover | Approved | `guide-docs/discover/requirements/requirements.md` |
| 3 | User stories | Discover | Not needed. The prompt asks for them in Module 5 only | `guide-docs/completion-prompt.md` |
| 4 | Execution plan | Discover | Approved | `guide-docs/discover/plans/execution-plan.md` |
| 5 | Code generation plan | Build | Approved, with three changes | `guide-docs/build/plans/code-generation-plan.md` |
| 6 | Code and test run | Build | Approved | `guide-docs/build/test-report.md` |
| 7 | Finish | Deploy | Done | commit `2de9739` |

## Modules

| Module | Status |
|---|---|
| 1. Decision rules | Finished, commit `ad61dac`. Documents in `guide-history/module-1/` |
| 2. Reading and matching | Finished, commit `a9dcb46`. Documents in `guide-history/module-2/` |
| 3. Payment records | Finished, commit `2de9739` |
| 4. Security | Done for the demo in the demo sprint. What is missing is in the "Later" list of `README.md` |
| 5. Owner review | Done for the demo in the demo sprint. What is missing is in the "Later" list of `README.md` |
| 6. Pages and dashboard | Done for the demo in the demo sprint. What is missing is in the "Later" list of `README.md` |
| 7. Assistant and policy search | Done for the demo in the demo sprint. What is missing is in the "Later" list of `README.md` |
| 8. Evidence and documents | Done for the demo in the demo sprint. What is missing is in the "Later" list of `README.md` |

## Files checked on this date

- Absent: `munimai.db`, `uploads/`, and the two presentation files (PPT content summary and Incursion 2027 deck). `.env` exists and is never opened. Module 8 needs the deck for `guide-docs/deck-corrections.md`.
- Not tracked by Git, as the user decided: `.kiro/steering/GUIDE Workflow.docx`.
- Not committed yet: the copy of the Module 2 documents in `guide-history/module-2/`, and the Module 3 documents.

## Points for Module 3, from the user

1. Audit rows can never be changed, so they must never contain full bank details, passwords or the bill's free text. Mask them now, with a test. Do not wait for Module 4.
2. The weekly total reads invoices today. Once payment rows exist, each payment must still count only once.
3. A bill with no invoice number can still be approved. Decide how its payment key and the duplicate rule work.
4. Two uploads or two approvals at the same moment must never bill one order twice. Enforce this in the database.
5. Fix the duplicate log that fails because of the wrong variable name.

Module 3 needs no live Gemini call.

## Starting point for Module 3, measured before any code change

Run in throwaway databases with invented readings, and with no Gemini call.

- One Autopaid bill adds 0 payment rows and 0 audit rows, and has no payment time or ID.
- A Rs 2,500 dairy bill for the next day is refused and deleted. The duplicate log stays empty, because writing it fails.
- The same bill from an unknown supplier, uploaded twice, is held twice and not noticed.
- Two uploads at the same moment: the same bill was Autopaid twice in 1 of 5 tries. Two different bills for one order were both Autopaid in 3 of 5 tries.
- Rejecting a paid bill answers HTTP 200 and deletes it. Its copy is then Autopaid again.
- A bill with no number and no date can be approved (HTTP 200).
- A payment at 02:00 on Monday 2026-01-05, India time, counts in the week before.
- A held bill of Rs 12,750 counts on the Dashboard, but the engine counts 0.
- The UPI mask shows an ID without `@` in full.
- An order for an unknown supplier is accepted (HTTP 200), because foreign keys are off. With them on, all 454 offline tests still pass.

## Conflicts between documents, for the user to settle

1. **Lookalike supplier.** `kit/02-SYNTHETIC-DATA-SPEC.md` expects a lookalike name with a new account to be held as `bank_changed` (`PAY-006`). The prompt checks the supplier first, and names must match exactly, so it will be held by `PAY-001`.
2. **Rule order.** The prompt includes both `PAY-001` and `PAY-006`. `SPEC.md` leaves out `PAY-001`, and the handbook leaves out `PAY-006`. The prompt ranks higher.
3. **Outcome words.** `SPEC.md` and the kit say pay, hold and block. The prompt says `autopaid`, `waiting_for_review` and `blocked`. The prompt ranks higher.

## Starting the app now that a key exists

Starting `app.py` in the normal way reads the key from `.env` and makes Gemini calls for the policy search. For a check without calls, the key must be emptied inside the program, before `app` is imported. In PowerShell, `$env:GEMINI_API_KEY = ""` deletes the variable, so the key from `.env` is used. Module 7 stores the policy vectors, so that they are not made again at every start.

## Older trackers that disagree with the code

These are not used to decide the stage: `PROGRESS.md`, `kit/MODULE-5-STATUS.md` and `MODULE-6-COMPLETE.md`. `guide-docs/audit-report.md` explains why.

## Approvals

The audit entries named here are in `guide-docs/audit.md`. The documents of the finished modules are in `guide-history/`.

- Module 1, Start: approved in the audit entry of 2026-12-30T14:55:35Z.
- Module 1, Requirements: approved in the audit entry of 2026-12-30T15:00:03Z.
- Module 1, Execution plan, including the removal of `tests/test_links.py`: approved in the audit entry of 2026-12-30T15:02:58Z.
- Module 1, Code generation plan, with four changes: approved in the audit entry of 2026-12-30T15:09:00Z.
- Module 1, the tests in `tests/test_module1.py`: approved in the audit entry of 2026-12-30T15:19:13Z.
- Module 1, Code and test run, and the one-line `.gitignore` change: approved in the audit entry of 2026-12-30T18:38:52Z.
- Module 1, Finish: approved in the audit entry of 2026-12-30T18:57:05Z. The user also decided to leave out the `.docx` and not to build the optional pre-commit check.
- Module 2, Requirements: approved in the audit entry of 2026-12-30T21:57:16Z.
- Module 2, Execution plan, including the reversed `temperature` test, the six live tests without that argument, the removal of the old matching functions and the shorter `POST /api/orders/match` answer: approved in the audit entry of 2026-12-30T22:03:48Z.
- Module 2, Code generation plan, with three changes and the extra file `tests/test_module2_live.py`: approved in the audit entry of 2026-12-30T22:15:36Z. The closest-order rule stays.
- Module 2, the tests in `tests/test_module2.py` and `tests/test_module2_live.py`, with three additions: approved in the audit entry of 2026-12-30T22:40:36Z.
- Module 2, the code so far, subject to the live results and the browser check, and the wider key pattern: approved in the audit entry of 2026-12-30T23:01:25Z.
- Module 2, Code and test run, after the user's browser check: approved in the audit entry of 2026-12-30T23:19:40Z.
- Module 2, Finish: approved in the audit entry of 2026-12-30T23:47:39Z.
- Module 3, Requirements: approved in the audit entry of 2026-12-31T00:08:14Z, with four points for the execution plan.
- Module 3, Execution plan: approved in the audit entry of 2026-12-31T00:25:47Z.
- Module 3, Code generation plan: approved in the audit entry of 2026-12-31T10:13:29Z, with three changes.

## Project answers

All six are A, the recommended option (audit entry 2026-12-30T14:58:55Z): every check must pass; no order means hold; Autopaid records one simulated `TEST-` payment; one accepted invoice closes an order; held invoices count towards the weekly budget; automated tests plus one short browser check per module.

## Module 3 answers

1A, 2A, 3D, 4A (audit entry 2026-12-30T23:59:57Z). A bill with no number is known by supplier, date and amount; with no date either, approval is refused. A rejected bill that comes back is held as `rejected_before`. A waiting bill counts towards the budget unless approving it would be refused, and both use the same check. A failed test payment holds the bill as `payment_failed`. A payment that was made but not saved is finished later with its original ID, never repeated. The same supplier, date and amount is a duplicate even with different numbers. The tests for two requests at the same moment must fail every time on the old code. New expected results are approved for `test_a_copy_is_refused_if_the_incomplete_bill_was_accepted` and `test_a_copy_of_a_complete_held_bill_is_still_refused`.

## Module 2 answers

All four are A, the recommended option (audit entry 2026-12-30T21:51:48Z): every failed upload becomes a held record with its file; an amount that fits no open order is held as `amount_mismatch` against the closest open order, which closes if the owner approves the bill; a clearer copy of an incomplete held bill is read as a normal bill; at most three live Gemini calls (one English PDF, one Hindi bill, one Marathi bill), made last and not retried. The user must add their own key to `.env` before those calls.

## For the Module 5 questions

- A bill with a wrong amount is compared with the closest open order, which can be another order from the same supplier. Example: Rs 5,400 for `PO-007` (Rs 4,800) is compared with `PO-015` (Rs 5,600). The user decided that in Module 5 the owner must be able to choose the order.
- Approval checks again whether the order is closed, but no other rule. Module 5 must check all of them again. Until then a bill held as `already_billed` can only be rejected.
- A bill from a supplier who is not on file cannot be approved. The owner needs a way to pick or add the supplier.
- Different invoice numbers can look the same after slashes are removed: `1/12` and `11/2` both become `112`. A real bill can then be Blocked and never approved. The owner needs a way out.
- A bill from an unknown supplier waits. If the owner adds the supplier and uploads the bill again, the copy is Blocked, because the first one is still waiting. Until the owner can pick the supplier on the first bill, they must reject it and upload it once more.
