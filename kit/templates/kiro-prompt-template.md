# The module prompt (paste-into-Kiro) template

Every module page has exactly one fenced prompt with these seven blocks, in this order. Fill the `{{...}}` parts.
Keep it short enough that the student can read all of it. Name every given file, and say which functions are the student's.

```
<role>
Act as a careful Python engineer pairing with me. I am a student learning {{the module's concept}}, so explain your choices in plain words as you go.
</role>

<context>
MunimAI is a help desk for small-shop owners that runs on my laptop. {{What already works, in two sentences, ending at the module's entry point, e.g. "every message reaches handle(message, asker) in handler.py".}}

{{What this module adds, and WHY it matters in terms of the product's safety, in two or three sentences. State the thing that must never happen.}}
</context>

<given>
These files are given and already work. Read them before you plan, and use them as they are:
- `{{file}}`: {{what it does}}. Only {{function}} is yours.
- `tests/test_module{{N}}.py`: the tests your work must pass. They need no key. They are locked: don't change them. If you want an extra test, add it in a new file.
</given>

<task>
Fill {{n}} function(s), as their docstrings describe:
1. `{{function}}` in `{{file}}`: {{one line}}.
</task>

<rules>
- {{The 3 to 6 rules that decide correctness: the boundaries, the order, "plain Python, no AI call".}}
- Don't change the given helpers. Keep any pinned library at the pinned version; if you think a version is wrong, check the package index rather than your memory.
- Keys stay in `.env`; never print them.
</rules>

<success_criteria>
The module is done when all of these are true, each shown with real output you have just printed:
1. `uv run pytest tests/test_module{{N}}.py` passes.
2. {{an `ask.py` command whose output proves the behaviour}}
3. {{a command that proves the guardrail, e.g. a refusal with no AI call}}
4. `uv run check.py` passes every line.
</success_criteria>

<how_we_work>
Follow the classroom G.U.I.D.E. workflow in `.kiro/steering/`. Before you write the requirements, ask me your questions in the questions file, and list any assumptions you are making. This module has one deliverable, {{the pieces}}; suggest anything more at the end in one line instead of building it.
</how_we_work>
```

## Rules for writing a good module prompt

1. **One deliverable per module.** If you can't say it in one line, split it (that is why FinnacleDesk has 3a and 3b).
2. **The tests are written first and locked.** The prompt says so.
3. **Success criteria are commands with expected output**, never "it works".
4. **Say what must never happen** in `<context>` (a made-up source, a payee changed through chat, an AI-made payment).
5. **Pin versions** the prompt depends on, and tell Kiro to verify on the package index.
