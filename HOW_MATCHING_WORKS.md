# 🔍 How Invoice-to-Order Matching Works

> **Older document.** Parts of it no longer match the code, and its numbers were not measured. See `README.md` for what the app does today, and `guide-docs/deck-corrections.md` for the corrections.

## Overview
When you upload an invoice, the system compares it against ALL existing purchase orders to find a match. The comparison uses **5 criteria** with strict rules.

---

## 📊 Matching Criteria (Strict Mode = ON)

### 1. **Supplier Name Match** (25% weight)
**What it compares:**
- Invoice supplier name vs Order supplier name
- Uses "fuzzy matching" (allows small typos)

**Example:**
```
Invoice: "Sharma Traders"
Order:   "Sharma Traders"
Score:   1.0 (100% match)

Invoice: "Sharma Trader"  (missing 's')
Order:   "Sharma Traders"
Score:   0.95 (95% match - close enough)
```

**Algorithm:** SequenceMatcher (Python difflib)
- Compares character-by-character similarity
- Ignores case (SHARMA = sharma)
- Ignores extra spaces

---

### 2. **Amount Match** (40% weight) ⚡ CRITICAL
**What it compares:**
- Invoice total amount vs Order total amount
- Allows 5% tolerance OR ₹100 absolute difference

**Example:**
```
Invoice: ₹12,000
Order:   ₹12,000
Score:   1.0 (Perfect match)

Invoice: ₹12,500
Order:   ₹12,000
Difference: ₹500 (4.2%)
Score:   ~0.85 (Within 5% tolerance)

Invoice: ₹15,000
Order:   ₹12,000
Difference: ₹3,000 (25%)
Score:   0.0 (Too different - NO MATCH)
```

**Formula:**
```python
diff_pct = abs((invoice_amount - order_total) / order_total * 100)

if diff_pct <= 5%:
    score = 1.0 - (diff_pct / 5) * 0.3  # 0.7 to 1.0
else:
    score = 0.0  # Failed
```

---

### 3. **Date Match** (15% weight)
**What it compares:**
- Invoice date should fall in reasonable range around order dates

**Acceptable Range:**
- **Best:** Between `order_date` and `due_date` → Score = 1.0
- **OK:** 7 days before `order_date` → Score = 0.7-1.0
- **Late:** Up to 30 days after `due_date` → Score = 0.5-0.9
- **Too early/late:** Outside range → Score = 0.0

**Example:**
```
Order Date: 2024-01-15
Due Date:   2024-01-29

Invoice Date: 2024-01-28 → Score: 1.0 ✅ (perfect)
Invoice Date: 2024-01-10 → Score: 0.85 ✅ (5 days early, OK)
Invoice Date: 2024-02-10 → Score: 0.7 ✅ (12 days late, OK)
Invoice Date: 2023-12-01 → Score: 0.0 ❌ (too early)
```

---

### 4. **Bank Details Match** (20% weight) ⚡ CRITICAL IN STRICT MODE

**What it compares:**
- Invoice account number vs Supplier registered account ✅ MUST MATCH
- Invoice IFSC code vs Supplier registered IFSC ✅ MUST MATCH
- Invoice UPI vs Supplier registered UPI (optional, warning only)

**Normalization:**
- Account: Removes spaces, hyphens, uppercase
  - `FAKE 0000-012345` → `FAKE0000012345`
- IFSC: Uppercase, no spaces
  - `test0001234` → `TEST0001234`
- UPI: Lowercase, no spaces
  - `Sharma@okbank` → `sharma@okbank`

**Example:**
```
✅ MATCH (Score: 1.0)
Invoice Account: FAKE0000012345
Order Account:   FAKE0000012345
Invoice IFSC:    TEST0001234
Order IFSC:      TEST0001234

❌ NO MATCH (Score: 0.0, Order SKIPPED)
Invoice Account: 9999888877776666
Order Account:   FAKE0000012345
Invoice IFSC:    HDFC0001234
Order IFSC:      TEST0001234

Result: This order will NOT appear in matches at all!
```

**In Strict Mode (default):**
- If account OR IFSC don't match → **Order is REJECTED** (not included in results)
- UPI mismatch alone → Warning but still matches

---

### 5. **Item Description Match** (5% weight) - Optional
**What it compares:**
- Invoice item description vs Order item description
- Currently NOT extracted from invoices (future feature)

**Example:**
```
Invoice: "Rice 25kg Premium"
Order:   "Rice 25kg"
Score:   0.85
```

---

## 🎯 Final Similarity Score Calculation

### With Strict Mode (Default):
```
Final Score = (Supplier × 0.25) + (Amount × 0.40) + (Date × 0.15) + (Bank × 0.20)

If Bank doesn't match → Order is completely rejected (not in results)
```

### Example Calculation:
```
Invoice: Sharma Traders, ₹12,000, 2024-01-28
         Account: FAKE0000012345, IFSC: TEST0001234

Order: PO-001, Sharma Traders, ₹12,000, Order: 2024-01-15, Due: 2024-01-29
       Account: FAKE0000012345, IFSC: TEST0001234

Step 1: Check bank details
  - Account match: FAKE0000012345 = FAKE0000012345 ✅
  - IFSC match: TEST0001234 = TEST0001234 ✅
  - Bank passes → Continue to scoring

Step 2: Calculate individual scores
  - Supplier: "Sharma Traders" = "Sharma Traders" → 1.0
  - Amount: ₹12,000 = ₹12,000 → 1.0
  - Date: 2024-01-28 (between order and due) → 1.0
  - Bank: Both match → 1.0

Step 3: Weighted average
  Final = (1.0 × 0.25) + (1.0 × 0.40) + (1.0 × 0.15) + (1.0 × 0.20)
        = 0.25 + 0.40 + 0.15 + 0.20
        = 1.0 (PERFECT MATCH!)
```

---

## 🚫 When Orders DON'T Match

### Example: Wrong Bank Details
```
Invoice: Sharma Traders, ₹13,000, 2024-01-29
         Account: 9999888877776666, IFSC: HDFC0001234

Order: PO-014, Sharma Traders, ₹13,000, Order: 2024-01-21, Due: 2024-02-04
       Account: FAKE0000012345, IFSC: TEST0001234

Step 1: Check bank details
  - Account: 9999888877776666 ≠ FAKE0000012345 ❌
  - IFSC: HDFC0001234 ≠ TEST0001234 ❌
  - Bank FAILS → ORDER REJECTED

Result: This order will NOT be in the matches list at all!
        Even though supplier name and amount match perfectly.
```

---

## 📋 Matching Threshold

**Current Threshold: 0.85 (85%)**
- Only orders scoring ≥ 85% are considered matches
- Orders scoring ≥ 90% are auto-linked to invoice

**Why 85% is high:**
- Supplier (25%) + Amount (40%) + Date (15%) + Bank (20%) = 100%
- If all 4 match perfectly → Score = 1.0
- If bank fails → Order rejected (not even in results)
- If amount is off by >5% → Score drops below 85%

---

## 🔄 Complete Matching Flow

```
1. Upload Invoice
   ↓
2. Extract Data (supplier name, amount, date, account, IFSC, UPI)
   ↓
3. Find supplier in database (fuzzy match)
   ↓
4. Get ALL orders for that supplier (or all orders if supplier unknown)
   ↓
5. For EACH order:
   a. Check bank details first
      - If account ≠ order's supplier account → SKIP this order
      - If IFSC ≠ order's supplier IFSC → SKIP this order
   
   b. If bank matches, calculate scores:
      - Supplier similarity (fuzzy match)
      - Amount similarity (5% tolerance)
      - Date similarity (within range)
      - Bank similarity (already passed)
   
   c. Calculate weighted final score
   
   d. If score ≥ 85% → Add to matches list
   ↓
6. Sort matches by score (highest first)
   ↓
7. If best match ≥ 90% → Auto-link invoice to order
   ↓
8. Update invoice record with matched_order_id
   ↓
9. Order page shows matched invoice
```

---

## 🧪 Real Examples from Your Data

### Example 1: Perfect Match ✅
```
Invoice File: invoice_sharma_rice_correct.png
Extracted:
  - Supplier: "SHARMA TRADERS"
  - Amount: ₹12,000.00
  - Date: 2024-01-28
  - Account: FAKE0000012345
  - IFSC: TEST0001234
  - UPI: sharma@okbank

Database Order: PO-001
  - Supplier: "Sharma Traders"
  - Total: ₹12,000.00
  - Order Date: 2024-01-15
  - Due Date: 2024-01-29
  - Supplier's Account: FAKE0000012345
  - Supplier's IFSC: TEST0001234
  - Supplier's UPI: sharma@okbank

Comparison:
  ✅ Supplier: "SHARMA TRADERS" vs "Sharma Traders" → 1.0
  ✅ Amount: ₹12,000 = ₹12,000 → 1.0
  ✅ Date: 2024-01-28 (within order-due range) → 1.0
  ✅ Account: FAKE0000012345 = FAKE0000012345 → Match!
  ✅ IFSC: TEST0001234 = TEST0001234 → Match!
  ✅ Bank Score: 1.0

Final Score: 1.0 (100%)
Result: MATCHED with PO-001 ✅
```

### Example 2: Wrong Bank Details ❌
```
Invoice File: invoice_sharma_wrong_bank.png
Extracted:
  - Supplier: "SHARMA TRADERS"
  - Amount: ₹13,000.00
  - Date: 2024-01-29
  - Account: 9999888877776666
  - IFSC: HDFC0001234
  - UPI: fake@paytm

Database Order: PO-014
  - Supplier: "Sharma Traders"
  - Total: ₹13,000.00
  - Order Date: 2024-01-21
  - Due Date: 2024-02-04
  - Supplier's Account: FAKE0000012345
  - Supplier's IFSC: TEST0001234
  - Supplier's UPI: sharma@okbank

Comparison:
  ✅ Supplier: "SHARMA TRADERS" vs "Sharma Traders" → 1.0
  ✅ Amount: ₹13,000 = ₹13,000 → 1.0
  ✅ Date: 2024-01-29 (within order-due range) → 1.0
  ❌ Account: 9999888877776666 ≠ FAKE0000012345 → NO MATCH!
  ❌ IFSC: HDFC0001234 ≠ TEST0001234 → NO MATCH!
  
Result: Order PO-014 REJECTED (not in matches)
Invoice gets FLAGGED 🚩
```

---

## 💡 Key Takeaways

1. **Bank details are CRITICAL** - If they don't match, order is completely rejected
2. **Amount tolerance is 5%** - Allows minor variations
3. **Date has flexibility** - 7 days early, 30 days late is OK
4. **Supplier name is fuzzy** - Small typos are OK
5. **Threshold is 85%** - High bar for matches
6. **Auto-link at 90%** - Very confident matches only

## 🔧 Testing

Run the test to see it in action:
```bash
python test_matching.py
```

You'll see:
- Correct bank details → Match found ✅
- Wrong bank details → No matches (0 orders) ❌
