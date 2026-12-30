# G.U.I.D.E. state

**Last updated:** 2026-12-30T23:47:39Z
**Active module:** Module 2, Reading and matching (of eight; see `guide-docs/completion-prompt.md`)
**Active stage:** None. The Module 2 Finish is approved. Its commit is "Module 2: safe invoice reading and one order-matching rule".
**Last completed stage:** 7. Finish (Module 2). Module 1 is commit `ad61dac`.
**Next step:** Module 3, Requirements. The user has asked for it. First copy `guide-docs/discover/` and `guide-docs/build/` into `guide-history/module-2/` and empty those two folders.

## Module 2 stage record

| # | Stage | Phase | Status | Evidence |
|---|---|---|---|---|
| 1 | Start | - | Done as part of Requirements, as the user asked | `guide-docs/audit.md`, entry 2026-12-30T19:03:47Z |
| 2 | Requirements | Discover | Approved | `guide-docs/discover/requirements/requirements.md` |
| 3 | User stories | Discover | Not needed. The prompt asks for them in Module 5 only | `guide-docs/completion-prompt.md` |
| 4 | Execution plan | Discover | Approved | `guide-docs/discover/plans/execution-plan.md` |
| 5 | Code generation plan | Build | Approved, with three changes | `guide-docs/build/plans/code-generation-plan.md` |
| 6 | Code and test run | Build | Approved, after the user's browser check | `guide-docs/audit.md`, entry 2026-12-30T23:19:40Z; `guide-docs/build/test-report.md` |
| 7 | Finish | Deploy | Approved | `guide-docs/audit.md`, entry 2026-12-30T23:47:39Z |

## Modules

| Module | Status |
|---|---|
| 1. Decision rules | Finished, commit `ad61dac`. Documents in `guide-history/module-1/` |
| 2. Reading and matching | Finished and approved |
| 3. Payment records | Not started |
| 4. Security | Not started |
| 5. Owner review | Not started |
| 6. Pages and dashboard | Not started |
| 7. Assistant and policy search | Not started |
| 8. Evidence and documents | Not started |

## Files checked on this date

- Absent: `munimai.db`, `uploads/`, and the two presentation files (PPT content summary and Incursion 2027 deck). `.env` exists since 2026-12-31 (India time) and is never opened. Module 8 needs the deck for `guide-docs/deck-corrections.md`.
- Not tracked by Git, as the user decided: `.kiro/steering/GUIDE Workflow.docx`.
- Staged at the Module 2 Finish, not committed: the module's files, and the Module 1 documents in `guide-history/module-1/`.

## Starting point for Module 2, measured before any code change

Run in throwaway databases, with no Gemini call.

- With one held invoice that has no amount, `/invoices`, `/invoice/<id>`, `/dashboard` and the CSV, Excel and PDF exports all answer HTTP 500.
- Approving an invoice with no amount answers HTTP 200 and marks it `autopaid`. The next good bill is then held by `FAIL_SAFE`.
- 21 of the 24 sample orders match their own bill. `PO-001`, `PO-005` and `PO-014` do not.
- A suspended supplier's name returns no match, so the invoice is held as `unknown_supplier`.
- A date in Devanagari digits is refused as an invalid date.
- The Google library repeats a failed call on its own: 11 requests to a stand-in where the code asked for one. With `retry=None` it sent one.
- On Windows, a failed photo reading crashes the upload with HTTP 500: the app tries to delete the file while it is still open.
- Rejecting a paid invoice answers HTTP 200 and deletes its record. A copy of that bill is then no longer noticed. Module 3 fixes this.
- The pinned Google library has neither `types.Part` nor `types.Blob`. It accepts a PDF as a dictionary with `mime_type` and `data`.

## Conflicts between documents, for the user to settle

1. **Lookalike supplier.** `kit/02-SYNTHETIC-DATA-SPEC.md` expects a lookalike name with a new account to be held as `bank_changed` (`PAY-006`). The prompt checks the supplier first, and names must match exactly, so it will be held by `PAY-001`.
2. **Rule order.** The prompt includes both `PAY-001` and `PAY-006`. `SPEC.md` leaves out `PAY-001`, and the handbook leaves out `PAY-006`. The prompt ranks higher.
3. **Outcome words.** `SPEC.md` and the kit say pay, hold and block. The prompt says `autopaid`, `waiting_for_review` and `blocked`. The prompt ranks higher.

## Older trackers that disagree with the code

These are not used to decide the stage: `PROGRESS.md`, `kit/MODULE-5-STATUS.md` and `MODULE-6-COMPLETE.md`. `guide-docs/audit-report.md` explains why.

## Approvals

The audit entries named here are in `guide-docs/audit.md`. The Module 1 documents are in `guide-history/module-1/`.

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

## Points for Module 2, from the user

- Pages must cope with an invoice that has no amount. Today `templates/invoices.html`, `templates/invoice_detail.html` and `templates/dashboard.html` format the amount directly, which fails when it is missing.
- A suspended supplier is reported as unknown, because `src/supplier_matcher.py` only looks at active suppliers.
- The three sample bills matched to the wrong order must match the right one, with a test for each. Today the bill for `PO-001` is matched to `PO-021`, the one for `PO-005` to `PO-013`, and the one for `PO-014` to `PO-021`.
- No live Gemini call until the user approves the number of calls. The user has since approved at most three (answer 4A below).

## Project answers

All six are A, the recommended option (audit entry 2026-12-30T14:58:55Z): every check must pass; no order means hold; Autopaid records one simulated `TEST-` payment; one accepted invoice closes an order; held invoices count towards the weekly budget; automated tests plus one short browser check per module.

## Module 2 answers

All four are A, the recommended option (audit entry 2026-12-30T21:51:48Z): every failed upload becomes a held record with its file; an amount that fits no open order is held as `amount_mismatch` against the closest open order, which closes if the owner approves the bill; a clearer copy of an incomplete held bill is read as a normal bill; at most three live Gemini calls (one English PDF, one Hindi bill, one Marathi bill), made last and not retried. The user must add their own key to `.env` before those calls.

## Starting the app now that a key exists

Starting `app.py` in the normal way reads the key from `.env` and makes Gemini calls for the policy search. For a check without calls, the key must be emptied inside the program, before `app` is imported. In PowerShell, `$env:GEMINI_API_KEY = ""` deletes the variable, so the key from `.env` is used. Module 7 stores the policy vectors, so that they are not made again at every start.

## For Module 3

- Two requests at the same moment can still get past the "order is already billed" check: two uploads, two approvals, or one of each. The check and the save are separate steps. Module 3 puts them in one database transaction.
- When a copy is refused, writing it to the duplicate log fails, because `api_chat_upload_invoice` uses a name (`supplier_name`) that does not exist. This was so before Module 2.

## For the Module 5 questions

- A bill with a wrong amount is compared with the closest open order, which can be another order from the same supplier. Example: Rs 5,400 for `PO-007` (Rs 4,800) is compared with `PO-015` (Rs 5,600). The user decided that in Module 5 the owner must be able to choose the order.
- Approval checks again whether the order is closed, but no other rule. Module 5 must check all of them again. Until then a bill held as `already_billed` can only be rejected.
- A bill from a supplier who is not on file cannot be approved. The owner needs a way to pick or add the supplier.
