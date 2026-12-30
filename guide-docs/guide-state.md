# G.U.I.D.E. state

**Last updated:** 2026-12-30T18:57:05Z
**Active module:** None. Module 1 is finished and Module 2 has not started (eight modules; see `guide-docs/completion-prompt.md`)
**Active stage:** None. The Module 1 Finish is approved. Its commit is "Module 1: one decision engine, all seven checks must pass before Autopay".
**Last completed stage:** 7. Finish (Module 1).
**Next stage:** Module 2, stage 1 (Start). Wait for the user to ask for it. First copy `guide-docs/discover/` and `guide-docs/build/` into `guide-history/module-1/`, empty those two folders, then start.

## Module 1 stage record

| # | Stage | Phase | Status | Evidence |
|---|---|---|---|---|
| 1 | Start | - | Approved | `guide-docs/audit.md`, entry 2026-12-30T14:55:35Z |
| 2 | Requirements | Discover | Approved | `guide-docs/audit.md`, entry 2026-12-30T15:00:03Z |
| 3 | User stories | Discover | Not needed. The prompt asks for them in Module 5 only | `guide-docs/completion-prompt.md` |
| 4 | Execution plan | Discover | Approved | `guide-docs/audit.md`, entry 2026-12-30T15:02:58Z |
| 5 | Code generation plan | Build | Approved with four changes | `guide-docs/audit.md`, entry 2026-12-30T15:09:00Z |
| 6 | Code and test run | Build | Approved, after the user's browser check | `guide-docs/audit.md`, entry 2026-12-30T18:38:52Z; `guide-docs/build/test-report.md` |
| 7 | Finish | Deploy | Approved | `guide-docs/audit.md`, entry 2026-12-30T18:57:05Z |

## Modules

| Module | Status |
|---|---|
| 1. Decision rules | Finished and approved |
| 2. Reading and matching | Not started |
| 3. Payment records | Not started |
| 4. Security | Not started |
| 5. Owner review | Not started |
| 6. Pages and dashboard | Not started |
| 7. Assistant and policy search | Not started |
| 8. Evidence and documents | Not started |

## Files checked on this date

- Present: `.kiro/steering/guide_workflow.md`, `guide-docs/audit-report.md`, `guide-docs/audit.md`, `guide-docs/completion-prompt.md`, `CLAUDE.md`, `SPEC.md`, `handbook/payment-policy.md`, `kit/02-SYNTHETIC-DATA-SPEC.md`.
- Absent: `guide-history/` (no module is finished yet), `munimai.db`, `uploads/`, `.env`, and the two presentation files (PPT content summary and Incursion 2027 deck). Module 8 needs the deck for `guide-docs/deck-corrections.md`.
- Corrected: the earlier version of this file said `.kiro/` does not exist. It exists now.
- Staged at the Module 1 Finish: `.kiro/steering/guide_workflow.md`, `CLAUDE.md` and `guide-docs/`. Left out: `.kiro/steering/GUIDE Workflow.docx`, because it is the user's own notes file and no plan names it.

## Starting point, before any code change

Python 3.12.16 and pytest 8.3.4, installed with `uv sync --frozen`. Tests ran in throwaway copies of commit `1c02f88` with an empty Gemini key, because the current tests write to `munimai.db`.

- Documented command, `pytest`: stops while loading. `ModuleNotFoundError: No module named 'src.links'`, `1 error in 13.86s`.
- All other test files, run by file: 99 passed, 34 failed, 5 skipped (138 tests). `tests/test_links.py` could not load.
- Failures by file: `test_decide_payment.py` 17, `test_gemini.py` 8, `test_scope.py` 4, `test_supplier_matcher.py` 3, `test_auth.py` 1, `test_suppliers.py` 1.
- `test_search_relevance` passed in this run, but it uses random numbers, so the counts can change by one.
- The pinned Google library has neither `types.Part` nor `types.Blob`, so PDF reading cannot work today (Module 2).

## Conflicts between documents, for the user to settle

1. **Lookalike supplier.** `kit/02-SYNTHETIC-DATA-SPEC.md` expects a lookalike name with a new account to be held as `bank_changed` (`PAY-006`). The prompt checks the supplier first, and names must match exactly, so it will be held by `PAY-001`.
2. **Rule order.** The prompt includes both `PAY-001` and `PAY-006`. `SPEC.md` leaves out `PAY-001`, and the handbook leaves out `PAY-006`. The prompt ranks higher.
3. **Outcome words.** `SPEC.md` and the kit say pay, hold and block. The prompt says `autopaid`, `waiting_for_review` and `blocked`. The prompt ranks higher.

## Older trackers that disagree with the code

These are not used to decide the stage: `PROGRESS.md`, `kit/MODULE-5-STATUS.md` and `MODULE-6-COMPLETE.md`. `guide-docs/audit-report.md` explains why.

## Approvals

- Module 1, Start: approved in the audit entry of 2026-12-30T14:55:35Z.
- Module 1, Requirements: approved in the audit entry of 2026-12-30T15:00:03Z.
- Module 1, Execution plan, including the removal of `tests/test_links.py`: approved in the audit entry of 2026-12-30T15:02:58Z.
- Module 1, Code generation plan, with four changes: approved in the audit entry of 2026-12-30T15:09:00Z.
- Module 1, the tests in `tests/test_module1.py`: approved in the audit entry of 2026-12-30T15:19:13Z.
- Module 1, Code and test run, and the one-line `.gitignore` change: approved in the audit entry of 2026-12-30T18:38:52Z.
- Module 1, Finish: approved in the audit entry of 2026-12-30T18:57:05Z. The user also decided to leave out the `.docx` and not to build the optional pre-commit check.

## Notes for Module 2, from the user

- Pages must cope with an invoice that has no amount. Today `templates/invoices.html`, `templates/invoice_detail.html` and `templates/dashboard.html` format the amount directly, which fails when it is missing.
- A suspended supplier is reported as unknown, because `src/supplier_matcher.py` only looks at active suppliers.

## Project answers

All six are A, the recommended option (audit entry 2026-12-30T14:58:55Z): every check must pass; no order means hold; Autopaid records one simulated `TEST-` payment; one accepted invoice closes an order; held invoices count towards the weekly budget; automated tests plus one short browser check per module.
