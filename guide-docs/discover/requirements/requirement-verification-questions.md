# Module 2 requirements: questions

Write a letter after each `[Answer]:`. If you choose E, describe what you want. There are four questions, because the prompt, your four points and your Module 1 answers already settle the rest.

Two words used below: **hold** means the invoice waits for the owner. A purchase order is **open** until one invoice for it is accepted, and **closed** after that (your Module 1 answer 4A).

## Question 1. Which failed uploads become a held record?

Today every failed upload is deleted, with its file. The prompt says to keep an unreadable or incomplete invoice. It does not say what to do when Gemini itself cannot be reached: no internet, no key, or the daily limit is used up.

- A) All of them. Whatever goes wrong with the reading, the file and a held record are kept. **(Recommended: nothing the owner uploads is lost, and in Module 5 the owner can type in the details even when the AI is down. The cost: trying again later makes a second record, and the first must be rejected by hand.)**
- B) Only when Gemini answered, but the reading is unusable or incomplete. If Gemini cannot be reached, show an error and keep nothing.
- C) Keep all of them, but try Gemini again automatically later.
- D) Keep the file, but make no invoice record.
- E) Other (please describe)

[Answer]: A

## Question 2. What happens when the amount fits no open order from that supplier?

The bill is held in every case. This decides what the owner sees, and whether approving the bill closes an order.

Example: the order is Rs 4,800 and the bill says Rs 5,400.

- A) Hold it as `amount_mismatch`, and name the closest open order and the difference. If the owner approves the bill, that order closes. **(Recommended: the demo data expects `amount_mismatch` here, and closing the order stops a second, corrected bill for the same goods from being Autopaid. The cost: a Rs 500 bill is also compared with a Rs 9,000 order if that is the only one open, and approving it closes that order. A later bill for it is then held, not paid.)**
- B) The same as A, but the order stays open after the owner approves the bill.
- C) Hold it as `no_order`, and name no order.
- D) Name the closest order only if it is within 25%, otherwise `no_order`. The 25% is my own number, not one from your documents.
- E) Other (please describe)

[Answer]: A

## Question 3. A bill was held because its amount could not be read. The owner uploads a clearer copy. What happens?

Today the copy has the same invoice number, so it is refused as a duplicate and deleted. I confirmed this in a test database. Once incomplete bills are kept, this will happen often.

- A) Read the clearer copy as a normal bill. A held record with no number, date or amount does not count as an earlier bill, unless the owner has approved it. The incomplete record stays until the owner rejects it. **(Recommended: a bad photo can then never block the real bill.)**
- B) Refuse the copy, as today. The owner must discard the incomplete record first.
- C) Fill the old record with the new reading, so that only one record remains. The first reading is lost.
- D) Read the copy, but always hold it, so that the owner compares the two.
- E) Other (please describe)

[Answer]: A

## Question 4. How many live Gemini calls may I make in this module?

Your answer sets the most I may make. I will make them only at the end of the code stage, after the offline tests pass, and I will send only invented bills. Automatic retries will be off for these calls, so one call means one request. `temperature` will be removed first, so the first call also tests that.

There is no `.env` file in this folder today, so no call can work yet. Before that step you would add your own key to `.env` yourself. Never paste it into the chat.

- A) Three: one English PDF, one Hindi bill and one Marathi bill. **(Recommended: the first proves success criterion 5, and the other two are the first evidence that Hindi and Marathi reading works. All 29 sample bills are in English.)**
- B) One: the English PDF only. Hindi and Marathi wait for Module 8.
- C) Four: the three in A, plus the same PDF again with `temperature` sent, to see if it is refused.
- D) None for now. Success criterion 5 stays open.
- E) Other (please describe)

[Answer]: A

---

# My assumptions

Tell me if any of these is wrong. Otherwise I will build on them.

**Reading**

1. **Confidence** is one number from 0 to 1 for the whole bill. If it is missing, is not a number, or is outside 0 to 1, it counts as 0. It is the AI's own estimate, so it can hold a bill but never proves that a reading is right.
2. **Free text** printed on the bill is saved in a new `notes` column, and the engine searches it for the warning words. It is not shown on pages, in replies or in logs, because it may contain an account number.
3. **Digits.** Devanagari digits become 0-9 in the invoice number, date and amount. Commas and the rupee sign are removed from amounts. A date in any form other than YYYY-MM-DD is not guessed; the bill is held.
4. **Account numbers are not converted**, because the prompt names only the three fields above. A bill that prints its account number in Devanagari digits is held by `PAY-006`.
5. **PDF.** The file is sent as a dictionary with `mime_type` and `data`. I checked offline that the installed library accepts this form.
6. **File types** outside JPG, PNG, WEBP and PDF are still refused, with no record.

**Matching**

7. **One matching function** looks at open orders from the same supplier, using the tolerance in the `shop` row. The closest total wins. If two totals are equally close, the nearest order date wins, then the lower order number.
8. **The date only breaks ties**, as the prompt says. A bill dated long before or after its order can still match. The order number printed on the bill is not used.
9. **A closed order** is one linked to an invoice that was Autopaid or approved by the owner. This is worked out from the invoices, so there is no second record to keep in step. If the only fitting order is closed, the bill is held by `PAY-003` with a new reason, `already_billed`.
10. **A suspended supplier** is found by name and held by `PAY-001` as `supplier_suspended`. The Suppliers page calls this status "Inactive". If an active and a suspended supplier share a name, the active one is used. The page cannot save a status until Module 6, so the tests set it in the test database.
11. **Payment history.** `data/payments.csv` gets invented payments for SUP001 to SUP006, all dated before the first sample order. SUP007 (Desai Beverages) and SUP008 (Mehta Supplies) stay new.

**Pages and stored data**

12. **A missing value** is shown as "Not read" on every page and in the CSV, Excel and PDF exports. A missing amount is left out of totals.
13. **Approving a bill with no amount is refused** (HTTP 400). Today it is marked as paid, the week's total becomes unknown, and every later bill is held.
14. **Older databases.** `invoices` gets two new columns, `confidence` and `notes`. If an existing database lacks them, the app first saves a copy of the file, then adds them. It changes no stored value. There is no `munimai.db` in this folder today.

**What changes for you after this module**

15. **A clean bill can be Autopaid for the first time.** Until Module 5 the upload still confirms the reading for the owner, as it does today. Autopaid only changes the status. The simulated payment record comes in Module 3, and no real money moves in any module.
