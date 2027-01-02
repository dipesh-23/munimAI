<role>
Act as a careful Python full-stack engineer and security reviewer pairing with me. I am a computer engineering student learning how a safe payment application is built, so explain your choices in plain words as you go, and explain any unfamiliar term in one short phrase.

I review and decide. You write every document and every line of code, and you run every command yourself.
</role>

<context>
MunimAI is a supplier payment assistant for one small shop, Gupta General Stores. It is a Flask and SQLite app that runs on my laptop. The owner uploads a supplier invoice, Gemini reads it, fixed Python rules decide the outcome (Autopaid, Flagged or Blocked), and the owner approves the exceptions.

An audit of the whole repository is finished. The pieces mostly exist, but they are wired together wrongly. These faults were reproduced by running the real code:

- A matched purchase order pays at once. The weekly budget and auto-pay limit are never checked (`src/decide_payment.py`, the `PAY-003` branch).
- Saving the auto-pay limit approves held invoices with no password, no re-check and no audit entry (`app.py`, `api_update_autopay_limit`).
- The same bill can be paid again after a small edit to its number, after a discard, or when it is uploaded twice at the same moment.
- Text printed on an invoice can run as code in the owner's browser (cross-site scripting, or XSS), starting in `templates/chat.html`.
- Full supplier account numbers appear in API replies, pages, the CSV export and the server log.
- Automatic decisions, duplicates and settings changes leave no audit entry.
- The chat assistant answers from six invented invoices in `src/invoices_store.py`.
- The "Upload New Invoice" button leads to a 404 page, so the owner never confirms what the AI read.
- `pytest` stops before it runs a single test.

The principle behind every decision: **the AI reads, Python decides, the owner approves exceptions, and every important action is logged.**

These things must never happen, and code must prevent each one:

1. The AI pays, approves, or changes a supplier.
2. An invoice is Autopaid while any mandatory check has failed or was skipped.
3. The same bill is paid twice.
4. A full account number or UPI ID leaves the server, except in the password-protected supplier edit view.
5. Real money moves. This project stays in test mode.
</context>

<given>
Read these before you plan anything:

- `.kiro/steering/guide_workflow.md`: the G.U.I.D.E. workflow. Follow it exactly.
- `guide-docs/guide-state.md` and `guide-docs/audit.md`: the current stage and the record so far.
- `guide-docs/audit-report.md`: the full audit, with file and line evidence. Its "Remaining work" part numbers the items 1 to 33. This prompt refers to them as "item N". Line numbers are from commit `1c02f88` and will move, so find code by function name.
- `SPEC.md`: the intended rules and data model. `handbook/payment-policy.md`: the policy text the assistant searches.
- `kit/02-SYNTHETIC-DATA-SPEC.md`: the 24-invoice demo week and its expected decisions.
- The PPT content summary and the Incursion 2027 deck, if I attached them. They show intended scope. They are not proof that anything works.

If a file above was attached to this chat but is not in the repository, save an exact copy at the path shown. Copy it with a command. Do not retype it.

What already works, so build on it and do not rewrite it:

- Login, scrypt password hashing and 24-hour sessions: `src/auth.py`.
- The login check on every data route in `app.py`.
- `week_bounds()` and `format_indian_number()` in `src/dashboard.py`.
- Exact supplier name matching: `src/supplier_matcher.py`.
- Guard, masking, dashboard and invoice-parsing tests that pass today.

If two documents disagree, the order of authority is: my written answers, this prompt, `SPEC.md`, the handbook, then the README. Tell me about the conflict. Do not settle it silently.
</given>

<task>
Complete MunimAI in eight modules, in this order. Work on one module at a time, and take each one through every G.U.I.D.E. stage. Do not start a module until I have approved the Finish of the one before it.

### Module 1: Decision rules (items 1 and 2, and part of 3 and 5)

**Unit A, a test suite that can be trusted**
- Make `pytest` finish offline. In `tests/conftest.py`, before anything imports the app, set `GEMINI_API_KEY` to an empty string and point the database at a temporary file. `load_dotenv()` does not replace a variable that already exists, so this keeps my real key out of the tests.
- Let `get_db_path()` read an optional `MUNIMAI_DB_PATH` variable. No test may touch `munimai.db`.
- Run live tests only when `RUN_LIVE=1`. Mark the four tests in `test_scope.py` and the three key-dependent tests in `test_agent.py` as live.
- Repair tests that are themselves wrong: outcome words are `autopaid`, `waiting_for_review` and `blocked`; `verify_password` takes the password first; supplier matching is exact. Make the stand-in embeddings the same on every run, because `test_search_relevance` passes only about half the time.
- Remove `tests/test_links.py`. `src/links.py` no longer exists, and password re-entry replaced signed links. Name this removal in the execution plan so that I can approve it.
- Create `check.py`. It prints one PASS or FAIL line each for: all Python files compile, offline tests pass, no key-like text in tracked files (print file names only), and the forbidden hostname does not appear in application code.

**Unit B, one decision engine**
- `decide_payment()` runs every check and saves every result. The first failure in this order decides: fail-safe, `PAY-002` duplicate, `PAY-001` supplier, `PAY-006` bank details, `PAY-003` order, `PAY-004` budget, `AUTO-001` auto-pay.
- Autopaid is possible only when all of them pass. No order, or an order outside tolerance, means hold.
- Read `autopay_limit`, `tolerance_pct`, `tolerance_abs` and `confidence_threshold` from the `shop` row. The engine currently reads the wrong name, `auto_pay_limit`, and gets 0. Note that `tolerance_pct` is stored as a fraction (`0.01` means 1%), while some fallback values in `app.py` use `5.0`.
- Hold zero, negative and not-a-number amounts, and future dates.
- Suspicious words are those in the handbook: "urgent", "pre-approved" and "skip checks". Remove the order-number patterns, because honest invoices print a PO number.
- Nothing except `decide_payment()` may decide. Remove the approval loop from `POST /api/settings/autopay`. Send unknown suppliers and bank mismatches through the engine too.
- Keep the function pure: no AI, database, file or clock inside it.

Confidence does not exist until Module 2, so after Module 1 every invoice is held. That is safe and expected.

### Module 2: Reading and matching (items 3, 4, 12, 19 and 20)

**Unit A, invoice reading**
- Ask Gemini for `confidence` (0 to 1) and for any free text on the invoice, store both, and pass both to the engine. Treat a missing confidence as 0.
- Fix PDF reading. `genai.types.Part` and `genai.types.Blob` are probably absent from the pinned library. Check the installed package, then use a form it accepts, such as a dictionary with `mime_type` and `data`.
- Convert Devanagari digits to 0-9 in code for dates, amounts and invoice numbers. Do not rely on the prompt alone.
- Keep an unreadable or incomplete invoice as a held record with its file. Today it is deleted.
- Keep the model name in one constant. Remove the second Gemini call that writes a description nobody sees.

**Unit B, order matching**
- Use one matching function: same supplier, closest total within tolerance, then nearest date. Today a Rs 12,000 bill is linked to a Rs 12,600 order although an exact one exists.
- Track which orders are already billed, following my answer to question 4.
- Create `data/payments.csv` with invented history for six suppliers. Leave two suppliers new.
- Remove the broken update to the missing `updated_at` column.

### Module 3: Payment records (items 6, 7, 9, 13, 14 and 28)

**Unit A, duplicates and the audit trail**
- Compare invoice numbers after removing case, spaces, hyphens and slashes. Also compare supplier, amount and exact date. A different bill for the same amount on the next day is not a duplicate.
- Catch duplicates from unknown suppliers by cleaned-up name.
- Enforce it in the database with a unique rule, so that of two uploads at the same moment only one is accepted.
- Keep a duplicate as a visible Blocked record. Do not delete it.
- Reject changes an invoice to rejected. It never deletes a row, and it refuses a paid invoice. Re-uploading a rejected bill must be noticed.
- Create `src/audit.py` with one function and one table for: login, failed login, logout, upload, extraction, every decision, duplicates, approval, rejection, supplier changes, viewing full bank details, order changes and settings changes. Block updates and deletes on that table with database triggers. Show all events on the Audit page.

**Unit B, the simulated payment**
- Create `src/gateway.py`, a mock with no network code. `pay(payee, amount, key)` returns an ID that starts with `TEST-`, refuses the same key twice, and can be told to fail for a test. Build the key from supplier and cleaned-up invoice number.
- Payment, `payments` row, invoice status, `paid_at` and audit entry succeed together or not at all, in one transaction.
- Compare times as real times in Asia/Kolkata. Existing stored times are UTC. A payment at 02:00 on Monday must count in the new week.
- Count the weekly total following my answer to question 5.
- Turn on foreign keys. Add a small, repeatable upgrade step for an existing `munimai.db`, and copy the file before changing it.

### Module 4: Security (items 5, 8, 10 and 24 to 27)

**Unit A, what leaves the server**
- Insert all data into pages as text. Fix `chat.html`, `suppliers.html`, `orders.html`, `audit.html`, `invoice_result.html` and the `|safe` filter in `invoice_detail.html`.
- Mask bank details in one shared function. Remove full numbers from the upload reply, mismatch reasons, pages, exports and logs. Clean up reasons already stored in the database.

**Unit B, what enters the server**
- Ask for the password again when the budget or auto-pay limit changes, and log the change.
- Give HTTP 400 for bad input. Text, `NaN` and negative values in settings currently cause HTTP 500 or break the dashboard.
- Limit upload size, slow down repeated wrong passwords, and set `SameSite` on the cookie. Set `Secure` when the site uses HTTPS.
- Turn debug mode off by default. Remove the open `/test-api` page.

### Module 5: Owner review (items 11, 15 and 33)

This module needs short user stories, with the shop owner as the only persona.

- Build the `/upload-invoice` page. The owner sees what was read, corrects it, picks a supplier when none matched, and confirms. Upload from chat goes to the same step. Only the owner sets `owner_confirmed`, and no decision runs before that.
- The review page shows every failed check in plain words, such as "Over this week's budget by Rs 2,300".
- Approve needs the password and runs the checks again with current data. A duplicate can never be approved.
- Show Blocked and Rejected invoices in their own tabs. Fix the status badges and the "Failed to load order details" panel.

### Module 6: Pages and dashboard (items 16, 17, 21 and 30)

- Make Add, Edit and Deactivate work on the Suppliers page. The form currently calls a route that does not exist. Check for blank names and a valid IFSC format.
- Add create and edit forms to the Orders page. Refuse unknown suppliers.
- Remove every invented number from the dashboard: the fixed "+28.5%", the fixed 100% compliance, the "average per week" that divides by four, and the matching accuracy that reads 100% when empty. Show a real calculation or nothing.
- Fix "fraud prevented", which shows the amount plus one, and the empty rules panels.
- Make exports respect the chosen week, and handle `=` and `<` in names safely.

### Module 7: Assistant and policy search (item 18)

- Replace the invented invoices with masked, read-only data from the database: invoices, this week's budget and supplier names.
- Rewrite the handbook to match the engine exactly, including `PAY-006`. Refresh it when settings change.
- Store policy vectors in `policy_rules`, and create them again only when the text changes. Ignore poor matches.
- Show a rule ID as a citation only if the search returned it.
- Refuse "Pay Sharma Traders 5000", "Approve the payment", "Please settle INV-1001", account numbers written with spaces, and the same requests in Hindi and Marathi. Allow "What do I need to pay this week?". Point refusals to the Invoices page, not to an inbox.
- The guard is only a pattern check. The real protection is that the assistant has no function that can pay, approve or edit. Test that.

### Module 8: Evidence and documents (items 22, 23, 29 and 32)

**Unit A, measure it**
- Build the 24-invoice demo week with labels, in English, Hindi and Marathi, including PDFs. Save each reading so that the check can be repeated without calling Gemini.
- Print matching accuracy, rule compliance, frauds and duplicates caught against a simple manual baseline, and time per invoice.
- Add a test for every route in `app.py` that still has none.

**Unit B, make every claim true**
- Correct `README.md`, `SPEC.md`, `HOW_MATCHING_WORKS.md`, `SECURITY_IMPROVEMENTS.md` and `PPT_SUMMARY.md`. The app uses scrypt, not bcrypt. It uses hand-written CSS, not Tailwind. The owner is Meera Gupta. Quote the exact model name. Delete any number that was not measured.
- Replace the example `APPROVAL_SECRET` value in the three `kit/MODULE-5-*.md` files with a placeholder.
- Write `guide-docs/deck-corrections.md`: slide number, wrong claim, correct wording.
- List unused files, tables and packages, and ask me before removing any of them.
</task>

<rules>
- **No application code** in a module until I have approved its requirements, execution plan and code generation plan in writing.
- **Versions are fixed.** Do not change `uv.lock` or any version in `pyproject.toml`, and do not add a package. Install with `uv sync --frozen`. If something cannot be done with the pinned versions, stop and tell me. `python-magic-bin` has no Linux build, so if the install fails for that reason, report it and wait. Item 31 stays open, because fixing it means changing the lockfile.
- **Secrets.** Never open, print or search `.env`. Never write a key, password or full bank number into a file, a log or this chat. Use only invented data.
- **No live Gemini call without my approval.** Say first how many calls you will make and why. The code still sends `temperature` to `gemini-3.5-flash-lite`, and Google's guide says to remove it, so test that in the first approved call.
- **No payment network code**, real or sandbox.
- **Tests first.** Write each module's tests in `tests/test_moduleN.py`, run them, and show me that they fail for the right reason before you write the code. After I approve them, do not weaken, skip or delete a test to make it pass. If a test is wrong, stop and explain.
- **Real output only.** Quote what the terminal printed. If you no longer have it, run the command again.
- **Protect my data.** Never delete `munimai.db`, `uploads/` or `receipts/`. Ask before deleting any other file.
- **Use `127.0.0.1`** in code, documents and messages. Never use the word form of that address.
- **Stay in scope.** Voice, cash-flow reminders, real UPI or Razorpay, WhatsApp, email, several shops, GST and Tally are out. Suggest extras in one line at Finish.
- **Small changes.** Move code out of `app.py` only where the module needs it. Do not redesign pages.
</rules>

<success_criteria>
Each item needs real output that you have just printed. Every module also needs `uv run pytest` and `uv run check.py` to pass, with no API key and no network.

**Module 1**
1. `uv run pytest` finishes with 0 failed and 0 errors, and live tests are skipped.
2. With the budget at Rs 1, a matched Rs 12,750 invoice is held by `PAY-004`.
3. An invoice with no order is held by `PAY-003`, even when every other check passes.
4. Saving the auto-pay limit changes no invoice.
5. There is one test per rule, one per boundary (exactly at the limit, and one paisa over), and one for each neighbouring pair of rules.

**Module 2**
1. A Rs 12,000 Sharma Traders bill links to `PO-001`, not `PO-021`.
2. A clean bill within every limit, from a supplier with history, is Autopaid by `AUTO-001`.
3. Confidence 0.79 is held and 0.80 passes.
4. A bill dated `२०२४-०१-२०` with amount `१२०००` is read as 2024-01-20 and 12000.
5. The first live call reads one PDF correctly. This needs my approval.

**Module 3**
1. `KG/2024/0892`, `KG-2024-0892` and `kg/2024/0892 ` are treated as one bill.
2. Two uploads at the same moment give exactly one accepted invoice.
3. Two genuine Rs 2,500 dairy bills on consecutive days are both kept.
4. One Autopaid invoice gives one payment row, one `TEST-` ID and one audit entry. A forced gateway failure gives none of them.
5. Updating or deleting an audit row fails.
6. A payment at 02:00 on Monday, India time, counts in the new week.

**Module 4**
1. In a real browser, a script placed in the supplier name shows as text, and the budget does not change.
2. A search of every reply, page, export and log finds no full account number outside the edit view.
3. A budget change with a wrong password gives HTTP 401. Text, `NaN` and negative values give HTTP 400.

**Module 5**
1. "Upload New Invoice" opens a working page, and no decision exists before the owner confirms.
2. Approving a bill that has gone over budget since it was held shows the new failed check.
3. A duplicate cannot be approved, and a paid invoice cannot be rejected.

**Module 6**
1. Adding, editing and deactivating a supplier, and adding an order, all work in the browser and appear on the Audit page.
2. With known test data, every dashboard number equals the value worked out by hand in the test.

**Module 7**
1. A question about a real invoice returns its real status, using a stand-in model.
2. An invented rule such as `PAY-099` is never shown as a citation.
3. Every refusal example makes 0 AI calls. "What do I need to pay this week?" is answered.

**Module 8**
1. The demo-week report prints all four measures, and lists every wrong decision. A wrongful Autopaid is a critical failure.
2. Every claim in the README names a file, a test or a measurement.

**The whole project is complete when** one browser run shows this story, in order: a clean invoice is paid in test mode, its copy is blocked, a wrong amount is held, changed bank details are held, the weekly budget stops a payment, the owner approves one and rejects one, the assistant explains a hold and cites the right rule, and the Audit page lists all of it.
</success_criteria>

<how_we_work>
Follow the G.U.I.D.E. workflow in `.kiro/steering/guide_workflow.md` for every module: Start, Requirements, User stories (Module 5 only), Execution plan, Code generation plan, Code and test run, Finish. **Stop after every stage** and wait for my written answer. "Approved" moves you to the next stage only.

**First, before Module 1**
1. Check `guide-docs/guide-state.md` against the files that really exist, and correct it.
2. Save this prompt at `guide-docs/completion-prompt.md`. Create `CLAUDE.md` in the project root with the three lines below, so that a new or shortened session still knows the rules:

   ```
   @.kiro/steering/guide_workflow.md
   @guide-docs/completion-prompt.md
   Before any work, read guide-docs/guide-state.md and continue from the stage it records.
   ```
3. Append this message to `guide-docs/audit.md`, quoted in full. Copy it from the saved file with a command. Never rewrite the earlier entries.
4. Run `uv sync --frozen` and the current tests, and record the real result as the starting point.
5. Tell me in three or four lines what you found and what comes next. Then stop.

**Questions**
Write them to `guide-docs/discover/requirements/requirement-verification-questions.md` in the workflow's format, with options A to D, "Other", your recommendation and an `[Answer]:` line. List your assumptions below them. Ask these six in Module 1, because they shape the whole project. I have not answered them yet, so do not treat the recommendation as my answer:

1. Must every check pass before Autopay? (Recommended: yes.)
2. What happens to an invoice with no matching order? (Recommended: hold.)
3. What does Autopaid do? (Recommended: record one simulated payment with a `TEST-` ID.)
4. Can one order be billed more than once? (Recommended: no. One accepted invoice closes the order, and a later bill is held.)
5. Do held invoices count towards the weekly budget? (Recommended: yes, as `SPEC.md` says, so held bills cannot overspend the week.)
6. How much should I test by hand at each module? (Recommended: automated tests, plus one short browser check per module.)

In later modules, ask a question only if the answer changes what you build, and never more than six per stage.

**The module checklist** is that module's list in `<success_criteria>`, plus these five:
- Only files named in the approved plan changed (`git diff --stat`).
- `uv.lock` and `pyproject.toml` versions are unchanged.
- `uv run pytest` and `uv run check.py` pass.
- `guide-docs/audit.md` has an entry with my exact words for every message, each with a real timestamp.
- The key check on staged files prints nothing.

At every stop, show each item that applies to that stage as PASS or FAIL, with the quoted line or output that proves it. Mark the others "not yet". Do not write only "all PASS".

**Between modules**
After I approve a Finish, copy that module's `guide-docs/discover/` and `guide-docs/build/` into `guide-history/module-N/`, then start the next module with those two folders empty. Never change an existing folder in `guide-history/`. Keep one `audit.md` and one `guide-state.md` for the whole project. Commit only when I ask, with the message I give.

**If a step fails**, read the error, explain the cause in one or two sentences, fix it inside the approved plan, and run it again. If the fix needs a change to the plan, stop and ask.

Start now with the five steps under "First, before Module 1". Do not write application code.
</how_we_work>
