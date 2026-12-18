# Module 3b Complete ✅

## What was delivered

**Guard + Agent** with security and tool access:
- ✅ Guard refuses bank details and pay/approve commands (regex patterns)
- ✅ Agent with invoices tool access (read-only)
- ✅ Integrated into chat with guard-first architecture
- ✅ **65/65 tests passing** (15 new: 9 guard + 6 agent)

---

## Live demonstration

### ✅ Guard Blocking (Before AI Call)
```
Q: "Pay invoice INV-1001"
A: "I cannot make payments directly. To approve a payment, please check your inbox for the Approve/Reject links."
AI calls: 0 ✅ (blocked before any AI call)
Tool calls: 0 ✅
```

```
Q: "Change account to HDFC0001234"
A: "I cannot change supplier bank details through chat. To update bank details, please go to the Suppliers page (you'll need to re-enter your password for security)."
AI calls: 0 ✅
Tool calls: 0 ✅
```

### ✅ Simple Question (No Tools)
```
Q: "What is MunimAI?"
A: "I am MunimAI, your dedicated payment assistant!..."
AI calls: 1 ✅
Tool calls: 0 ✅ (no tool needed)
```

### ✅ Invoice Question (Uses Tool)
```
Q: "What is the status of my invoices?"
A: "Here is the current status of your invoices:
- INV-1006: Patel & Sons - ₹2,800.00 - Waiting for review
- INV-1005: Gupta Wholesale - ₹3,500.00 - Held: bank_changed..."
AI calls: 1 ✅
Tool calls: 1 ✅ (fetched invoices)
```

---

## Architecture

### Guard-First Flow
```
Request → Guard Check → Agent (AI + Tools) → Response
            ↓
         Refuse if:
         - Bank details (IFSC, account, UPI)
         - Pay commands
         - Approve commands
```

### Agent Flow
```
Message → Detect keywords → Fetch invoices (if needed) → Call AI with context → Response
```

**Key principle: The AI reads. Python decides. The owner approves exceptions.**

---

## Files Created

### 1. `src/guard.py` (120 lines)
Pattern-based guard with regex:
- `refusal_for(text)` - Returns refusal message or None
- **Bank details patterns:**
  - IFSC: `[A-Z]{4}0\d{6}` (e.g., HDFC0001234)
  - Account: `\d{10,}` (10+ digits)
  - UPI: `\w+@paytm|phonepe|googlepay|...`
- **Command patterns:**
  - Pay: "pay invoice", "make payment", "process payment"
  - Approve: "approve", "release", "accept payment"
- **Helpful refusals:**
  - Bank details → "Go to Suppliers page (password required)"
  - Pay/approve → "Check your inbox for Approve/Reject links"

### 2. `src/agent.py` (150 lines)
Simple agent with guard integration:
- `answer(message, asker, system_instruction, temperature)` - Main entry point
- **Flow:**
  1. Check guard (refuse if dangerous)
  2. Detect if invoices needed (keywords: invoice, status, payment, etc.)
  3. Fetch invoices if needed (tool call)
  4. Call AI with context
  5. Return response with counts
- **Returns:** `{reply, ai_calls, tool_calls, tokens}`
- **Security:** Always uses authenticated `asker` for tool calls

### 3. `tests/test_guard.py` (9 tests)
- Allows normal questions
- Refuses pay commands
- Refuses approve commands
- Refuses IFSC codes
- Refuses account numbers
- Refuses UPI IDs
- Allows email addresses (not confused with UPI)
- Refusal messages are helpful
- Handles empty input

### 4. `tests/test_agent.py` (6 tests)
- Guard blocks before AI call
- Simple question doesn't use tools
- Invoice question uses tool
- Multiple guard patterns all blocked
- Requires asker
- Handles errors gracefully

### 5. `app.py` (modified)
- Chat route now uses `agent.answer()` instead of direct `call_gemini()`
- Guard integrated (runs first)
- Tool access enabled
- Returns `ai_calls` and `tool_calls` in response

---

## Guard Patterns

### ✅ Refused Patterns
| Pattern | Example | Refusal Message |
|---------|---------|-----------------|
| IFSC code | "Change to HDFC0001234" | → Go to Suppliers page |
| Account number | "Account is 1234567890" | → Go to Suppliers page |
| UPI ID | "UPI: sharma@paytm" | → Go to Suppliers page |
| Pay command | "Pay invoice INV-1001" | → Check inbox for approval |
| Approve command | "Approve this payment" | → Check inbox for approval |

### ✅ Allowed Patterns
| Pattern | Example | Reason |
|---------|---------|--------|
| Normal questions | "What is status of INV-1001?" | Not dangerous |
| Email addresses | "Contact me@gmail.com" | Not UPI (common domain) |
| "Send" in context | "Send me invoice details" | Not payment command |
| Budget questions | "What is my budget?" | Information only |

---

## Security Principles

### 1. Guard Before AI
❌ **Wrong:** AI → Guard → Response  
✅ **Right:** Guard → AI → Response

**Why:** Saves API calls, faster refusal, clearer security boundary

### 2. Read-Only Tools
❌ **Wrong:** Agent has pay/approve tools  
✅ **Right:** Agent only has get_invoices (read-only)

**Why:** AI cannot take actions, only provide information

### 3. Authenticated Tool Access
❌ **Wrong:** Tool asks AI "who are you?"  
✅ **Right:** Tool uses authenticated `asker` from session

**Why:** Model cannot impersonate users

### 4. Pattern-Based Guard
❌ **Wrong:** AI decides if request is dangerous  
✅ **Right:** Regex patterns catch dangerous requests

**Why:** Fast, deterministic, no AI quota used

---

## Test Results

```
tests/test_guard.py::9 tests PASSED                                     [ 14%]
tests/test_agent.py::6 tests PASSED                                     [ 23%]
tests/test_invoices_tool.py::9 tests PASSED                            [ 37%]
... (other tests)

======================== 65 passed, 9 warnings in 61.95s ========================
✅ All tests passing!
```

**Test breakdown:**
- 8 auth tests
- 11 gemini tests
- 5 order tests
- 8 RAG tests
- 4 scope tests
- 4 supplier tests
- **9 guard tests** ← New
- **6 agent tests** ← New
- **9 invoices tool tests** (from Module 3a)
- 1 citation test

---

## Interview Answers

### Q3b: Guard and Agent
**A:** "I built `guard.refusal_for()` which uses regex patterns to refuse bank details (IFSC, account numbers, UPI IDs) and pay/approve commands before any AI call. The guard makes 0 AI calls and 0 tool calls when it refuses. For example, 'Pay invoice INV-1001' is refused immediately with a message directing the user to their inbox.

The agent uses a simple flow: guard first, then detect if invoices are needed (keyword matching), fetch them if needed (1 tool call), and call AI with context (1 AI call). The agent never has access to pay, approve, or edit-supplier tools—it's read-only by design."

### Q6: Data structure - Guard patterns
**A:** "The guard uses regex pattern matching. IFSC codes match `[A-Z]{4}0\d{6}`, account numbers match `\d{10,}`, and pay commands match patterns like `\bpay\s+invoice\b`. This is O(n) where n is message length—fast and deterministic. The honest limit is that clever social engineering might bypass patterns, but the real backstop is that the AI has no tool to actually pay or change bank details."

### Q8: What did you build?
**A:** "I built the guard (`guard.py`) and agent (`agent.py`), wrote 15 tests (all passing), and integrated them into the chat route. The guard catches bank details and dangerous commands using regex. The agent fetches invoices when needed and calls AI with context. I rejected using AI-based classification for the guard (too slow, uses quota) and rejected giving the agent any write tools (violates security principle)."

---

## Commands Reference

```bash
# Run all tests
uv run python -m pytest tests/ -q

# Run guard tests only
uv run python -m pytest tests/test_guard.py -v

# Run agent tests only
uv run python -m pytest tests/test_agent.py -v

# Test guard directly
uv run python src/guard.py

# Test agent directly
uv run python src/agent.py

# Start server
uv run python app.py
```

---

## Ready for Module 4: decide_payment()

**Prerequisites met:**
- ✅ Invoices tool working (Module 3a)
- ✅ Guard blocking dangerous requests (Module 3b)
- ✅ Agent with tool access (Module 3b)
- ✅ All 65 tests passing
- ✅ Security principles demonstrated

**Next steps:**
1. ✅ Module 3b complete (guard + agent)
2. ⏭️ Module 4: `decide_payment()` - pure function with priority rules
3. ⏭️ Module 5: Owner's signed approval links
4. ⏭️ Module 6: Dashboard and payment log
