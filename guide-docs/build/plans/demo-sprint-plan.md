# Demo sprint plan

Approved by the user's message in the audit entry of 2026-12-31T11:20:03Z. It replaces Modules 4 to 8 for this run.

**Always true:** only `decide_payment()` can choose Autopaid. The demo gets no special case. Every new page uses the code paths that exist.

- [x] **Part 0.** Finish and push Module 3.
- [x] **Part 1. Main screens.**
  - `src/explain.py` (new): turns saved checks and reason words into plain sentences. Upload page, bill page, approve box and assistant all use it.
  - `/upload-invoice` uses the same upload route as the chat. The route also returns the checks, the masked bank details, the order and the `TEST-` ID.
  - Bill page, Invoices page (four tabs), Dashboard, Add Supplier, Add Order. Edit and Deactivate are hidden.
- [x] **Part 2. Safe to show.** Masking everywhere, text instead of HTML, safe exports, settings with password and HTTP 400, 10 MB limit, cookie flags, debug off, no `/test-api`.
- [x] **Part 3. Assistant.** `src/shop_facts.py` (new, read-only) replaces the invented invoices. New handbook, stored policy vectors, stronger refusals in three languages.
- [x] **Part 4. Demo kit.** `demo.py`, `sample_bills/`, saved readings.
- [x] **Part 5. Proof.** `evaluate.py` writes `docs/results.md`.
- [x] **Part 6. Documents.** `README.md`, `DEMO.md`, deck corrections.
- [x] **Final check.** Two full runs of the script in Chrome, one start without a key, then push. The results are in the last entry of `guide-docs/audit.md`.

New tests go into `tests/test_demo.py`. `check.py` runs the tests in parts at the same time, so that it finishes sooner.
