# Module 4: decide_payment() - Interview Questions

Before we build Module 4, let me ask you some questions to understand your preferences:

---

## Question 1: Function Purity
Should `decide_payment()` be a pure function?

**A) Pure function (recommended)** ✅
- Takes all data as parameters
- No file I/O, no database, no clock
- Returns decision object
- Easy to test, predictable

**B) Function that reads database**
- Queries database for orders, suppliers
- Harder to test
- Side effects

**C) Function that reads files**
- Loads config from files
- Not deterministic
- Difficult to test

**Your choice:** A / B / C

---

## Question 2: Return Format
What should `decide_payment()` return?

**A) Decision dict with checks (recommended)** ✅
```python
{
    "decision": "pay" | "hold" | "block",
    "decided_by": "PAY-002" | "AUTO-001" | etc,
    "reason": "duplicate" | "bank_changed" | None,
    "checks": [
        {"rule": "PAY-002", "passed": False, "reason": "duplicate"},
        {"rule": "PAY-006", "passed": True},
        ...
    ]
}
```

**B) Simple string**
- Just "pay", "hold", or "block"
- No detail on why
- Hard to debug

**C) Tuple**
- `(decision, reason)`
- Less structured
- No check details

**Your choice:** A / B / C

---

## Question 3: Priority Order
In what order should rules be checked?

**A) As specified in plan (recommended)** ✅
1. PAY-002 (duplicates) → block
2. PAY-006 (bank changed) → hold
3. PAY-003 (order match) → hold
4. PAY-004 (budget) → hold
5. AUTO-001 (auto-pay eligibility) → hold
6. All pass → pay

**B) Most restrictive first**
- Budget, then duplicates
- Different from spec
- Confusing

**C) Fastest checks first**
- Optimize for speed
- Not following business logic
- Wrong priority

**Your choice:** A / B / C

---

## Question 4: Duplicate Detection
How should duplicates be detected?

**A) Two patterns (recommended)** ✅
- Pattern 1: Same supplier + invoice_no (normalized)
- Pattern 2: Same supplier + amount + date
- Case and spaces ignored

**B) Only invoice number**
- Misses amount+date duplicates
- Too narrow

**C) Fuzzy matching**
- Complex
- False positives
- Overkill

**Your choice:** A / B / C

---

## Question 5: Tolerance Matching
How should order amount matching work?

**A) 1% OR ₹50, whichever is greater (recommended)** ✅
- Flexible for small and large amounts
- ₹1000 invoice: tolerance = ₹50 (5%)
- ₹10,000 invoice: tolerance = ₹100 (1%)

**B) Fixed percentage only**
- 1% for all amounts
- ₹100 invoice: only ₹1 tolerance
- Too strict for small amounts

**C) Fixed rupee amount only**
- ₹50 for all amounts
- ₹100,000 invoice: 0.05% tolerance
- Too loose for large amounts

**Your choice:** A / B / C

---

## Question 6: Bank Details Comparison
How should bank details be checked?

**A) Account + IFSC + UPI all must match (recommended)** ✅
- All three fields checked
- If any differs → hold
- UPI can be None (optional)

**B) Account only**
- Misses IFSC changes
- Not secure enough

**C) Account + IFSC only**
- Ignores UPI changes
- Incomplete

**Your choice:** A / B / C

---

## Question 7: Weekly Budget Calculation
How should weekly spending be calculated?

**A) Paid + current invoice (recommended)** ✅
- Only count actually paid invoices
- Add current invoice to check
- Held invoices don't count toward spent

**B) Paid + pending + current**
- Counts held invoices
- Too restrictive
- Prevents legitimate payments

**C) Only paid invoices**
- Doesn't include current
- Wrong calculation

**Your choice:** A / B / C

---

## Question 8: Auto-Pay Eligibility
What conditions for auto-pay?

**A) All 4 conditions (recommended)** ✅
- Amount ≤ auto-pay limit
- Supplier paid before (not new)
- No suspicious text (order-like patterns)
- Confidence ≥ threshold

**B) Only amount limit**
- Too permissive
- Risky

**C) Amount + supplier history**
- Misses suspicious text
- Incomplete

**Your choice:** A / B / C

---

## Question 9: Fail-Safe Behavior
What if data is missing or invalid?

**A) Hold (never pay) (recommended)** ✅
- Bad date → hold
- Missing field → hold
- Invalid amount → hold
- Safe default

**B) Block**
- Too harsh
- Prevents legitimate payments

**C) Raise exception**
- Crashes system
- Poor UX

**Your choice:** A / B / C

---

## Question 10: Testing Strategy
How should we test boundaries?

**A) Exact boundary + 1 paisa over (recommended)** ✅
- Tolerance exactly at → pass
- Tolerance + ₹0.01 → fail
- Budget exactly at → pass
- Budget + ₹0.01 → fail
- Limit exactly at → pass
- Limit + ₹0.01 → fail

**B) Rough ranges**
- Not precise
- Miss edge cases

**C) Only happy path**
- No boundary testing
- Incomplete

**Your choice:** A / B / C

---

## My Recommendations Summary

If you're unsure, I recommend:
- **A** for all questions

This gives you:
- ✅ Pure function (easy to test, deterministic)
- ✅ Detailed return format (checks array shows all rules)
- ✅ Correct priority order (duplicates first, auto-pay last)
- ✅ Two duplicate patterns (invoice_no OR amount+date)
- ✅ Flexible tolerance (1% OR ₹50)
- ✅ Complete bank checking (account + IFSC + UPI)
- ✅ Correct budget calculation (paid + current)
- ✅ All 4 auto-pay conditions
- ✅ Safe fail-safe (hold on errors)
- ✅ Precise boundary testing

**Key principle:** Fail safe. Hold when uncertain. Block only on facts (duplicates).

---

**Please reply with your choices (e.g., "use all recommended" or "1A, 2B, 3A, ...")** and I'll start building Module 4!
