# Module {{N}} checklist: {{title}}

The five section names are fixed: the workflow tells Kiro to check each stage against the section with the stage's name.

## Requirements
- [ ] **Must** {{what the module delivers, as an observable fact}}.
- [ ] **Must** {{the correctness rule}}.
- [ ] **Must** {{the guardrail: what must never happen, enforced in code}}.

## Execution plan
- [ ] **Must** Only `{{files}}` change, plus any extra test file of your own.
- [ ] **Must** The given parts are not changed: {{list}}, and the locked test file `tests/test_module{{N}}.py`.

## Code generation plan
- [ ] **Must** {{one line per tricky decision, e.g. "uses the given RULE_ID_PATTERN; text stops at the next heading"}}.

## Code and test run
- [ ] **Must** `uv run pytest tests/test_module{{N}}.py`: all passed (quote the summary line).
- [ ] **Must** {{`uv run ask.py ...` proving the behaviour}}.
- [ ] **Must** `uv run check.py`: every line PASS.

## Finish
- [ ] **Must** The key check on staged files, printing file names only: `git diff --cached --name-only | xargs grep -lsE "AIza[0-9A-Za-z_-]{30}|AQ\.[0-9A-Za-z_-]{30}|lsv2_[a-z]{2}_"` finds nothing.
- [ ] **Must** `guide-docs/audit.md` starts with the full module prompt, quoted exactly, and has an entry with the student's exact words for every message they sent.
- [ ] **Must** Every timestamp in `audit.md` came from running `date -u` at the time.
