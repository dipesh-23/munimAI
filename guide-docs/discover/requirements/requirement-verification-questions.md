# Module 3 requirements: questions

Write a letter after each `[Answer]:`. If you choose E, describe what you want. There are four questions. The prompt, your five points and your earlier answers settle the rest.

Three words used below:

- **Hold** means the bill waits for the owner, who can approve or reject it.
- **Blocked** means the bill is a duplicate. It stays visible, and nobody can approve it.
- The **payment key** is a short text that names one bill. The database and the mock gateway refuse the same key twice, so a bill cannot be paid twice.

## Question 1. A bill has no readable invoice number, and the owner approves it. What is its payment key, and how is a copy noticed? (your point 3)

A normal key is the supplier plus the cleaned-up number. Here there is no number. Today such a bill can be approved, even when its date is missing too.

- A) The key is the supplier, the date and the amount. A later bill with the same three is a duplicate, whether or not it has a number. If the date is missing too, approval is refused (HTTP 400), because nothing is left that would show a copy. **(Recommended: it uses the second duplicate rule in your prompt, so there is no extra rule to learn. The cost: two real bills with no number, for the same amount on the same day, count as one. The second is Blocked.)**
- B) Refuse to approve a bill with no number, until the owner can type it in (Module 5). Until then, such a bill can only be rejected.
- C) The key is the purchase order. A bill with no order cannot be approved.
- D) The key is our own record number. The same record is never paid twice, but a copy of the bill gets a new record, so it could be paid again.
- E) Other (please describe)

[Answer]: A

## Question 2. The owner rejected a bill, and it is uploaded again. What happens?

The prompt says this must be noticed. It does not say what follows. An unreadable record that was rejected does not count here, because your Module 2 answer 3A lets a clearer copy through.

- A) Hold it with the reason `rejected_before`, and show when it was rejected. It is never Autopaid. The owner can approve it with the password. **(Recommended: the owner may have rejected it by mistake, or the supplier may have been right. The cost: a bad bill that is sent again comes back to the owner's list each time.)**
- B) Block it, like a duplicate. A wrong click on Reject can then never be put right.
- C) Treat it as a new bill, with a note. It could be Autopaid.
- D) Refuse the upload and keep no record.
- E) Other (please describe)

[Answer]: A

## Question 3. Which held bills count towards this week's budget?

In Module 1 you decided that held bills count, so that they cannot overspend the week. `SPEC.md` says "paid + pending this week", which can be read in two ways for a bill that has waited since last week. Today the Dashboard counts every held bill, and the engine counts none.

- A) Every bill that is waiting for the owner, whatever week it was uploaded in. **(Recommended: approving an old bill spends this week's money, so the money must still be there. The cost: a forgotten or wrong bill uses up budget until the owner approves or rejects it. One held bill of Rs 55,000 would stop Autopay for anything above Rs 5,000.)**
- B) Only bills uploaded this week. An old bill stops counting on Monday, so approving it later can overspend the week.
- C) Only bills whose own invoice date is in this week.
- D) Only bills that the owner could approve as they are: the supplier is on file and the order is still open.
- E) Other (please describe)

In every option, Blocked and Rejected bills do not count, a bill is not counted against itself, and a missing amount is left out.

[Answer]: D

**Added by your message of 2026-12-30T23:59:57Z:** a waiting bill counts unless approving it would be refused. The approval route and the total use the same check. A bill with no matching order still counts if it can be approved.

## Question 4. The test payment fails. What happens to the bill?

Success criterion 4 says that a forced failure gives no payment row, no `TEST-` ID and no audit entry. The principle of the project says that every important action is logged.

- A) The bill is held with the reason `payment_failed`, and its order stays open. If the owner approves it later, the payment is tried again. There is no payment row, no ID and no entry that says "paid", but one audit entry says that the payment failed. **(Recommended: nothing is lost, and the Audit page explains why the bill waits. I read "audit entry" in the criterion as the entry for a payment.)**
- B) The same as A, but with no audit entry at all about the failure.
- C) Try three more times by itself, then hold the bill as in A.
- D) Undo everything, including the record of the bill, and show an error.
- E) Other (please describe)

If the failure happens while the owner is approving, the bill simply stays held, with an error message.

[Answer]: A

**Added by your message of 2026-12-30T23:59:57Z:** the opposite case is covered too, a payment that succeeds and is then not saved. `requirements.md` explains it under "Paid, but not saved".

---

# My assumptions

You confirmed all 24 in your message of 2026-12-30T23:59:57Z, with three additions. Your message of 2026-12-31T00:08:14Z settled four more points. `requirements.md` contains all of them, and it counts where it differs from the list below: number 21 (some older bills get no payment row).

**What an audit row may contain (your point 1)**

1. **Only listed fields.** One function writes audit rows. It accepts the time, the event, who did it, our own record numbers, the supplier and order numbers, amounts, fixed reason codes and the `TEST-` ID. Any other field is an error, so free text cannot slip in.
2. **Text from the bill.** The free text and the printed supplier name are never saved in an audit row. The invoice number is saved, but anything in it that looks like a bank account or UPI ID is masked first.
3. **Bank details** are masked in one shared function: account number, IFSC and UPI ID. Module 4 will use the same function for pages and exports. Today's UPI mask has a fault: an ID without `@` is shown in full.
4. **Failed login.** The typed e-mail is saved only if it belongs to a user. People sometimes type a password there by mistake.
5. **The test** does every action once with marked values for the account, UPI ID, password and free text, then searches every audit row for them.

**The audit trail**

6. **Together or not at all.** A change and its audit entry are saved in one transaction (a group of steps that either all happen or none do).
7. **A wrong password** when approving, rejecting, changing a supplier or opening bank details is logged too.
8. **Old entries** in `invoice_audit_log` and `supplier_changes` are copied into the new table, masked. The old tables stay, but nothing writes to them any more.
9. **"One audit entry" for an Autopaid bill** means one entry that says it was decided and paid, with its `TEST-` ID. The upload and the reading have their own entries.

**Duplicates**

10. **The same supplier, amount and date is a duplicate even if the numbers differ.** The prompt, `SPEC.md` and the demo data agree on this, because an edited number is a known trick. The cost: if the dairy sends two real bills of Rs 2,500 on one day, the second is Blocked and cannot be paid in the app.
11. **A copy of a bill that is still held** is Blocked too. If the first one is rejected later, the copy stays Blocked, and the bill must be uploaded again.
12. **Unknown suppliers** are compared by the cleaned-up name on the bill.
13. **The engine still decides.** It gets the earlier bills as one more input and stays free of any database or clock. `tests/test_module1.py` does not change.
14. **An upload that is a duplicate** answers normally, with the decision `blocked`. Today it answers HTTP 400. The file is kept too.
15. **The duplicate log** (your point 5) is saved together with the Blocked record, so it can no longer fail without anyone noticing. It also accepts an unknown supplier.

**Two requests at the same moment (your point 4)**

16. **Three database rules:** one accepted or waiting bill per supplier and number, one per supplier, date and amount, and one accepted bill per order. Your Module 2 rule stays: an incomplete held record does not count.
17. **The one that comes second** is Blocked if it is the same bill. If it is another bill for the same order, it is held as `already_billed`. A second approval is refused with a plain message.

**Payment, week and database**

18. **Approving a bill also makes a test payment,** in the same way as Autopaid. The gateway gets the supplier number as the payee, never the bank details.
19. **What was paid this week** is read only from payment rows (your point 2). An approved bill moves from "held" to "paid", so it counts once. The Dashboard, the exports and the engine use the same number.
20. **Times** stay saved in UTC. One function changes them to India time before anything is compared. The Audit page shows India time.
21. **An older `munimai.db`** is copied before it is changed. Each accepted invoice without a payment row gets one. If two accepted invoices break a new rule, the app stops, names them and changes nothing. There is no `munimai.db` in this folder today.
22. **Foreign keys** (the rule that an order must belong to a real supplier) are switched on. I tried this on a copy: all 454 tests still pass. An order for an unknown supplier then gets HTTP 400.
23. **Rejected bills** stay visible in the "All" list, marked as rejected. Their own tab comes in Module 5. A Blocked bill cannot be approved or rejected.

**What changes for you after this module**

24. **A new supplier becomes a known one** after the first bill you approve, because a payment now exists. The next clean bill from that supplier can be Autopaid.

# Conflicts between documents

1. `guide-docs/audit-report.md` (item 6) says that a bill for the same amount on the next day must be held. The prompt says it is not a duplicate. I follow the prompt: it goes through the normal checks and can be Autopaid.
2. An approved Module 2 test, `test_a_copy_is_refused_if_the_incomplete_bill_was_accepted`, expects that no record of the copy is kept. The prompt for Module 3 says that a duplicate stays as a Blocked record. This test and `test_a_copy_of_a_complete_held_bill_is_still_refused` will need new expected results. I will name both in the execution plan, so that you can approve that change.
