# Module 1 requirements: questions

Write a letter after each `[Answer]:`. If you choose E, describe what you want. These six answers shape the whole project, so each question says which module uses it.

Two words used below: **hold** means the invoice waits for the owner. **Block** means it is refused.

## Question 1. Must every check pass before Autopay?

Today a matching purchase order pays at once, and the budget and auto-pay limit are never looked at. Used in Module 1.

- A) Yes. All six rules must pass: duplicate, supplier, bank details, order, budget and auto-pay. **(Recommended: one passing check can then never hide a failing one, and `SPEC.md` says the same.)**
- B) No. A matching order is enough once the duplicate and bank checks pass. This is what the app does today.
- C) All except the auto-pay limit: a matching order may be any size within the budget.
- D) All except the weekly budget: going over budget shows a warning but still pays.
- E) Other (please describe)

[Answer]: A

## Question 2. What happens to an invoice with no matching order?

Today it skips the order check and carries on. Used in Module 1.

- A) Hold it. The owner can still approve it. **(Recommended: the shop then pays by itself only for goods it ordered, as the handbook says.)**
- B) Hold it, and the owner must add an order before approving it.
- C) Pay it if it is under the auto-pay limit and the supplier has been paid before.
- D) Block it.
- E) Other (please describe)

[Answer]: A

## Question 3. What does Autopaid do?

Today it only writes the word `autopaid` on the invoice. There is no payment record, payment time or ID. No option here moves real money. Used in Module 3.

- A) It records one simulated payment, with a time and an ID that starts with `TEST-`. **(Recommended: it proves that a bill is paid once and only once, and it is clearly marked as a test.)**
- B) It only marks the invoice as approved, with no payment record.
- C) It marks the invoice as ready, and the owner clicks once more to record the simulated payment.
- D) It marks the invoice as ready, the owner pays outside the app, and then types in a reference number.
- E) Other (please describe)

[Answer]: A

## Question 4. Can one order be billed more than once?

Today one order can be billed and paid any number of times. In the audit's test run, order `PO-012` was paid three times. Used in Module 2.

- A) No. One accepted invoice (Autopaid or approved by the owner) closes the order, and a later bill is held. **(Recommended: it is the simplest rule that stops double billing, and the demo data already expects a part bill to be held.)**
- B) Yes, in parts, until the parts add up to the order total.
- C) Yes, but only the first bill can be Autopaid. The owner approves every later one.
- D) Yes, with no limit, as today.
- E) Other (please describe)

[Answer]: A

## Question 5. Do held invoices count towards the weekly budget?

Today only paid invoices count. Blocked and rejected invoices would not count under any option. Used in Module 3.

- A) Yes, every held invoice counts until the owner decides. **(Recommended: approving the held bills later cannot then overspend the week, and `SPEC.md` says the same. The cost: one large wrong bill can hold up other payments until the owner rejects it.)**
- B) Only held invoices that have a known supplier and a matching order count, so a fake bill cannot use up the budget.
- C) No. Only paid invoices count, as today.
- D) No, but the dashboard warns when paid and held invoices together pass the budget.
- E) Other (please describe)

[Answer]: A

## Question 6. How much should you test by hand at each module?

Used in every module.

- A) Automated tests, plus one short browser check per module. **(Recommended: tests catch wrong rules, and a quick look catches broken pages.)**
- B) Automated tests only, with one full browser run at the end of the project.
- C) Automated tests, plus a browser check only in modules that change pages.
- D) Automated tests, plus a full walk through every page after each module.
- E) Other (please describe)

For any browser check, I will prepare a separate test database, so it needs no Gemini call and does not touch your data.

[Answer]: A

---

## My assumptions for Module 1

You don't need to answer these. If one is wrong, tell me its number.

1. **Rule order.** I use the order in your prompt: missing or invalid data, `PAY-002`, `PAY-001`, `PAY-006`, `PAY-003`, `PAY-004`, `AUTO-001`. So a lookalike supplier name is held by `PAY-001`. The demo data expects `PAY-006`, and I will correct that label in Module 8.
2. **Every check is saved, even after one fails.** A check that cannot run is saved as failed, never as passed. For example, bank details cannot be compared when the supplier is unknown.
3. **Bank details.** Account number, IFSC (the bank branch code) and UPI ID must all match, ignoring spaces and capital letters. If the supplier has a detail on file and the invoice does not print it, the invoice is held.
4. **Suspended suppliers** are held by `PAY-001`, as the handbook says.
5. **Tolerance** (the allowed difference from the order) is the larger of 1% of the order and Rs 50. Exactly at the limit passes, and one paisa over is held. Money is compared in whole paise, so rounding cannot change a result.
6. **Dates.** A date after today in India is held. Old dates are accepted, because the sample orders are from January 2024.
7. **Missing settings.** If the `shop` row or one of its values is missing or invalid, the invoice is held. The code never falls back to an invented limit.
8. **"Paid before"** means the supplier has a row marked `paid` in the `payments` table. That table stays empty until Module 2.
9. **Suspicious words** are found in any mix of capital letters, and "pre approved" counts the same as "pre-approved". Until Module 2 stores the invoice's free text, only the invoice number can be searched.
10. **Two older paths stay for now, and neither pays without the owner.** Upload still refuses and deletes duplicates until Module 3. The owner's Approve button, which asks for the password, still works without a re-check until Module 5. It also saves the word `autopaid`, marked `manual_confirmation`.
11. **Stored invoices are not decided again.** The new rules apply to invoices processed after the change.
