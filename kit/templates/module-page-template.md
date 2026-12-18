# Module {{N}}: {{title}}

> **How this module works:** you start from the Module {{N}} **starter**. {{What already works}}. {{What is missing, in one sentence}}. You build it with Kiro, and our tests tell you when it is right.

> **What you'll learn**
> - **{{Concept 1}}:** {{one-sentence plain definition}}.
> - **{{Concept 2}}:** {{...}}.
> - **{{Concept 3}}:** {{...}}.

**What you'll see working at the end:** {{two or three concrete chat-page or terminal results}}.

**What the full build adds** (your facilitator shows it): {{features not taught}}.

## 1. Get the starter

**Kiro credits:** about {{n}} on the course model.

### If you have a MunimAI project from the last module
1. Stop the desk. 2. `cd` into the project. 3. `git status` clean and `git tag` lists the last module.
4. `git -C ../MunimAI-Student-Pack pull`. 5. Close all editors in Kiro.
6. Move last module's notes: `git mv guide-docs guide-history/module-{{N-1}}`.
7. Replace files with the starter (`rsync`/`robocopy` commands, excluding `.git`, `.env`, `.venv`, data folders, `interview-checklist.md`, `guide-history`).
8. `git add -A` then `git commit -m "Start Module {{N}} (given starter)"`.

### If you are starting here with no project
Follow page 01, section 1, but copy `starters/module-{{N}}`.

### Then, in both cases
1. `uv sync`. 2. `uv run pytest tests/test_module{{N}}.py` and **see "{{x}} failed"**. 3. Start a new Kiro chat.

**Check before you paste the prompt:** a table of (check, what you should see) including `git status`, the folder contents, `ls .kiro/steering`, the failing-test count, and an empty Kiro chat.

## 2. Start Kiro
The prompt from `templates/kiro-prompt-template.md`, filled in.

## 3. Review at each stop
Open the named file, read Kiro's PASS/FAIL list against `checklists/module-{{N}}.md`, spot-check two PASS items, then send the matching fix message or `Approve and continue.`

- **Stop 1: questions** (`requirement-verification-questions.md`). Give a **suggested answer for each likely question**. List the **decisions Kiro tends to skip** and tell the student to write them into an answer.
- **Stop 2: requirements.** What the file must say. A ready follow-up question if a point is missing.
- **Stop 3: execution plan.** Which files may change; the message to send if Kiro touches a given file.
- **Stop 4: code generation plan.** The one decision to find; a ready follow-up question.
- **Stop 5: code and test run.** "Trust your terminal, not Kiro's report."

## 4. If something goes wrong: messages to send
One block per known failure, each with the exact message to paste. Always include: Kiro changes a given file; Kiro changes the locked tests; Kiro says it is done but shows no output; Kiro has lost track (re-read `guide-state.md` and `audit.md`).

## 5. Done checks
A table: `# | Do this | You should see`. Include a **negative check** (the thing that must be refused or must not appear) and one **terminal-only check** for what the chat page hides.

## 6. Finish Module {{N}}
Ask Kiro to update `guide-state.md` and `audit.md`, run the key check on staged files, and commit with a given message. Then: `git status` clean, `git check-ignore .env`, `git tag -a module-{{N}} -m "..."`, `git push` and `git push --tags`, and add two or three sentences to `interview-checklist.md` for the questions this module answers.
