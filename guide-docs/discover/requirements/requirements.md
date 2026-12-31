# Module 3 requirements: payment records

**Goal:** every accepted bill gives exactly one test payment, no bill or order is paid twice, and every important action leaves an audit entry that nobody can change.

**Your answers:** 1A, 2A, 3D, 4A, with three additions. They fit together as one design. The 24 assumptions in the questions file also apply. A number in brackets, such as (10), points to one of them.

**Changed by your message of 2026-12-31T00:08:14Z:** A2, A3, A7, B4, B5, B7, the two sections below the tables, and the open gaps.

**Changed by your message of 2026-12-31T10:13:29Z:** A7, and one more open gap.

**Labels:** S1 to S6 are this module's success criteria. P1 to P5 are the five points that started Module 3. N1 to N3 are the additions in your last message.

## Unit A: duplicates and the audit trail

| # | Requirement | How it is tested |
|---|---|---|
| A1 | Invoice numbers are compared without case, spaces, hyphens and slashes. The same supplier, amount and exact date is also a duplicate, even with another number (10). Unknown suppliers are compared by cleaned-up name (12). | `KG/2024/0892`, `KG-2024-0892` and `kg/2024/0892 ` are one bill (S1). Two Rs 2,500 dairy bills on consecutive days are both kept (S3). An unknown supplier's bill, uploaded twice, is Blocked the second time. |
| A2 | A duplicate stays as a visible Blocked record, with its file. It is written to the duplicate log in the same step (P5). | The copy is Blocked and has a file, one log row and no payment. The log also works for an unknown supplier, and when the earlier bill has no number. |
| A3 | A bill with no number is known by its supplier, date and amount (1A, P3). With no date either, approval is refused. A later copy that has no number either is held as `missing_data`, because that check comes first, and it cannot be approved. | Approve a bill with no number, then upload its numbered copy: Blocked. Upload a copy with no number: held, and approving it gives HTTP 400. With no number and no date: HTTP 400, and the row is unchanged. |
| A4 | Reject marks a bill as rejected and never deletes it. A paid or Blocked bill cannot be rejected. A rejected bill that comes back is held as `rejected_before` (2A). | Reject, then upload again: held, never Autopaid, and it can be approved. Rejecting a paid bill: HTTP 400, and the row is unchanged. |
| A5 | The database itself refuses a second bill with the same number, a second one with the same date and amount, and a second accepted bill for one order (16, 17, P4). | See "Two requests at the same moment" below (S2, N3). |
| A6 | `src/audit.py` has one function and one table. It records: login, failed login, logout, upload, extraction, every decision, duplicates, approval, rejection, supplier changes, viewing full bank details, order changes and settings changes. The database refuses to change or delete a row. | One test per event. `UPDATE` and `DELETE` fail (S5). If the audit entry cannot be saved, the change is not saved either (6). |
| A7 | An audit row never holds full bank details, a password or free text from the bill (P1; 1 to 5). Masking does not touch the actor's e-mail, our own record and order numbers, or the `TEST-` ID. | Do every action once with marked values, then search every audit row for them. A field that is not on the list is an error. A UPI ID without `@` is masked completely. The e-mail, the numbers and the `TEST-` ID can be read in full on the Audit page, and a real UPI ID in an invoice number is masked. |
| A8 | The Audit page shows every event, newest first, in India time. | An upload, its decision, its payment and a duplicate all appear. |

## Unit B: the simulated payment

| # | Requirement | How it is tested |
|---|---|---|
| B1 | `src/gateway.py` is a mock with no network code. `pay(payee, amount, key)` returns an ID that starts with `TEST-`, refuses the same key twice, and can be told to fail. Autopaid and approval both use it (18). | The same key is refused, also after a restart. The file imports nothing that can reach a network. |
| B2 | The payment row, the bill's status, `paid_at` and the audit entry are saved together or not at all. | One Autopaid bill gives one row, one `TEST-` ID and one audit entry that says "paid" (S4, 9). |
| B3 | If the gateway fails, the bill is held as `payment_failed` and its order stays open (4A). | A forced failure gives no row, no ID and no "paid" entry (S4), and one entry that says it failed. Approving the bill later pays once. |
| B4 | If the gateway pays but saving fails, the payment is finished later, never repeated (N2). | See "Paid, but not saved" below. |
| B5 | The week's total is the payment rows (P2) plus every waiting bill that approval would accept (3D). One function says why approval is refused, and both the approval route and the total use it (N1). The engine, the Dashboard and the exports show the same total (19). | For each reason to refuse, `payment_mismatch` included: approval gives HTTP 400, and the bill is not counted. A bill with no order that can be approved is counted. A Rs 55,000 bill from an unknown supplier does not stop Autopay. A held bill counts once before approval and once after. |
| B6 | Times are compared as real times in India time (20). | A payment at 02:00 on Monday counts in the new week (S6). Also Sunday 23:59 and Monday 00:00. |
| B7 | Foreign keys are on (22). An older database is copied first, then upgraded. A second start changes nothing (21). An accepted bill gets a payment row marked `imported`, with no `TEST-` ID. If it has no supplier on file, no amount, or neither number nor date, it gets no row: the bill stays unchanged, and an audit entry names it. | Upgrade a Module 2 database twice, with one good accepted bill and one of each kind that cannot get a row. An order for an unknown supplier gives HTTP 400. With two old accepted bills for one order, the app stops, names them and changes nothing. |

## Two requests at the same moment (N3)

The test does not depend on luck. It stops each request just after its first check, and lets it go on only when the other has passed that check too. The old code then bills twice every time, and I will show that before writing any code.

The new code lets only one request at a time check, pay and save, so the second one waits. **This covers nothing else.** The Gemini call and the password check come before it, and never run while the database is locked. A test holds one reading open, and another upload and an approval must finish in the meantime.

In the forced test, the second request is therefore still waiting. So the test stops waiting after a short, fixed time and continues. Three cases, each with exactly one accepted bill: the same bill uploaded twice, two bills for one order, and two approvals for one order.

A second test goes past the app and writes straight to the database. Each of the three rules in A5 must refuse it there too.

## Paid, but not saved (N2)

A database can undo its own steps, but it cannot undo what a payment company has done. So:

1. **The gateway keeps its own list,** in a small file next to the database, as a real payment company would. The file is `munimai.gateway.db`, which `.gitignore` already covers with `*.db`. It saves the key, payee, amount, time and ID. It still refuses the same key twice, but it can also answer "was this key paid?" and give the original ID.
2. **If saving fails,** the database goes back to how it was. The bill is not marked as paid.
3. **The app finishes old business first.** When it starts, and before it decides, approves or rejects any bill, it asks the gateway about each unfinished or waiting bill. If a key was paid, the app saves the missing row with the original ID and time, marks the bill as paid, and adds the audit entry `payment_recovered`. It does not call `pay()` again.
4. **If the gateway has no such payment,** the bill waits for the owner. It never stays without a decision.
5. **If the amount in the gateway's list is different,** nothing is filled in. The bill is held as `payment_mismatch`. It cannot be approved, because the gateway would refuse its key, and it does not count towards the budget. A plain sentence shows both amounts and says what the owner can do: if the amount was misread, reject the bill and upload a clearer copy; if the bill really is different, reject it and ask the supplier for a new invoice number. When a clearer copy shows the gateway's amount, the earlier payment is recorded for it.
6. **If saving fails again,** the action stops with an error, and no other bill is decided until it works.

Step 3 looks at every waiting bill, not only the one that is tried again. Otherwise a second bill for the same order could be Autopaid in between.

**Tests:** make saving fail once after the payment, then try each next step: approve the same bill, upload its copy, upload another bill for the same order, reject it, and restart the app. Each time the gateway has one payment, the database has one row with the same ID, and the bill is paid.

## Guardrails

| Must never happen | How code prevents it | Test |
|---|---|---|
| The same bill is paid twice | The engine, the database rules and the gateway each refuse it | A1, A5, B1, B4 |
| A bill is Autopaid although a check failed | Only `decide_payment()` can choose Autopaid. Step 3 above only records a payment that was already made. | Fail each check in turn: no payment is made |
| Real money moves | The gateway has no network code, and every ID starts with `TEST-` | B1 |
| A secret stays in the audit trail for ever | The function accepts only listed fields, and masks them | A7 |
| History is changed or lost | Bills are never deleted, and audit rows are locked by the database | A4, A6 |

`tests/test_module1.py` does not change. The two Module 2 tests you named get new expected results. They still prove that the copy is never paid, and that it leaves a Blocked record. One line in `tests/test_suppliers.py` changes too, because it expects a UPI ID without `@` to be shown in full. The execution plan names the exact changes. No live Gemini call is needed.

## Gaps that stay open until later modules

- **Approval does not run all checks again** until Module 5. The owner can still approve a bill that is over budget, has changed bank details, or comes from a suspended supplier.
- **A large waiting bill that uses a known supplier's name** still counts towards the budget until the owner rejects it. It can stop Autopay for that long.
- **Two waiting bills for one order both count** towards the budget until one of them is approved.
- **Different invoice numbers can look the same** (for Module 5). Without slashes, `1/12` and `11/2` both become `112`. So a real bill can be Blocked, and a Blocked bill can never be approved.
- **A real second bill** for the same amount on the same day is Blocked and cannot be paid in the app. You accepted this.
- **Full account numbers** still appear on pages and in replies until Module 4. Audit rows are masked now.
- **Rejected and Blocked bills** get their own tabs in Module 5.
- **New reason words** (`already_billed`, `rejected_before`, `payment_failed`, `payment_mismatch`) are not in the handbook or `SPEC.md` yet. Modules 7 and 8 add them.

**Your browser check:** in a test database I prepare, see one paid bill with its `TEST-` ID, its copy Blocked, one bill rejected and still visible, and all of it on the Audit page. It makes no Gemini call.
