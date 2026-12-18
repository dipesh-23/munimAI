# Module 6: Dashboard & Weekly Summary - Interview Questions

## Context
Module 6 builds the dashboard showing weekly budget, payment history, pending approvals, and a plain-language log. We need two pure functions: `weekly_summary()` for budget tracking and `log_line()` for formatting audit records.

## Questions

### 1. Week Boundaries
How should we define the weekly budget period?

**Option A (Recommended):** Monday 00:00:00 to Sunday 23:59:59 IST
- Standard business week
- Clear start/end for budget reset
- Matches accounting practices

**Option B:** Sunday to Saturday
- Some businesses prefer this
- Less intuitive for shop owners

**Option C:** Rolling 7 days from today
- More flexible
- Harder to explain to owner
- Budget "moves" daily

### 2. Weekly Summary Data Structure
What should `weekly_summary()` return?

**Option A (Recommended):** Dict with all budget info
```python
{
    "week_start": "2025-01-13",  # Monday
    "week_end": "2025-01-19",    # Sunday
    "budget": 10000.0,
    "paid": 6500.0,
    "pending": 2000.0,           # Held invoices awaiting approval
    "remaining": 1500.0,         # budget - (paid + pending)
    "over_budget": False
}
```

**Option B:** Just numbers (no dates)
- Simpler but less context
- UI has to calculate dates separately

**Option C:** Include list of payments
- More complete but couples data/presentation
- Not a pure summary

### 3. What Counts as "Spent"?
Which invoices should count against the weekly budget?

**Option A (Recommended):** `paid + pending` (held invoices)
- Prevents over-commitment
- Owner can't approve more than budget allows
- Conservative approach

**Option B:** Only `paid`
- More flexible
- Risk of over-spending if many approvals at once

**Option C:** `paid + pending + blocked`
- Too conservative
- Blocked invoices shouldn't lock budget

### 4. Payment Status for Budget
Which payment statuses count as "paid"?

**Option A (Recommended):** Only `decision = 'PAY'` and `payment_status = 'paid'`
- Clear definition
- Excludes failures, refunds, etc.

**Option B:** All non-blocked payments
- Too broad
- Includes failed payments

**Option C:** Everything except blocked
- Confusing
- Held items shouldn't count as paid

### 5. Held Invoices as "Pending"
How to count held invoices?

**Option A (Recommended):** `decision = 'HOLD'` counts as pending
- Shows committed amount awaiting approval
- Prevents over-approval

**Option B:** Don't count held items
- Risk of approving too many at once
- Could exceed budget

**Option C:** Count only after approval
- Too late to prevent over-budget

### 6. Log Line Format
What should `log_line()` generate?

**Option A (Recommended):** One sentence with key facts
```
"Paid ₹4,200 to Sharma Traders for invoice INV-102: matched order PO-17, bank details verified."
"Held ₹5,000 from ABC Traders for invoice ABC-123: amount exceeds auto-pay limit."
"Blocked ₹3,500 from XYZ Corp for invoice XYZ-999: duplicate payment detected."
```

**Option B:** Structured format (table-like)
```
INV-102 | Sharma Traders | ₹4,200 | PAID | matched order
```
- Less readable
- Harder for owner to scan

**Option C:** Very detailed
```
"On 2025-01-15 at 10:30 AM, paid Rs. 4,200.00 to Sharma Traders (supplier ID SUP-003) for invoice INV-102 dated 2025-01-10, which matched purchase order PO-17, with bank account XXXXXX1234 verified against supplier master, decision made by AUTO-001 rule."
```
- Too verbose
- Hard to read

### 7. Indian Number Formatting
How to format currency amounts?

**Option A (Recommended):** Indian grouping (lakhs/crores)
```
1,000       -> ₹1,000
10,000      -> ₹10,000
1,00,000    -> ₹1,00,000  (1 lakh)
10,00,000   -> ₹10,00,000 (10 lakhs)
1,00,00,000 -> ₹1,00,00,000 (1 crore)
```

**Option B:** Western grouping (thousands)
```
1,000
10,000
100,000
1,000,000
10,000,000
```
- Not standard in India
- Less familiar to owner

**Option C:** No grouping
```
1000
10000
100000
```
- Hard to read large amounts

### 8. Log Line Details
What details to include in log line?

**Option A (Recommended):** Decision + key reason
- Paid: supplier, amount, invoice_no, why it passed (order match, bank verified)
- Held: supplier, amount, invoice_no, why held (over limit, bank changed, etc.)
- Blocked: supplier, amount, invoice_no, why blocked (duplicate)

**Option B:** Minimal (just decision)
```
"Paid ₹4,200 to Sharma Traders."
```
- Too brief
- No context for audit

**Option C:** Include all checks
```
"Paid ₹4,200 to Sharma Traders: not duplicate ✓, bank verified ✓, order matched ✓, within budget ✓, below limit ✓"
```
- Too verbose
- Noise for successful payments

### 9. Timezone Handling
How to handle timestamps for week boundaries?

**Option A (Recommended):** Always use IST (Indian Standard Time)
- Shop operates in India
- Clear, consistent
- Use `datetime.now(ZoneInfo("Asia/Kolkata"))`

**Option B:** UTC everywhere, convert for display
- More complex
- Unnecessary for single-timezone shop

**Option C:** Local system time
- Breaks if server in different timezone
- Not reliable

### 10. Dashboard Data Sources
Where should dashboard data come from?

**Option A (Recommended):** Pure functions that query database
```python
def get_dashboard_data(user_email, today):
    payments = query_payments_this_week(today)
    held = query_held_invoices()
    config = query_shop_config()
    summary = weekly_summary(payments, held, config, today)
    log_lines = [log_line(p) for p in recent_payments()]
    return {"summary": summary, "log": log_lines, ...}
```

**Option B:** Pre-computed dashboard table
- Requires background job
- More complex
- Overkill for one shop

**Option C:** Mix of live queries and cached data
- Complexity without benefit
- Hard to test

---

## Summary of Recommendations

1. **Week:** Monday 00:00 to Sunday 23:59 IST
2. **Summary:** Dict with week dates, budget, paid, pending, remaining, over_budget
3. **Spent:** `paid + pending` (held invoices count)
4. **Paid status:** `decision='PAY'` and `payment_status='paid'`
5. **Pending:** `decision='HOLD'`
6. **Log format:** One readable sentence with key facts
7. **Numbers:** Indian grouping (₹1,24,500)
8. **Details:** Decision + main reason (not all checks)
9. **Timezone:** IST always
10. **Data:** Pure functions querying database

---

**Please confirm:** Should I proceed with all recommended options (A) for Module 6?
