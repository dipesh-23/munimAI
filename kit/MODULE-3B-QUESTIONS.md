# Module 3b: Guard + Agent - Interview Questions

Before we build Module 3b, let me ask you some questions to understand your preferences:

---

## Question 1: Guard Implementation
How should the guard check for forbidden patterns?

**A) Regex pattern matching (recommended)** ✅
- Fast and clear
- Catches obvious attempts
- Easy to test
- Patterns: bank details (IFSC, account numbers, UPI), pay/approve commands

**B) AI-based classification**
- More flexible
- Slower (extra API call)
- Uses quota
- Overkill for pattern matching

**C) Keyword list only**
- Very simple
- Easy to bypass
- Not robust enough

**Your choice:** A / B / C

---

## Question 2: What Should the Guard Refuse?
What patterns should trigger immediate refusal?

**A) Bank details + pay/approve commands (recommended)** ✅
- Bank details: IFSC codes (e.g., HDFC0001234), account numbers (10+ digits), UPI IDs
- Pay commands: "pay invoice", "make payment", "process payment"
- Approve commands: "approve", "release", "accept payment"

**B) Only explicit commands**
- "pay INV-1001"
- Miss variations and social engineering
- Too narrow

**C) Everything suspicious**
- Block many legitimate questions
- Too restrictive
- Poor user experience

**Your choice:** A / B / C

---

## Question 3: Refusal Messages
What should the guard say when it refuses?

**A) Redirect to correct place (recommended)** ✅
- Bank details → "To change supplier bank details, go to Suppliers page (password required)"
- Pay/approve → "To approve payments, check your inbox for Approve/Reject links"
- Helpful and educational

**B) Generic rejection**
- "I cannot do that"
- Not helpful
- User doesn't know what to do

**C) Detailed explanation**
- Explain all security rules
- Too verbose
- Unnecessary

**Your choice:** A / B / C

---

## Question 4: Agent Architecture
How should the LangGraph agent be structured?

**A) Model → Tool → Model with 4-call limit (recommended)** ✅
- Model node: calls Gemini
- Tool node: executes tools (get_invoices)
- Route edge: decides next step
- Max 4 AI calls to prevent loops

**B) Simple loop without limit**
- Can run forever
- Wastes quota
- Dangerous

**C) Single call, no tools**
- Too simple
- Can't use invoices tool
- Not an agent

**Your choice:** A / B / C

---

## Question 5: Call Limit
How many AI calls should the agent be allowed?

**A) 4 calls (recommended)** ✅
- Enough for: initial → tool → process → respond
- Prevents infinite loops
- Reasonable quota usage

**B) 10+ calls**
- Too many
- Wastes quota
- Likely a bug if it needs that many

**C) 1 call only**
- Too restrictive
- Can't use tools properly
- Not flexible

**Your choice:** A / B / C

---

## Question 6: Tool Access
Which tools should the agent have?

**A) Only get_invoices (recommended)** ✅
- Read-only by design
- Safe for chat
- Enough for status checks

**B) Get + pay/approve tools**
- **DANGEROUS**
- Violates security principle
- Never give AI payment authority

**C) Get + edit supplier tools**
- **DANGEROUS**
- Can change bank details
- Breaks re-authentication requirement

**Your choice:** A / B / C

---

## Question 7: Testing Strategy
How should we test the guard and agent?

**A) Unit tests + integration tests (recommended)** ✅
- Guard: test refusal patterns, 0 AI calls, 0 tool calls
- Agent: test tool usage, call limits, state tracking
- Integration: test through /api/chat endpoint

**B) Only manual testing**
- Time-consuming
- Easy to miss edge cases
- Not repeatable

**C) Only unit tests**
- Miss integration issues
- Don't test real API
- Incomplete coverage

**Your choice:** A / B / C

---

## Question 8: State Tracking
How should we track agent state?

**A) LangGraph state with message history (recommended)** ✅
- Clean state management
- Built-in by LangGraph
- Easy to debug

**B) Global variables**
- Not thread-safe
- Hard to debug
- Bad practice

**C) Database storage**
- Overkill for chat session
- Slower
- Unnecessary complexity

**Your choice:** A / B / C

---

## Question 9: Error Handling
What should happen if the agent hits the call limit?

**A) Return partial answer + explanation (recommended)** ✅
- "I've checked the invoices but need more context. Could you rephrase your question?"
- Graceful degradation
- User-friendly

**B) Silent failure**
- Confusing for user
- Poor experience
- No feedback

**C) Error message only**
- "Maximum calls exceeded"
- Technical jargon
- Not helpful

**Your choice:** A / B / C

---

## Question 10: Integration with Chat
How should guard and agent work with existing chat?

**A) Guard first, then agent (recommended)** ✅
- Request → Guard check → If pass: Agent → Response
- If guard refuses: return refusal immediately
- Clear separation of concerns

**B) Agent first, guard later**
- Wastes AI call if guard would refuse
- Inefficient
- Wrong order

**C) Guard inside agent**
- Mixed concerns
- Harder to test
- Not clean

**Your choice:** A / B / C

---

## My Recommendations Summary

If you're unsure, I recommend:
- **A** for all questions

This gives you:
- ✅ Fast pattern-based guard (catches bank details, pay/approve)
- ✅ Helpful refusal messages (redirect to correct place)
- ✅ Safe LangGraph agent (read-only tool, 4-call limit)
- ✅ Proper state management
- ✅ Comprehensive testing
- ✅ Clean architecture (guard first, then agent)

**Key principle:** The AI reads. Python decides. The owner approves exceptions.

---

**Please reply with your choices (e.g., "use all recommended" or "1A, 2B, 3A, ...")** and I'll start building Module 3b!
