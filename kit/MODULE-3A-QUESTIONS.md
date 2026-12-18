# Module 3a: The Invoices Tool - Interview Questions

Before we build Module 3a, let me ask you some questions to understand your preferences:

---

## Question 1: MCP Server Implementation
The invoices tool needs to be an MCP server. How should we implement it?

**A) Use FastMCP (recommended)** ✅
- Fast and simple setup
- Automatic schema validation
- Good error messages
- Used by many production apps

**B) Use plain MCP SDK**
- More control over internals
- More boilerplate code
- Manual schema management

**C) Build custom MCP implementation**
- Full control
- Most work
- Reinventing the wheel

**Your choice:** A / B / C

---

## Question 2: Invoice Storage
Where should we store invoices before the database is built?

**A) In-memory list (recommended)** ✅
- Fast for demos
- 5-10 sample invoices
- Resets on restart (fine for now)

**B) JSON file**
- Persists across restarts
- Need to handle file I/O
- More complex

**C) SQLite table**
- Production-ready
- Need schema migration
- Overkill for 5-10 invoices

**Your choice:** A / B / C

---

## Question 3: Bank Details Masking
How should we mask sensitive bank details?

**A) Mask in the tool output (recommended)** ✅
- Last 4 digits visible: `XXXXXX1234`
- UPI: first 2 chars + domain: `me***@paytm`
- Simple and clear

**B) Full masking**
- Everything hidden: `********`
- Less useful for the owner
- Too restrictive

**C) No masking (show full details)**
- Easier to code
- Violates privacy best practices
- Not safe for production

**Your choice:** A / B / C

---

## Question 4: Status Display
How should invoice status be shown?

**A) Status words (recommended)** ✅
- "Waiting for review"
- "Paid on 2024-12-15"
- "Blocked: duplicate"
- Easy for AI to understand

**B) Status codes only**
- "pending", "paid", "blocked"
- Shorter
- Less informative

**C) Status + reason separately**
- Two fields: status, reason
- More structure
- More verbose in output

**Your choice:** A / B / C

---

## Question 5: Tool Security
How should we verify who is calling the tool?

**A) Read from _meta (recommended)** ✅
- MCP passes authenticated user in `_meta`
- Tool gets it automatically
- Error if missing (security check)

**B) Trust the model**
- Model says who the user is
- Easy to fake
- **DANGEROUS - never use**

**C) Pass as explicit parameter**
- Tool asks "who are you?"
- Model can lie
- Not secure

**Your choice:** A / B / C

---

## Question 6: Invoice Ordering
In what order should invoices be returned?

**A) Newest first (recommended)** ✅
- Most recent on top
- Natural for chat
- Owner sees latest first

**B) Oldest first**
- Historical order
- Less useful
- Owner scrolls to find latest

**C) By amount (highest first)**
- Shows big payments first
- Not chronological
- Confusing for status checks

**Your choice:** A / B / C

---

## Question 7: Sample Data
How many sample invoices should we create?

**A) 5-6 invoices (recommended)** ✅
- Mix of statuses: pending, paid, blocked, held
- Different suppliers
- Enough to demo, not overwhelming

**B) 2-3 invoices**
- Very minimal
- Not enough variety
- Can't show all scenarios

**C) 10+ invoices**
- Very comprehensive
- Takes time to review
- Overkill for demo

**Your choice:** A / B / C

---

## Question 8: Testing Approach
How should we test the tool?

**A) Unit tests + CLI tool (recommended)** ✅
- `tools_check.py --as meera@gupta-stores.test`
- Tests verify: no inputs, masked bank details, newest first, missing asker raises error
- Quick to run

**B) Only unit tests**
- Automated
- No manual check
- Miss integration issues

**C) Only manual testing**
- No automation
- Slow to verify
- Easy to miss regressions

**Your choice:** A / B / C

---

## My Recommendations Summary

If you're unsure, I recommend:
- **A** for all questions (FastMCP, in-memory, partial masking, status words, _meta security, newest first, 5-6 samples, unit + CLI tests)

This gives you:
- ✅ Fast development
- ✅ Production-ready security patterns
- ✅ Easy to test
- ✅ Clear for the AI to use
- ✅ Works with the guard and agent (Module 3b)

---

**Please reply with your choices (e.g., "use all recommended" or "1A, 2B, 3A, ...")** and I'll start building!
