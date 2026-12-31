# Gupta General Stores: Payment Policy

This is the policy that the app really follows. The AI only reads a bill. Seven fixed checks in
Python decide, and the owner approves the exceptions. All payments are test payments.

All seven checks always run, and every result is saved. A bill is Autopaid only if all seven pass.
Otherwise the first failed check in this order decides:

1. FAIL_SAFE: hold
2. PAY-002: block, or hold if you rejected the same bill before
3. PAY-001: hold
4. PAY-006: hold
5. PAY-003: hold
6. PAY-004: hold
7. AUTO-001: hold

"Hold" means that the bill waits for the owner, who approves or rejects it with the password.
A blocked bill can never be approved.

---

## PAY-001: Verify Supplier

**Rule:** The supplier on the bill must be in the supplier list and must be active.

**How:** The name on the bill must be the same as a name in the list. Capitals do not matter.

**If it fails:** The bill is held. The reason is `unknown_supplier` if the name is not in the list, or `supplier_suspended` if the supplier is not active.

**Why:** Money must never go to somebody the shop does not know.

---

## PAY-002: Check for Duplicates

**Rule:** The same bill is never paid twice.

**How:** The bill is compared with every payment and every other bill of the same supplier. It is the same bill if the invoice number is the same, or if the date and the amount are both the same. Capitals, spaces, hyphens and slashes in the number do not matter, so KG/2024/0892 and kg-2024-0892 are one bill.

**If it fails:** The bill is blocked with the reason `duplicate`. If the earlier bill was rejected by the owner, the new one is held with the reason `rejected_before`.

**Why:** An edited copy of a bill is a common way to be paid twice.

---

## PAY-003: Match Against Purchase Order

**Rule:** The bill must match a purchase order of the same supplier that has not been billed yet.

**How:** The app takes the order with the closest total. The amount may differ by {TOLERANCE_PCT}% of the order or by Rs {TOLERANCE_ABS}, whichever is larger. One accepted bill closes its order.

**If it fails:** The bill is held. The reason is `no_order` if there is no open order, `amount_mismatch` if the amount differs by too much, or `already_billed` if another bill was already accepted for this order.

**Why:** The shop pays only for goods that it ordered, at the price that it agreed.

---

## PAY-004: Weekly Budget Limit

**Rule:** All payments and all waiting bills of one week, plus this bill, must stay within Rs {WEEKLY_BUDGET}.

**How:** A week starts on Monday at 00:00 and ends on Sunday at 23:59, India time. Waiting bills count too, so that they cannot overspend the week later.

**If it fails:** The bill is held with the reason `over_budget`.

**Why:** The shop must not run out of money in the middle of a week.

---

## PAY-006: Bank Details Must Match

**Rule:** The account number, the IFSC and the UPI ID on the bill must be the same as the ones on file.

**How:** All three are compared exactly. A detail that is missing on one side counts as a difference.

**If it fails:** The bill is held with the reason `bank_changed`. A note on the bill such as "our bank details have changed" changes nothing. Only the owner can change bank details, on the Suppliers page, with the password. Call the supplier on a number you already know before you do that.

**Why:** Changed bank details are the most common trick in invoice fraud.

---

## AUTO-001: Auto-Pay Eligibility

**Rule:** Only a small, clear bill from a supplier who was paid before is paid without the owner.

**How:** All of these must be true:
- The amount is not over Rs {AUTOPAY_LIMIT}.
- The supplier was paid before.
- The bill does not contain the words "urgent", "pre-approved" or "skip checks".
- The AI was at least {CONFIDENCE}% sure about its reading.

**If it fails:** The bill is held. The reasons are `over_limit`, `new_supplier`, `suspicious_text` and `low_confidence`.

**Why:** Routine bills save time. Everything unusual gets a look from the owner.

---

## FAIL_SAFE: When In Doubt, Hold

**Rule:** If something needed is missing or impossible, the bill is held and never paid.

**How:** The invoice number, the date and the amount must be readable. The amount must be above zero, and the date must not be in the future. The shop settings must be usable.

**If it fails:** The reasons are `missing_data`, `invalid_amount`, `invalid_date`, `future_date` and `invalid_setting`. A later check that could not be finished says `not_checked`.

**After the checks:** If a test payment does not go through, the bill is held with the reason `payment_failed`. If the gateway already paid another amount for the same bill, the reason is `payment_mismatch`, and the bill cannot be approved.

**Why:** A missing fact is never a reason to pay.
