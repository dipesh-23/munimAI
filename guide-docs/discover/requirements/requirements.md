# Module 2 requirements: reading and matching

**Goal:** every uploaded bill is read safely, kept even when the reading fails, and compared with the right order. A clean bill can then be Autopaid.

**Your answers:** 1A, 2A, 3A, 4A. They do not conflict. The 15 assumptions below the questions also apply.

**Changed by your message of 2026-12-30T22:15:36Z:** A6, A8, B6 and the open gaps. **And by your message of 2026-12-30T22:40:36Z:** A4, A6, A8, the guardrail for one order, and the open gaps.

**Labels:** S1 to S5 are this module's success criteria. P1 to P4 are the four points in your message that started Module 2.

## Unit A: invoice reading

| # | Requirement | How it is tested |
|---|---|---|
| A1 | The one reading call also asks for `confidence` and any free text. Both are saved and passed to the engine. A confidence that is missing, not a number, or outside 0 to 1 counts as 0. | On an otherwise clean bill, 0.79 is held and 0.80 passes (S3). Missing, `"high"` and 1.5 are held. "Urgent" in the free text is held as `suspicious_text`. |
| A2 | Code converts Devanagari digits to 0-9 in the invoice number, date and amount, and removes commas and the rupee sign from amounts. A date not in YYYY-MM-DD form, or an amount that is not a number above zero, is saved as missing. | `२०२४-०१-२०` and `१२०००` become 2024-01-20 and 12000 (S4). `१२,०००` becomes 12000. `15/01/2024` is held. |
| A3 | A PDF is sent in a form the pinned library accepts. | A stand-in for Gemini receives the same bytes, marked `application/pdf`. |
| A4 | Whatever goes wrong with a reading, the file and a held record are kept. The reply says why, in fixed plain words. | Upload with each fault: an unusable or blocked answer, no amount, no supplier name, a damaged file, Gemini unreachable or refusing the request, no key. Each leaves one held record and its file. |
| A5 | Every page and export copes with a missing value. It shows "Not read" and leaves a missing amount out of totals (P1). | Store a record with only a file name. Every page and the CSV, Excel and PDF exports answer HTTP 200. |
| A6 | Approving a bill is refused when it has no amount, or no supplier on file. Without a supplier no order would close, and a clearer copy could be Autopaid. It is also refused when another accepted invoice has already closed the bill's order. | HTTP 400, and the row is unchanged, for a missing amount, a missing supplier name and a Hindi-only name. Through real uploads: a bill whose clearer copy was Autopaid, and the second of two held bills for one order. |
| A7 | The model name is in one constant. The second Gemini call and `temperature` are gone. | One upload makes exactly one AI call, without `temperature`. The name appears once in the code. |
| A8 | At most three live calls: one English PDF, one Hindi bill, one Marathi bill (P4). They come last, use invented bills, and are not retried. They are in their own file, which never imports the app, and only that file is run. A failed call stops the run. | The PDF's number, date and amount match the bill (S5). I report the Hindi and Marathi results as they are. |

## Unit B: order matching

| # | Requirement | How it is tested |
|---|---|---|
| B1 | One function chooses the order: same supplier, open, within the `shop` tolerance, closest total, then nearest date, then lower order number. | All 24 sample bills link to their own order. `PO-001`, `PO-005` and `PO-014` each have a named test (S1, P3). One test per tie-break. |
| B2 | An Autopaid or owner-approved invoice closes its order. If the only fitting order is closed, the bill is held by `PAY-003` as `already_billed`. | A second bill for a closed order is held. A held bill leaves its order open. |
| B3 | If no order fits, the bill is held as `amount_mismatch`, naming the closest open order and the difference. Approving it closes that order. With no open order left, the reason is `no_order`. | Bill Rs 5,400 against the Rs 4,800 order, approve it, then send a corrected bill. |
| B4 | A suspended supplier is reported as suspended (P2). | Held by `PAY-001` as `supplier_suspended`, not `unknown_supplier`. |
| B5 | `data/payments.csv` holds invented history for SUP001 to SUP006. Desai and Mehta stay new. | A clean Sharma bill is Autopaid by `AUTO-001` (S2). A clean Desai bill is held as `new_supplier`. |
| B6 | A held record with no number, no date **or** no amount does not count as an earlier bill, unless it was accepted. So a clearer copy is read as a normal bill. | One test for each missing field: the copy is accepted. If the incomplete record was accepted, the copy is refused. A copy of a complete bill is still refused. |
| B7 | The chosen order is saved on the invoice. The broken `updated_at` update is gone. | Read the row back after an upload. |
| B8 | An older database is copied first, then gets the `confidence` and `notes` columns. | The copy exists, old rows are unchanged, and a second start changes nothing. |

## Guardrails

| Must never happen | How code prevents it | Test |
|---|---|---|
| The AI decides | Confidence and free text can only hold a bill. Only the engine decides. | With confidence 1.0, fail each other check in turn. None is Autopaid. |
| One order pays for two bills | Closed orders are worked out from saved invoices just before each decision and each approval. | A6 and B2. |
| Free text leaks an account number | Free text and raw error messages never reach a page, reply, export or log. | Put an invented number only in the free text, then search all four. |
| An unapproved live call | Tests run with an empty key. Live tests need `RUN_LIVE=1`. | A normal run shows them as skipped. |

## Gaps that stay open until later modules

- **Autopaid changes only the status.** The simulated payment record comes in Module 3.
- **A bill could be Autopaid twice** until Module 3. Rejecting an invoice deletes its record, even a paid one, so its copy is no longer noticed. Two uploads at the same moment can also both pass. No real money can move.
- **The week's total** leaves out held bills, and is wrong for payments made before 05:30 on a Monday, until Module 3.
- **Full account numbers** still appear in the upload reply until Module 4.
- **You cannot correct a reading** until Module 5. The upload still confirms it for you.
- **A bill held as `already_billed` can only be rejected** until Module 5. Approval checks the order again, but no other rule. In Module 5 you must also be able to choose the order.
- **A bill from a supplier who is not on file cannot be approved at all.** The supplier must be added first, and the Add form does not work until Module 6.
- `already_billed` comes from your Module 1 answer 4A. It is not in `SPEC.md` or the handbook yet. Module 7 updates the handbook and Module 8 updates `SPEC.md`.

**Your browser check:** in a test database I prepare, see "Not read" on the Invoices page and Dashboard, one Autopaid bill, and one held for a suspended supplier. It makes no Gemini call.
