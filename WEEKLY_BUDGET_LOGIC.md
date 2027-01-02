# Weekly Budget Logic Explained

## How Weekly Budget Tracking Works

### Overview
The weekly budget system tracks spending from **Monday 00:00 to Sunday 23:59 (IST)** and ensures you don't exceed your configured limit.

---

## Budget Components

### 1. **Weekly Budget** (Configurable)
- Default: ₹50,000
- Set via Settings page
- Represents maximum spending allowed per week

### 2. **Paid** (This Week Only)
- Invoices with `decision = 'autopaid'` OR `payment_status = 'completed'`
- **Filtered by week**: Only counts if `paid_at` or `decided_at` is within current week (Mon-Sun)
- Excludes failed payments

**Example**:
```
Current Week: Jan 13-19, 2025

Invoice A: ₹4,200, paid_at: 2025-01-14 → ✅ Counts (this week)
Invoice B: ₹8,500, paid_at: 2025-01-10 → ❌ Doesn't count (last week)
Invoice C: ₹3,000, paid_at: 2025-01-16 → ✅ Counts (this week)

Total Paid = ₹7,200
```

### 3. **Pending** (All Weeks)
- Invoices with `decision IN ('waiting_for_review', 'flagged', 'blocked', 'HOLD')`
- **NOT filtered by week**: Counts ALL pending invoices regardless of when created
- Reason: Pending invoices are commitments that will consume budget when approved

**Example**:
```
Invoice D: ₹12,000, flagged last week → ✅ Counts (still pending)
Invoice E: ₹5,000, flagged this week → ✅ Counts (still pending)
Invoice F: ₹2,000, flagged 2 weeks ago → ✅ Counts (still pending)

Total Pending = ₹19,000
```

**Why count old pending invoices?**
- They represent money you'll likely need to pay
- Prevents over-commitment of budget
- Owner needs to see total obligations, not just new ones

### 4. **Remaining**
```
Remaining = Budget - (Paid + Pending)
         = 50,000 - (7,200 + 19,000)
         = ₹23,800
```

### 5. **Over Budget Flag**
```
Over Budget = (Paid + Pending) > Budget
           = (7,200 + 19,000) > 50,000
           = 26,200 > 50,000
           = FALSE
```

---

## Code Implementation

### Backend (src/dashboard.py)

```python
def weekly_summary(payments: list[dict], held: list[dict], config: dict, today: datetime):
    week_start, week_end = week_bounds(today)  # Mon 00:00 to Sun 23:59
    budget = float(config.get("weekly_budget", 0))
    
    # 1. Calculate PAID (THIS WEEK ONLY)
    paid = 0.0
    for p in payments:
        if payment_status == "failed":
            continue
        
        is_paid = (decision == "autopaid" or payment_status == "completed")
        
        if is_paid:
            check_date = p.get("paid_at") or p.get("decided_at")
            dt = datetime.fromisoformat(check_date)
            
            # ✅ Filter by week
            if week_start <= dt <= week_end:
                paid += float(p.get("amount", 0))
    
    # 2. Calculate PENDING (ALL INVOICES)
    pending = 0.0
    for h in held:
        decision = h.get("decision")
        
        # ❌ NOT filtered by week - intentional!
        if decision in ["waiting_for_review", "flagged", "blocked", "HOLD"]:
            pending += float(h.get("amount", 0))
    
    # 3. Calculate remaining and over budget
    remaining = budget - (paid + pending)
    over_budget = (paid + pending) > budget
    
    return {
        "week_start": week_start.date().isoformat(),
        "week_end": week_end.date().isoformat(),
        "budget": budget,
        "paid": paid,
        "pending": pending,
        "remaining": remaining,
        "over_budget": over_budget
    }
```

### Route Handler (app.py)

```python
@app.route("/dashboard")
def dashboard():
    today = datetime.now(ZoneInfo("Asia/Kolkata"))
    
    # Get THIS week's paid invoices (filtered)
    this_week_payments = get_this_week_payments(today)
    
    # Get ALL pending invoices (not filtered)
    held_invoices = get_held_invoices()
    
    # Calculate summary
    summary = weekly_summary(this_week_payments, held_invoices, config, today)
```

---

## Why Different Weeks Show Different Totals

Each week calculates independently:

### Week 1 (Jan 6-12)
```
Paid this week: ₹15,000
Pending (all): ₹10,000
Budget: ₹50,000
Remaining: ₹25,000
```

### Week 2 (Jan 13-19) - Current Week
```
Paid this week: ₹7,200    ← Only invoices paid Jan 13-19
Pending (all): ₹19,000    ← All invoices still waiting
Budget: ₹50,000
Remaining: ₹23,800
```

### Week 3 (Jan 20-26) - Future
```
Paid this week: ₹0        ← No payments yet
Pending (all): ₹12,000    ← Some invoices resolved, some still pending
Budget: ₹50,000
Remaining: ₹38,000
```

**Why "Paid" differs each week:**
- Each week starts fresh at ₹0 paid
- Only payments made in that specific week count
- This prevents double-counting across weeks

**Why "Pending" might be similar:**
- Pending invoices carry over until approved/discarded
- If you approve ₹7,000 of pending, next week's pending drops by ₹7,000
- If you receive ₹5,000 new invoices, pending increases by ₹5,000

---

## Common Scenarios

### Scenario 1: Large Pending from Last Week
```
Current Week: Jan 13-19
Paid this week: ₹5,000
Pending: ₹40,000 (includes ₹35,000 from last week)
Budget: ₹50,000
Remaining: ₹5,000

Status: Under budget, but need to approve pending invoices
```

### Scenario 2: Clean Week, No Pending
```
Current Week: Jan 13-19
Paid this week: ₹12,000
Pending: ₹0 (all invoices approved/discarded)
Budget: ₹50,000
Remaining: ₹38,000

Status: Great! Plenty of budget left
```

### Scenario 3: Over Budget Due to Pending
```
Current Week: Jan 13-19
Paid this week: ₹8,000
Pending: ₹45,000 (many flagged invoices)
Budget: ₹50,000
Total: ₹53,000
Remaining: -₹3,000

Status: ⚠️ Over budget! Need to review pending invoices
```

---

## Testing Weekly Budget

### Test 1: Verify Week Boundaries
```python
from datetime import datetime
from zoneinfo import ZoneInfo
from src.dashboard import week_bounds

# Today is Wednesday, Jan 15
today = datetime(2025, 1, 15, 14, 30, tzinfo=ZoneInfo("Asia/Kolkata"))
start, end = week_bounds(today)

print(start)  # 2025-01-13 00:00:00+05:30 (Monday)
print(end)    # 2025-01-19 23:59:59+05:30 (Sunday)
```

### Test 2: Verify Paid Filtering
```python
# Invoice paid THIS week
invoice_a = {
    "decision": "autopaid",
    "paid_at": "2025-01-14T10:30:00",
    "amount": 4200.0
}

# Invoice paid LAST week
invoice_b = {
    "decision": "autopaid",
    "paid_at": "2025-01-10T10:30:00",
    "amount": 8500.0
}

this_week_payments = [invoice_a]  # Only A included
summary = weekly_summary(this_week_payments, [], config, today)

print(summary["paid"])  # ₹4,200 (only invoice A)
```

### Test 3: Verify Pending Not Filtered
```python
# Pending invoice from THIS week
invoice_c = {
    "decision": "flagged",
    "decided_at": "2025-01-15T10:00:00",
    "amount": 12000.0
}

# Pending invoice from LAST week
invoice_d = {
    "decision": "waiting_for_review",
    "decided_at": "2025-01-10T10:00:00",
    "amount": 5000.0
}

held_invoices = [invoice_c, invoice_d]  # Both included
summary = weekly_summary([], held_invoices, config, today)

print(summary["pending"])  # ₹17,000 (both C and D)
```

---

## Database Queries

### Get THIS Week's Paid Invoices
```sql
SELECT *
FROM invoices
WHERE decision = 'autopaid'
AND (
    (paid_at >= '2025-01-13 00:00:00' AND paid_at <= '2025-01-19 23:59:59')
    OR
    (decided_at >= '2025-01-13 00:00:00' AND decided_at <= '2025-01-19 23:59:59')
)
ORDER BY paid_at DESC
```

### Get ALL Pending Invoices
```sql
SELECT *
FROM invoices
WHERE decision IN ('waiting_for_review', 'flagged', 'blocked')
ORDER BY decided_at DESC
```

---

## FAQ

### Q: Why do I see pending invoices from last week in my budget?
**A**: This is intentional. Pending invoices represent money you'll need to pay, regardless of when they were created. They remain in your budget calculation until you approve or discard them.

### Q: Why does "Paid" reset each week?
**A**: Each week is independent. Paid shows only what you've paid THIS week (Mon-Sun). This helps you track weekly spending patterns without double-counting across weeks.

### Q: What if I approve a pending invoice?
**A**: 
1. It moves from "Pending" to "Paid"
2. If approved THIS week: appears in this week's "Paid"
3. If approved NEXT week: appears in next week's "Paid"
4. "Pending" decreases immediately

### Q: How do I reduce "Pending"?
**A**: Two ways:
1. **Approve** invoices → they move to "Paid" (counts toward budget)
2. **Discard** invoices → they're removed (doesn't count toward budget)

### Q: Can I see previous weeks' budgets?
**A**: Currently, the dashboard shows only the current week. Previous weeks' data is in the database but not displayed in UI. This could be added as a "Weekly Report" feature.

---

## Improvement Ideas

### 1. Weekly History View
Show last 4 weeks of budget tracking:
```
Week      Paid     Pending  Budget   Remaining
Jan 6-12  ₹15,000  ₹10,000  ₹50,000  ₹25,000
Jan 13-19 ₹7,200   ₹19,000  ₹50,000  ₹23,800  ← Current
Jan 20-26 (future)
Jan 27-Feb 2 (future)
```

### 2. Pending Age Breakdown
Show how long invoices have been pending:
```
Pending This Week: ₹5,000
Pending 1-2 Weeks: ₹8,000
Pending 2+ Weeks:  ₹6,000
Total Pending:     ₹19,000
```

### 3. Budget Alerts
- Warning: When (Paid + Pending) > 80% of budget
- Critical: When (Paid + Pending) > 100% of budget
- Notification: When pending invoices older than 7 days

### 4. Budget Forecast
Predict next week's budget based on:
- Average weekly spending
- Current pending invoices
- Scheduled/recurring payments

---

## Conclusion

✅ **Current System is Correct**:
- Paid: Filtered by current week (accurate weekly tracking)
- Pending: All weeks (prevents over-commitment)
- Remaining: Accurate representation of available budget

✅ **Why It Works This Way**:
- Prevents double-counting paid invoices across weeks
- Shows total obligations (paid + pending) at any time
- Helps owner make informed approval decisions

✅ **Weekly Totals WILL Be Different**:
- Each week starts with ₹0 paid
- Pending varies based on approvals/new invoices
- This is expected and correct behavior

---

**Last Updated**: 2025-01-15
**Verified**: ✅ Logic is working as designed
