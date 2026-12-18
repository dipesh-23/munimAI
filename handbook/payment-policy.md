# Gupta General Stores: Payment Policy

This document defines the payment approval rules for supplier invoices.

---

## PAY-001: Verify Supplier

**Rule:** Every invoice must be from a supplier in our approved supplier master list.

**Check:** Match the supplier name on the invoice against the `suppliers` table. If the supplier is not found or is marked as suspended, hold the payment for owner review.

**Why:** Prevents payments to unknown or fraudulent suppliers.

---

## PAY-002: Check for Duplicates

**Rule:** Never pay the same invoice twice.

**Check:** Compare the invoice against previous payments using:
- Same supplier + same invoice number, OR
- Same supplier + same amount + same invoice date

Comparison should ignore case and extra spaces.

**Action:** If a duplicate is found, **block** the payment immediately. Do not hold for review—duplicates are always rejected.

**Why:** Prevents double-payment fraud and accounting errors.

---

## PAY-003: Match Against Purchase Order

**Rule:** The invoice must match a purchase order we issued.

**Check:**
- Find an order for the same supplier
- The invoice total must be within tolerance of the order total
- Tolerance: 1% or ₹50, whichever is greater

**Action:** If no matching order exists, or if the amount is outside tolerance, **hold** for owner review.

**Why:** Ensures we only pay for goods we actually ordered. Protects against overbilling and unauthorized purchases.

---

## PAY-004: Weekly Budget Limit

**Rule:** Total payments in a week (Monday 00:00 to Sunday 23:59 IST) must not exceed ₹{WEEKLY_BUDGET}.

**Check:** Sum of all paid and pending invoices this week + current invoice ≤ ₹{WEEKLY_BUDGET}.

**Action:** If this payment would exceed the weekly budget, **hold** it for owner review.

**Why:** Cash flow management. Prevents the shop from running out of money mid-week.

---

## AUTO-001: Auto-Pay Eligibility

**Rule:** Small, trusted invoices can be paid automatically without owner approval.

**Conditions (all must be true):**
1. Invoice amount ≤ ₹{AUTOPAY_LIMIT} (auto-pay limit)
2. Supplier has been paid before (not a new supplier)
3. No suspicious keywords in invoice text ("urgent", "pre-approved", "skip checks")
4. Extraction confidence ≥ 80%
5. All other rules (PAY-001 through PAY-004) pass

**Action:** If all conditions pass, pay automatically. Otherwise, **hold** for owner review.

**Why:** Speeds up routine small payments. Owner only reviews exceptions.

---

## Priority Order

Rules are checked in this order (first failure wins):

1. **PAY-002** (duplicates) → block
2. **PAY-001** (supplier verification) → hold
3. **PAY-003** (order matching) → hold
4. **PAY-004** (budget) → hold
5. **AUTO-001** (auto-pay eligibility) → hold or pay

If all checks pass and AUTO-001 conditions are met, the invoice is paid automatically. Otherwise, it's held for the owner.

---

## Fail-Safe

If any field is missing, unreadable, or invalid (e.g., negative amount, future invoice date), the system must **hold** the payment, never pay it. When in doubt, escalate to the owner.

---

**Last updated:** January 2024
