# Your interview checklist (MunimAI)

Eight questions an interviewer is likely to ask about a project like this. At the end of each module, fill in the rows
that module covers, **from your own build**: the file that does it, what you saw in a done check, and one number from the steps under
a reply or from LangSmith.

Say which parts you built and which were given: "I built `decide_payment()`; the facilitator's full build adds voice and export" is a strong, honest answer.

| # | The question | Modules | What to point to |
|---|---|---|---|
| 1 | Walk me through your architecture. Why this many parts? | 1, 3a, 3b, 6, 7 | Chat page, server, `handle()`, the agent and its two tools; what you would not add, and why |
| 2 | How do you know the AI's answer is right? | 2, 7 | The rule ID from the search; the code that removes a made-up rule ID; the eval report |
| 3 | What is the agent not allowed to do, and how is that enforced? | 3a, 3b, 4, 5 | Read-only invoices tool with no inputs; refusal of pay, approve and bank-detail messages before any AI call; the 4-call limit; **no tool that pays, approves or edits a supplier**; `decide_payment()`; the owner's signed approval; password re-entry for supplier changes |
| 4 | What happens when the model's API fails or limits you? | 1 | Three tries with a growing wait, then an apology |
| 5 | What data goes to the model, and should it? | 1, 3a, 4 | Made-up data only; keys in `.env`; account numbers masked before they reach the model; the asker taken from the login session, never the message |
| 6 | Which data structure or algorithm does your system rely on, and why? | 2, 3b, 4, 5 | See the table below |
| 7 | What does one invoice cost, and how slow is it? | 1 to 4, 7 | Tokens and seconds under a reply; the cost and latency lines in the eval report |
| 8 | What did you build, and how did you work? | All | Git tags, the piece built per module, Kiro's notes in `guide-history`, one recommendation you rejected |

## The data structures and algorithms in your build (question 6)

| Module | Where | What it is | Why it matters |
|---|---|---|---|
| 1 | Retries | Exponential backoff | Gives a busy service room to recover |
| 2 | Policy search | Vectors compared by similarity, top-k | Finds meaning, not matching words |
| 2 | Rule-ID check | A set of IDs the search returned | One-step membership check |
| 3b | The agent | A graph: model step, tool step, edge that checks limits | A fixed, testable path that cannot loop forever |
| 3b | The guard | A pattern match on bank-detail and approve/pay commands, before any AI call | Nothing typed in chat can change a payee or approve a payment |
| 4 | Rule card | A decision table read from a file | A limit changes without a code change |
| 4 | Duplicate check | A set of normalised (supplier, invoice no) and (supplier, amount, date) keys | Each check is one lookup however many payments exist |
| 4 | Payment idempotency | A unique key per invoice | A retry can never pay twice |
| 5 | The invoice's life | A state machine: waiting, then paid or rejected | No step can be skipped |
| 6 | The weekly total | A half-open time window, Monday 00:00 up to but not including the next Monday, in IST | Every payment lands in exactly one week, with no gap or overlap |
| 5 | Exactly once | One conditional UPDATE plus a signed link | The first click wins; an edited link is refused |

## Honest limits to be ready for

- The login is demo-grade (a dummy account, hashed password, session cookie). A real system adds password reset, rate limits, and one-time codes (OTP), and binds each approval link to the owner.
- Citations show the source is real, not that the answer is faithful to it; money decisions do not depend on the answer text.
- Payments run in test mode only.

## Your notes

1.
2.
3.
4.
5.
6.
7.
8.
