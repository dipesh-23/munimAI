# Module 2 Complete ✅

## What was delivered

**RAG over payment policy** with AI scope restriction:
- ✅ 5 payment rules in `handbook/payment-policy.md`
- ✅ SQLite + numpy for vector search (cosine similarity)
- ✅ `gemini-embedding-2` for 768-dim embeddings (5 API calls on startup)
- ✅ Chat searches policy when keywords detected, cites rule IDs
- ✅ System instruction restricts AI to payment topics only
- ✅ **40/40 tests passing** (8 RAG tests, 4 scope tests)

---

## Live demonstration

### ✅ Payment question - Answered correctly
```
Q: "What are the weekly budget limits?"
A: "Standard suppliers: ₹5,000 per week. Authorized suppliers: ₹10,000 per week."
   Cited: PAY-004
   Score: 0.668 (high relevance)
```

### ✅ General knowledge - Rejected correctly
```
Q: "What is the capital of India?"
A: "I specialize in payment management. Please ask about invoices, suppliers, budgets, or payment rules."
   No answer given, redirects to payment topics
```

### ✅ Supplier question - Answered correctly
```
Q: "How do I check for duplicate invoices from a supplier?"
A: "To check for duplicate invoices... [detailed explanation about PAY-002]"
   Helpful and detailed, within scope
```

### ✅ Entertainment - Rejected correctly
```
Q: "Tell me about the latest Bollywood movies"
A: "I specialize in payment management. Please ask about invoices, suppliers, budgets, or payment rules."
   No answer given, redirects to payment topics
```

---

## Technical highlights

### RAG implementation (`src/rag.py`)
- **No hallucination:** `found_rule_ids()` uses set membership check
- **Minimal API usage:** 5 embeddings on startup, zero during chat
- **Fast search:** Cosine similarity with numpy (no external DB)
- **Test-friendly:** `use_fake=True` returns deterministic vectors

### System instruction
```
You are MunimAI, a specialized payment assistant.

You help ONLY with:
- Payment policies and rules (budgets, limits, approval processes)
- Supplier invoices and purchase orders
- Duplicate detection and verification
- Auto-pay eligibility and conditions
- Weekly budgets and spending limits

If asked about ANYTHING ELSE, politely say:
'I specialize in payment management. Please ask about invoices, suppliers, budgets, or payment rules.'
```

### API quota optimization
- **Embedding model:** `gemini-embedding-2` (fast, accurate)
- **Generation model:** `gemini-3.5-flash-lite` (1500 req/day vs 20)
- **Timeout:** 10s (down from 30s)
- **Retries:** 2 (down from 3)
- **Result:** 5 embeddings on startup, 1 generation per chat

---

## Test results

```
================================ test session starts =================================
collected 40 items

tests/test_auth.py::8 tests PASSED                                      [ 20%]
tests/test_gemini.py::11 tests PASSED                                   [ 47%]
tests/test_orders.py::5 tests PASSED                                    [ 60%]
tests/test_rag.py::8 tests PASSED                                       [ 80%]
tests/test_scope.py::4 tests PASSED                                     [ 90%]
tests/test_suppliers.py::4 tests PASSED                                 [100%]

========================== 40 passed in 34.47s ===========================
✓ All checks passed!
```

---

## Key decisions

| Decision | Chosen | Alternative | Why |
|----------|--------|-------------|-----|
| Vector DB | SQLite + numpy | ChromaDB | ChromaDB needs C++ build tools, SQLite is zero-setup |
| Embedding model | `gemini-embedding-2` | `text-embedding-004` | User requested "gemini-embeddings-02", actual name is `gemini-embedding-2` |
| Rule count | 5 rules | 10 rules | User requested "4-5 rules only" to minimize API usage |
| Scope restriction | System instruction | Input validation | More flexible, allows natural language responses |
| Generation model | `gemini-3.5-flash-lite` | `gemini-3.5-flash` | 1500 req/day quota vs 20 req/day |

---

## Files created/modified

### Created:
- `handbook/payment-policy.md` - 5 rules (PAY-001 to PAY-004, AUTO-001)
- `src/rag.py` - RAG implementation (200 lines)
- `tests/test_rag.py` - 8 tests with fake embeddings
- `tests/test_scope.py` - 4 tests verifying AI scope
- `kit/MODULE-2-NOTES.md` - Detailed notes for interview prep

### Modified:
- `app.py` - Load policy on startup, search on keywords, restrict scope
- `src/gemini_client.py` - Use `gemini-3.5-flash-lite`, reduce timeout/retries
- `pyproject.toml` - Remove ChromaDB dependency

---

## Ready for Module 3a: Invoices Tool

**Next steps:**
1. ✅ Module 2 complete (RAG + scope restriction)
2. ⏭️ Module 3a: Read-only invoices MCP tool with masked bank details
3. ⏭️ Module 3b: LangGraph agent with 4-call limit

**Prerequisites met:**
- ✅ Gemini API working with retry logic
- ✅ RAG working with rule citations
- ✅ AI scope restricted to payment topics
- ✅ All 40 tests passing
- ✅ API quota optimized

---

## Commands reference

```bash
# Run all tests
uv run python check.py

# Run specific test file
uv run python tests/test_rag.py -v
uv run python tests/test_scope.py -v

# Start server
uv run python app.py

# Reset database
uv run python src/db.py

# Login credentials
Email: meera@gupta-stores.test
Password: demo123
```
