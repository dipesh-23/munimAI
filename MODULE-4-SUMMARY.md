# Module 4 Complete ✅

## What was delivered

**`decide_payment()` - Pure payment decision function** with priority rules:
- ✅ Pure function (no I/O, no database, no clock)
- ✅ 6-step priority: Duplicates→Bank→Order→Budget→AutoPay→Pay
- ✅ Detailed return format with checks array
- ✅ Fail-safe: Hold on errors, block only on facts
- ✅ **87/87 tests passing** (22 new decide_payment tests)

---

## Live demonstration

### ✅ Clean Invoice (All Checks Pass → Pay)
```python
result = decide_payment(
    invoice={...amount: 1000, confidence: 0.95...},
    supplier={...account: "1234567890"...},
    order={"total": 1000},
    earlier_payments=[{"supplier_id": "SUP-001", ...}],
    week_spent=2000,
    config={"weekly_budget": 10000, "auto_pay_limit": 5000},
    today="2024-12-15"
)

Result:
{
    "decision": "pay",
    "decided_by": "AUTO-001",
    "reason": None,
    "checks": [
        {"rule": "PAY-002", "passed": True},
        {"rule": "PAY-006", "passed": True},
        {"rule": "PAY-003", "passed": True},
        {"rule": "PAY-004", "passed": True},
        {"rule": "AUTO-001", "passed": True}
    ]
}
```

### ❌ Duplicate Invoice (Blocked)
```python
result = decide_payment(
    invoice={...invoice_no: "INV-099"...},  # Same as earlier
    ...
)

Result:
{
    "decision": "block",
    "decided_by": "PAY-002",
    "reason": "duplicate",
    "checks": [
        {"rule": "PAY-002", "passed": False, "reason": "duplicate"}
    ]
}
```

### ⏸️ Bank Changed (Held)
```python
result = decide_payment(
    invoice={...account_no: "9999999999"...},  # Different from supplier master
    supplier={...account_no: "1234567890"...},
    ...
)

Result:
{
    "decision": "hold",
    "decided_by": "PAY-006",
    "reason": "bank_changed",
    "checks": [
        {"rule": "PAY-002", "passed": True},
        {"rule": "PAY-006", "passed": False, "reason": "bank_changed"}
    ]
}
```

---

## Priority Rules (Checked in Order)

| Order | Rule | Check | Fail → Decision |
|-------|------|-------|-----------------|
| 1 | PAY-002 | No duplicate (invoice_no OR amount+date) | **BLOCK** |
| 2 | PAY-006 | Bank details match (account + IFSC + UPI) | **HOLD** |
| 3 | PAY-003 | Order exists, amount within tolerance | **HOLD** |
| 4 | PAY-004 | Within weekly budget | **HOLD** |
| 5 | AUTO-001 | Auto-pay eligible (4 conditions) | **HOLD** |
| 6 | All pass | - | **PAY** |

**Key principle: Block only on facts (duplicates). Hold when uncertain.**

---

## Key Features

### 1. Pure Function
```python
def decide_payment(
    invoice: dict,
    supplier: dict,
    order: dict | None,
    earlier_payments: list,
    week_spent: float,
    config: dict,
    today: str
) -> dict
```
- No file I/O
- No database access
- No `datetime.now()` - takes `today` as parameter
- Deterministic - same inputs = same output
- Easy to test

### 2. Duplicate Detection (Two Patterns)
```python
# Pattern 1: Same supplier + invoice_no (normalized)
"INV 099" == "inv-099"  # ✅ Match (spaces and hyphens removed)

# Pattern 2: Same supplier + amount + date
(SUP-001, ₹1000, 2024-12-15) == (SUP-001, ₹1000, 2024-12-15)  # ✅ Duplicate
```

### 3. Flexible Tolerance
```python
tolerance = max(amount * 0.01, 50.0)

# Small amounts: ₹50 wins
₹1,000 invoice: tolerance = max(₹10, ₹50) = ₹50 (5%)

# Large amounts: 1% wins
₹10,000 invoice: tolerance = max(₹100, ₹50) = ₹100 (1%)
```

### 4. Complete Bank Verification
```python
# All 3 must match:
- account_no
- ifsc
- upi_id (can both be None)

# If ANY differs → HOLD (bank_changed)
```

### 5. Auto-Pay Eligibility (4 Conditions)
```python
1. Amount ≤ auto_pay_limit
2. Supplier paid before (not new)
3. No suspicious text (PO-, Order, Purchase)
4. Confidence ≥ threshold

# ALL 4 must pass → PAY
# If ANY fails → HOLD
```

---

## Boundary Testing

All tests use **exact boundaries + ₹0.01** precision:

| Test | Boundary | Pass | Fail |
|------|----------|------|------|
| Tolerance | ₹1000 invoice, ₹1050 order | ₹50 diff ✅ | ₹50.01 diff ❌ |
| Budget | Week spent ₹9000, budget ₹10000 | +₹1000 ✅ | +₹1000.01 ❌ |
| Auto-pay limit | Limit ₹5000 | ₹5000 ✅ | ₹5000.01 ❌ |

**Precision: One paisa (₹0.01)**

---

## Test Coverage (22 Tests)

### Helper Functions (2 tests)
- Normalize string (spaces, hyphens, case)
- Calculate tolerance (1% OR ₹50)

### PAY-002: Duplicates (4 tests)
- Same invoice number
- Normalized invoice number (space/hyphen/case)
- Same amount + date
- Different supplier (not duplicate)

### PAY-006: Bank Details (3 tests)
- Account changed
- IFSC changed
- UPI changed

### PAY-003: Order Matching (4 tests)
- No order
- Amount within tolerance
- Amount exactly at tolerance
- Amount one paisa over tolerance

### PAY-004: Budget (3 tests)
- Within budget
- Exactly at budget
- One paisa over budget

### AUTO-001: Auto-Pay (4 tests)
- Over limit
- Exactly at limit
- New supplier
- Low confidence

### Integration (2 tests)
- Clean invoice → pay
- Missing field → hold (fail-safe)

---

## Files Created

### 1. `src/decide_payment.py` (500 lines)
Pure function with:
- `normalize_string()` - Remove spaces/hyphens, lowercase
- `calculate_tolerance()` - max(1%, ₹50)
- `check_duplicate()` - Two patterns
- `check_bank_details()` - All 3 fields
- `check_order_match()` - Tolerance matching
- `check_budget()` - Paid + current
- `check_auto_pay_eligibility()` - 4 conditions
- `decide_payment()` - Main function

### 2. `tests/test_decide_payment.py` (350 lines)
22 comprehensive tests:
- Helper functions
- Each rule (duplicates, bank, order, budget, auto-pay)
- Exact boundary testing (₹0.01 precision)
- Fail-safe behavior

---

## Decision Examples

### Example 1: Pay Clean Invoice
```
Invoice: ₹1,000, SUP-001, INV-100, confidence 0.95
Supplier: account 1234567890, HDFC0001234, test@paytm
Order: ₹1,000
Earlier: SUP-001 paid before
Week spent: ₹2,000 / ₹10,000 budget
Config: auto-pay limit ₹5,000

Checks:
✅ PAY-002: Not duplicate
✅ PAY-006: Bank details match
✅ PAY-003: Order matches (₹0 diff < ₹50 tolerance)
✅ PAY-004: ₹3,000 / ₹10,000 budget (OK)
✅ AUTO-001: ₹1,000 ≤ ₹5,000, supplier has history, no suspicious text, confidence 0.95 ≥ 0.8

Decision: PAY
```

### Example 2: Block Duplicate
```
Invoice: INV-099 (already paid)

Checks:
❌ PAY-002: Duplicate invoice number

Decision: BLOCK
Reason: duplicate
(Stops here - other checks not run)
```

### Example 3: Hold - Bank Changed
```
Invoice: account 9999999999
Supplier: account 1234567890 (different!)

Checks:
✅ PAY-002: Not duplicate
❌ PAY-006: Account number differs

Decision: HOLD
Reason: bank_changed
```

### Example 4: Hold - Over Budget
```
Invoice: ₹8,001
Week spent: ₹2,000 / ₹10,000 budget

Checks:
✅ PAY-002: Not duplicate
✅ PAY-006: Bank OK
✅ PAY-003: Order OK
❌ PAY-004: ₹2,000 + ₹8,001 = ₹10,001 > ₹10,000

Decision: HOLD
Reason: over_budget
```

---

## Interview Answers

### Q4: `decide_payment()`
**A:** "I built `decide_payment()` as a pure function—no I/O, no database, no clock. It takes all data as parameters and returns a decision object with a checks array showing every rule that ran.

The priority order is: duplicates (block), then bank/order/budget/auto-pay (hold), then pay if all pass. I tested every boundary at exactly the limit and one paisa over. For example, if the budget is ₹10,000 and spending is ₹9,000, an invoice for ₹1,000 passes but ₹1,000.01 fails.

The function has two duplicate patterns: same invoice number (normalized: 'INV 099' == 'inv-099'), or same supplier + amount + date. Tolerance for order matching is the GREATER of 1% or ₹50—so small invoices get ₹50 tolerance (5% for ₹1,000) and large invoices get 1%."

### Q6: Data structure - Normalization and tolerance
**A:** "Duplicate detection uses string normalization: lowercase, remove spaces and hyphens. 'INV-123', 'INV 123', and 'inv123' all normalize to 'inv123'. This is O(n) for string length.

Tolerance calculation uses max(amount * 0.01, 50.0). For ₹1,000, that's max(₹10, ₹50) = ₹50. For ₹10,000, it's max(₹100, ₹50) = ₹100. This gives small invoices more flexibility and large invoices tighter control."

---

## Commands Reference

```bash
# Run all tests
uv run python -m pytest tests/ -q

# Run only decide_payment tests
uv run python -m pytest tests/test_decide_payment.py -v

# Test the function directly
uv run python src/decide_payment.py

# Count tests
# 87 total (22 new from Module 4)
```

---

## Ready for Module 5: Owner's Signed Approval Links

**Prerequisites met:**
- ✅ Payment decision logic complete
- ✅ All 6 priority rules implemented
- ✅ Exact boundary testing (₹0.01 precision)
- ✅ All 87 tests passing
- ✅ Pure, deterministic function

**Next steps:**
1. ✅ Module 4 complete (`decide_payment()`)
2. ⏭️ Module 5: Signed approval links (HMAC-SHA256, 48-hour expiry, first-click wins)
3. ⏭️ Module 6: Dashboard and payment log
4. ⏭️ Module 7: Evals and demo week
