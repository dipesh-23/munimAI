# Module 3a Complete ✅

## What was delivered

**Read-only MCP invoices tool** with security and masking:
- ✅ FastMCP server with `get_invoices` tool (no inputs)
- ✅ In-memory store with 6 sample invoices
- ✅ Bank details masked (XXXXXX1234, me***@paytm)
- ✅ Status words for clarity ("Waiting for review", "Paid on...")
- ✅ Security: requires authenticated user from `_meta`
- ✅ Newest first ordering
- ✅ **50/50 tests passing** (9 new invoices tool tests)

---

## Live demonstration

### ✅ CLI Tool Check
```bash
$ uv run python tools_check.py --as meera@gupta-stores.test

✓ Found 6 invoices (newest first)

📄 INV-1006 - Patel & Sons
   Amount: ₹2,800.00
   Account: XXXXXX3210 (masked)
   UPI: pa***@oksbi
   Status: Waiting for review

📄 INV-1005 - Gupta Wholesale
   Amount: ₹3,500.00
   Account: XXXXXX4455 (masked)
   UPI: gu***@paytm
   Status: Held: bank_changed
   Rule: PAY-006

Security Checks:
✓ No full account numbers in output
✓ No full UPI IDs in output
✓ Invoices ordered newest first
✓ All invoices have status_words
✅ All checks passed!
```

### ✅ Security Check
```python
# Without asker - raises error
>>> get_all_invoices(asker=None)
ValueError: Missing asker: authentication required to view invoices
```

---

## Sample Invoices Created

| ID | Supplier | Amount | Status | Reason |
|----|----------|---------|--------|--------|
| INV-1006 | Patel & Sons | ₹2,800 | pending | Waiting for review |
| INV-1005 | Gupta Wholesale | ₹3,500 | held | bank_changed (PAY-006) |
| INV-1003 | Kumar Electronics | ₹12,000 | held | over_budget (PAY-004) |
| INV-1002 | Patel & Sons | ₹8,500 | pending | Waiting for review |
| INV-1004 | Sharma Traders | ₹4,200 | blocked | duplicate (PAY-002) |
| INV-1001 | Sharma Traders | ₹4,200 | paid | Paid on 2024-12-12 (AUTO-001) |

**Coverage:** All status types (pending, paid, held, blocked)

---

## Key Files Created

### 1. `src/invoices_store.py` (200 lines)
In-memory invoice store with:
- `get_all_invoices(asker)` - Returns invoices with security check
- `mask_account_no()` - Shows last 4 digits: XXXXXX1234
- `mask_upi_id()` - Shows first 2 chars + domain: me***@paytm
- `status_words()` - Converts status to plain language
- 6 sample invoices with mixed statuses

### 2. `src/mcp_server.py` (40 lines)
FastMCP server with:
- `@mcp.tool()` decorator
- `get_invoices()` - No inputs, reads asker from context
- Security check for missing asker
- Returns masked invoices

### 3. `tests/test_invoices_tool.py` (150 lines)
9 comprehensive tests:
- Masking functions (account, UPI)
- Status words conversion
- Security (requires asker)
- No full bank details in output
- Newest first ordering
- Status words present
- All required fields
- Different status types

### 4. `tools_check.py` (100 lines)
CLI tool for manual verification:
- `--as` parameter for authenticated user
- Displays all invoices formatted
- Runs security checks
- Verifies masking, ordering, status words

---

## Technical Highlights

### Bank Details Masking
```python
# Account number
"1234567890" → "XXXXXX7890"  # Last 4 visible
"123" → "****"  # Too short

# UPI ID
"meera@paytm" → "me***@paytm"  # First 2 + domain
"a@paytm" → "a***@paytm"  # Only 1 char
None → None  # Optional field
```

### Status Words
```python
# Human-readable status
"pending" → "Waiting for review"
"paid" → "Paid on 2024-12-12"
"blocked" → "Blocked: duplicate"
"held" → "Held: over_budget"
```

### Security Pattern
```python
# Asker from context (_meta), never from model
ctx = mcp.get_context()
asker = ctx.get("asker") if ctx else None

if not asker:
    raise ValueError("Authentication required")

# This prevents the model from impersonating users
```

### Ordering
```python
# Sort by date (desc), then ID (desc)
sorted_invoices = sorted(
    _INVOICES,
    key=lambda inv: (inv["invoice_date"], inv["invoice_id"]),
    reverse=True
)
```

---

## Test Results

```
tests/test_invoices_tool.py::test_mask_account_no PASSED            [ 11%]
tests/test_invoices_tool.py::test_mask_upi_id PASSED               [ 22%]
tests/test_invoices_tool.py::test_status_words PASSED              [ 33%]
tests/test_invoices_tool.py::test_get_invoices_requires_asker PASSED [ 44%]
tests/test_invoices_tool.py::test_get_invoices_masks_bank_details PASSED [ 55%]
tests/test_invoices_tool.py::test_get_invoices_newest_first PASSED [ 66%]
tests/test_invoices_tool.py::test_get_invoices_has_status_words PASSED [ 77%]
tests/test_invoices_tool.py::test_get_invoices_includes_all_fields PASSED [ 88%]
tests/test_invoices_tool.py::test_get_invoices_different_statuses PASSED [100%]

======================== 50 passed, 9 warnings in 59.67s ========================
✅ All tests passing!
```

---

## Security Principles Demonstrated

### 1. Never trust the model for authentication
❌ **Wrong:** Tool asks "who are you?" and model answers  
✅ **Right:** Application passes authenticated user in `_meta`

### 2. Mask sensitive data before it reaches the model
❌ **Wrong:** Model sees full bank details, decides what to mask  
✅ **Right:** Data masked in tool output, model never sees full details

### 3. Read-only by design
❌ **Wrong:** Tool can pay, approve, or edit suppliers  
✅ **Right:** Tool only reads invoices, no write operations

### 4. Fail securely
❌ **Wrong:** Missing asker returns empty list  
✅ **Right:** Missing asker raises clear error

---

## Interview Answers

### Q3a: The invoices tool
**A:** "I built `get_invoices` with no inputs. The authenticated user comes from `_meta` (passed by the session), never from the model. Bank and UPI details are masked before reaching the AI: account numbers show last 4 digits (XXXXXX1234), UPI shows first 2 chars and domain (me***@paytm). The tool is read-only by design—there's no tool to pay, approve, or change bank details, now or later."

### Q5: What data goes to the model?
**A:** "Only masked data. Full account numbers never reach the model—they're masked in the tool output. The user's email comes from the login session, not from chat. If the asker is missing, the tool raises an error before returning any data. I tested this with `tools_check.py` which verified no full account numbers appear in the output."

### Q6: Data structure - Newest first ordering
**A:** "The tool sorts by (date, ID) in descending order, so the most recent invoice appears first. This is natural for chat: when the owner asks 'What's the status of my last invoice?', they mean the newest one. The sort uses a tuple key with reverse=True."

---

## Commands Reference

```bash
# Run all tests
uv run python -m pytest tests/ -q

# Run only invoices tool tests
uv run python -m pytest tests/test_invoices_tool.py -v

# Manual check with CLI
uv run python tools_check.py --as meera@gupta-stores.test

# Test the store directly
uv run python src/invoices_store.py
```

---

## Ready for Module 3b: Guard + Agent

**Prerequisites met:**
- ✅ Invoices tool working (read-only, masked, secure)
- ✅ All 50 tests passing
- ✅ Security patterns demonstrated
- ✅ Sample data covers all scenarios

**Next steps:**
1. ✅ Module 3a complete (invoices tool)
2. ⏭️ Module 3b: Guard (refuses bank/pay/approve in chat) + Agent (LangGraph with 4-call limit)
3. ⏭️ Module 4: `decide_payment()` function

