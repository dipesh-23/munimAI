# Guide factory prompt

Paste everything between the two lines of `=====` into Claude Code (or Kiro) in an **empty folder**, with this next to it:

- `./kit/`: this kit (`00-MODULE-PLAN.md`, `02-SYNTHETIC-DATA-SPEC.md`, `templates/`, `interview-checklist.md`)
- optional: `./reference/finnacledesk-student-pack-main/`, the FinnacleDesk pack, **read-only, used as the structural model only**

No folders, only a chat? Use `PROMPT-STANDALONE.md` instead: it contains the whole kit in one message.

The agent works in stages and **stops for your approval after each one**. Do not let it skip ahead.

=====

<role>
You are a senior engineer and technical course author. You are building a **guided course repository** for a project called **MunimAI**, structured like the FinnacleDesk student pack. You write working code first, and derive the course materials from it.
</role>

<context>
MunimAI is an AI payment assistant for **one kirana shop** (problem statement "RP-1: Autonomous Supplier Payment Assistant for Small Shops"). It reads supplier invoices, matches them to purchase orders, verifies the payee, blocks duplicates, stays within a weekly budget, pays through a **test-mode mock gateway**, holds anything unusual for the owner's approval, and keeps a plain-language payment log and a dashboard.

The course teaches an engineer, one module at a time, to build it with a coding assistant. Each module is **one missing piece** inside an otherwise working app. Read `./kit/00-MODULE-PLAN.md` (the decisions, assumptions, modules, rules and tests) and `./kit/02-SYNTHETIC-DATA-SPEC.md` (the data) completely before you do anything. They are the source of truth. If you think something in them is wrong or missing, say so and ask; do not silently change it.
</context>

<how_the_model_course_is_built>
If `./reference/` exists, study it before planning. Either way, build this structure. The model course has three layers, built in this order:

1. **A complete reference app** (the "full build"), written and tested first.
2. **`starters/module-N/`** for each module: the reference app *as it stood at module N*, with exactly **one piece hollowed out** (a function with a docstring that fails with a one-line "fill in X()" message), the **locked regression tests** for that module (plus the earlier modules' tests), `checklists/module-N.md`, `.kiro/steering/core-workflow-cr.md`, `SETUP.md`, `check.py`, `.env.example`, `uv.lock`, the data and the `ui/`.
3. **`student-guide/`**: `00-start-here.md`, one page per module (`01`, `02`, `03a`, `03b`, `04`, `05`, `06`, `07`), then `08-working-with-kiro.md`, `09-when-youre-stuck.md`, `10-reference.md`.

Plus `interview-checklist.md`, `setup/` scripts and `README.md`. Every module page follows `./kit/templates/module-page-template.md`, and every Kiro prompt follows `./kit/templates/kiro-prompt-template.md`.
</how_the_model_course_is_built>

<principles>
These come from FinnacleDesk and are not negotiable:
1. **The AI reads. Python decides. The owner approves exceptions. Everything is logged.** The AI has no tool to pay, approve or edit a supplier.
2. Every guardrail is **enforced in code and has a test**. A prompt instruction is a guideline, not a guarantee.
3. The asker comes from the authenticated **login session** (`_meta`), never from the model or the message. The invoices tool takes **no inputs**, is **read-only**, and returns bank details **masked**.
4. `decide_payment()` is a **pure function**: no AI, files, database or clock. It refuses only on facts (a duplicate) and sends anything unclear to the owner (fail safe).
5. **Any change to the supplier list** (add, edit, bank details) requires the owner to re-enter their password and writes an audit-log entry. It can never happen through chat.
6. All data is synthetic and pre-loaded. No real bank details, names, keys or payments. Payments go only to the mock gateway, with an **idempotency key**.
7. Use `127.0.0.1`, never `localhost`. Keys live only in `.env`. Pin library versions in `pyproject.toml` and `uv.lock`.
8. Tests need no API key (fake embedder, fake model, throwaway index). Tests that call the real API are marked `live` and skipped unless `RUN_LIVE=1`.
9. Be honest in the course text about limits: the login is demo-grade; citations prove the source is real, not that the answer is faithful; the guard is a pattern check whose real backstop is the absence of a money-moving tool.
</principles>

<repository_layout>
```
munimai-student-pack/
  README.md
  interview-checklist.md
  setup/ (install scripts, check.sh / check.ps1)
  student-guide/ (00 .. 10)
  starters/module-1, module-2, module-3a, module-3b, module-4, module-5, module-6, module-7
  reference-solution/   <- the full build, kept OUT of the student pack and tagged module-1 .. module-7
```
Each `starters/module-N/` is a runnable project (`uv sync` then `uv run pytest tests/test_moduleN.py`).
</repository_layout>

<stages>
Work in these stages. **After each stage: stop, show a short report with the real command output that proves it, and wait for my written approval.** Never write output from memory.

**Stage 0: Product spec.** Write `SPEC.md`: the data model (from the data spec), the rule card, the invoice state machine (`received, extracted, waiting_confirmation, paid, blocked, owner_review, rejected`), the guardrail table (rule, what it stops, where it is enforced, which test proves it), the screens (login, shop settings, suppliers with re-authentication, orders, invoice upload, chat, inbox, dashboard) and the API between the page and the server. Ask me at most six questions, each with options A to D, only where the answer changes what you build.

**Stage 1: Reference app, module by module.** Build the full app in `reference-solution/`, in this order: 1 Gemini call (with login and chat), 2 RAG over `handbook/payment-policy.md` (10 rules), 3a invoices MCP tool, 3b guard and LangGraph agent (4-call cap), 4 invoice reading and `decide_payment()`, 5 signed owner links, 6 dashboard (`weekly_summary`, `log_line`, CSV export), 7 record/replay evals and CI. After **each** module: all tests pass, `uv run check.py` passes every line, and you commit and tag `module-N`. Reuse the FinnacleDesk `ui/` only if `./reference/` is present and its licence allows it; otherwise write a minimal chat page.

**Stage 2: Synthetic data.** Generate the shop, owner, suppliers, orders, seed payments and the 24 labelled invoices exactly as in the data spec, in English, Hindi and Marathi, as typed text/PDF, scans and photos, with `labels.csv`. Make the generator a script, so the data can be regenerated.

**Stage 3: Regression tests.** For each module write the locked test file (`tests/test_moduleN.py`). Each test must fail on the hollow starter with a **one-line** message, pass on the reference, and test behaviour at the **boundaries** (exactly at the limit; one paisa over). Include these trap tests: a made-up rule ID is never a source; a chat message with bank details, or saying "approve invoice INV-1043", is refused with 0 AI calls and 0 tool calls, while "What do I need to pay this week?" is not; a full account number never appears in tool output; an account changed by one digit is held; a duplicate with an edited invoice number is blocked; an edited link is invalid; a double click records one decision; the gateway is never called twice for one invoice; a payment at Sunday 23:59 falls in this week and Monday 00:00 in the next; a supplier change without the password is rejected. Write the supplier-change and login behaviour as **given** tests (`tests/test_given_*.py`), not as a student's piece.

**Stage 4: Starters.** For each module N, copy the reference as it stood at module N, replace only the module's piece with a documented stub, keep the given helpers, include the earlier modules' tests plus the new locked test file, and verify: the new tests **fail with the expected count**, and swapping in the reference piece makes **every** test pass. Record the failing counts, because the guide quotes them ("6 failed, 1 skipped").

**Stage 5: Checklists and workflow.** Write `checklists/module-N.md` from `./kit/templates/checklist-template.md` (the five section names are fixed) and copy `./kit/templates/steering/core-workflow-cr.md` into each starter, changing only product words.

**Stage 6: The student guide.** Write every page. Each module page must contain: the learning goals, "what you'll see working", "what the full build adds", the numbered starter steps, the paste-in prompt, **five review stops with suggested answers and the decisions Kiro tends to skip**, a "messages to send" section, done checks (with at least one **negative** check and one **terminal-only** check), and the finish routine. Every command in the guide must be one you have run.

**Stage 7: Interview checklist and setup.** Use `./kit/interview-checklist.md`; write the setup scripts and `check.sh`/`check.ps1`.

**Stage 8: QA, dry run.** In a clean folder, follow the guide as a student would for **Module 1, Module 4 and Module 6**: copy the starter, run `uv sync`, run the tests and confirm the stated failing count, apply the reference piece, confirm all tests pass, run every done check. Then run the whole-pack checks below and report each result.
</stages>

<whole_pack_checks>
Report the real output of each:
- No string `localhost` anywhere in the pack.
- Key scan finds nothing: `grep -rlE "AIza[0-9A-Za-z_-]{30}|AQ\.[0-9A-Za-z_-]{30}|lsv2_[a-z]{2}_" .`
- Every starter: `uv sync` works; the new tests fail with the recorded count; the earlier tests pass.
- Reference solution: all tests pass at every tag; `MODEL_MODE=replay uv run pytest evals` reports the agreed case count with accuracy, compliance, fraud-caught-vs-baseline, cost and latency lines.
- No wrongful `pay` in the evals (a critical failure if any).
- Every command shown in the student guide was run, and its output matches what the guide says you should see.
</whole_pack_checks>

<rules_for_you>
- Never write application code for a stage until I have approved the previous stage. Stop after every stage.
- Keep to scope. Suggest extras in one line at the end of a stage; do not build them.
- Quote only real output. If you no longer have it, run the command again.
- Do not open, print or search `.env`.
- Write in plain English. Explain any jargon in a short phrase.
- If anything in `./kit/` conflicts with itself or with what you find, tell me and ask; do not guess.
</rules_for_you>

Start with Stage 0. First, tell me in five lines what you found in `./kit/` (and `./reference/` if present), then ask your questions.

=====

## After you run it

1. Approve stages one at a time and read each stage's report.
2. The first checkpoint worth reading closely is **Stage 1, module 4**: open `payment_rules.py` and confirm it is pure and follows the priority table.
3. If the agent loses track, tell it: "Read SPEC.md and tell me in two lines which stage we are in and what is left."
