# Module 2 execution plan: reading and matching

**Changed by the user's message of 2026-12-30T22:15:36Z:** steps 2, 8, 12 and 17, and the test table. **And by the message of 2026-12-30T22:40:36Z:** steps 4 and 8, the test table, and the live command.

Two units of work, in this order. Unit A comes first because Unit B needs the saved confidence and free text.

**Two extra stops in the code stage:**

1. After I write the tests and run them, so that you can check they fail for the right reason.
2. After every offline test passes, so that you can add your own Gemini key to `.env`. Then I make the three approved calls.

## Your approval is needed for these

**No file is removed.** Four changes need your eye:

- **One existing test is reversed.** `test_gemini_temperature_config` in `tests/test_gemini.py` checks that `temperature` is sent. Requirement A7 says it must not be, so the test will check that it is never sent.
- **Six live tests lose one argument.** Two in `tests/test_gemini.py` and four in `tests/test_scope.py` pass `temperature`, which the function will no longer accept. What they check stays the same.
- **Old matching code goes.** In `src/order_matcher.py`: `find_matching_orders()`, its three similarity helpers, `link_invoice_to_order()` and `get_order_by_id()`. In `src/payment_processor.py`: `match_purchase_order()`. One new function replaces them.
- **`POST /api/orders/match` stays, with a shorter answer.** No page uses this route. It will use the new function and return one order or none, without similarity scores.

`tests/test_module1.py`, which you approved, is not changed and must still pass.

## First: the tests

| Step | File | Change |
|---|---|---|
| 1 | `tests/fixtures/invoices/` (3 new files) | `english_pdf.pdf`, `hindi_typed.jpg` and `marathi_simple.jpg`, with invented data. The browser on this computer draws them, because the project's image library cannot join Hindi letters correctly. |
| 2 | `tests/test_module2.py` and `tests/test_module2_live.py` (both new) | Write the tests below, run the offline ones, show the failures. The live file holds only the three live tests and never imports the app. **Stop for approval.** |

## Unit A: invoice reading

| Step | File | Change |
|---|---|---|
| 3 | `src/db.py` | Add the `confidence` and `notes` columns. For an older database, copy the file first, then add them. |
| 4 | `src/gemini_client.py` | One constant for the model name. No `temperature`. Send a PDF in the accepted form. Turn off the Google library's own hidden retry, so that one attempt is one request. Log the type of an error, not its text. Tell a blocked answer apart from a failed call. |
| 5 | `src/invoice_reader.py` | Ask for confidence and free text. Convert digits and clean the values in one function. Always save a record, with a fixed sentence when something went wrong. |
| 6 | `src/agent.py` | Stop passing `temperature`. |
| 7 | `src/dashboard.py` | Leave missing amounts out of totals. Add one small helper that writes "Not read". |
| 8 | `app.py` | Upload: keep the file and record, give each file a unique name, make one AI call, and never return the free text or raw error text. Approve: refuse a bill with no amount, no supplier on file, or an order that another accepted invoice has closed. Exports: "Not read". |
| 9 | `templates/`: `invoices`, `invoice_detail`, `dashboard`, `chat`, `audit` | "Not read" for a missing value. The chat also shows why a reading failed. |
| 10 | `tests/test_gemini.py`, `tests/test_scope.py` | The two corrections above. |

## Unit B: order matching

| Step | File | Change |
|---|---|---|
| 11 | `data/payments.csv` (new) | Invented payments for SUP001 to SUP006, all before 2024-01-15. |
| 12 | `src/order_matcher.py` | One function, `choose_order()`. It prefers an open order that fits, then a closed order that fits, then the closest open order. The duplicate check ignores a record with no number, date or amount, unless it was accepted. |
| 13 | `src/supplier_matcher.py` | Find suspended suppliers too, active ones first. |
| 14 | `src/decide_payment.py` | Only the `PAY-003` check: the new reason `already_billed`, and the order number in the message. |
| 15 | `src/payment_processor.py` | Use `choose_order()`, and pass confidence and free text to the engine. This becomes the only place that saves the chosen order. |
| 16 | `app.py`, `templates/invoice_detail.html`, `templates/dashboard.html` | The upload no longer matches orders itself. An order that did not pass `PAY-003` is labelled "Closest order", not "Matched", and is not counted as a match on the Dashboard. |
| 17 | - | Run all tests and `uv run check.py`. **Stop for your key**, and show the exact live command. Run only the live file. Write the test report. |

## Tests in `tests/test_module2.py`

| Covers | Tests |
|---|---|
| A1, A2 | Confidence 0.79, 0.80, missing, `"high"` and 1.5, each through a real upload. A warning word in the free text. Devanagari number, date and amount. Commas, the rupee sign, a zero amount and `15/01/2024`. |
| A3, A7 | The PDF bytes and type that reach the stand-in for Gemini. One call per upload. No `temperature`, no hidden retry, one model name. |
| A4 | The faults, including a refused request and a blocked answer. Each leaves one held record, its file and a fixed sentence. Two uploads with the same file name keep two files. |
| A5, A6 | A record with only a file name: every page and all three exports answer HTTP 200. Totals leave it out. Approving gives HTTP 400 and changes nothing for a missing amount, a missing supplier name, a Hindi-only name, and an order that is already closed. |
| B1 | All 24 sample bills find their own order, with `PO-001`, `PO-005` and `PO-014` named. Closest total, nearest date, lower order number. A changed tolerance in the `shop` row. |
| B2, B3 | Closed by Autopaid, closed by approval, not closed by a hold. `amount_mismatch`, `already_billed` and `no_order`. The "Closest order" label. |
| B4 to B8 | Suspended supplier. History for six suppliers and none for two. A clean Sharma bill Autopaid by `AUTO-001`. A clearer copy accepted, once for each missing field, and refused if the incomplete record was accepted. A true copy refused. The saved order. The older database: copied, upgraded, and unchanged the second time. |
| Guardrails | With confidence 1.0, no failed check gives Autopaid. An invented number placed only in the free text is not found in any page, reply, export or log. |
| A8, live | In `tests/test_module2_live.py`: three tests, skipped unless `RUN_LIVE=1`. The PDF must match exactly. The Hindi and Marathi results are printed as they are. |

## What I will not do

- Change `uv.lock`, `pyproject.toml`, `SPEC.md`, the handbook or the README.
- Change how duplicates are deleted, how Reject works, or when the week starts (Module 3).
- Mask account numbers in the upload reply (Module 4), build the correction page or repair the broken order panel (Module 5), or replace the invented Dashboard numbers (Module 6).
- Check the other rules again when you approve a bill, or let you choose the order (Module 5).

## Risks

- **A confident wrong reading.** Confidence is the AI's own opinion. A wrong amount is still compared with the order, and a wrong account number with the supplier record.
- **Starting the app uses your key.** Once `.env` has a key, each start makes at least one Gemini call per policy rule, for the assistant's search. That happens today too. My live tests do not start the app, so they make exactly three calls. For your browser check, I start it without a key.
- **History loads by itself.** On the next start, any database with an empty `payments` table gets the invented history.
