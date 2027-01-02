# MunimAI

**A supplier payment assistant for a small Indian shop. The AI reads the bill, seven fixed checks decide, and the owner approves the exceptions.**

![The result page: what the AI read, the seven checks and the decision](docs/screenshot.png)

## The problem

A small shop gets supplier bills on paper, as photos and as PDFs, in English, Hindi and Marathi. The owner checks each one by hand, between customers. An edited copy, a changed bank account or a wrong amount is easy to miss, and money that has left is hard to get back.

MunimAI reads each bill and pays only the routine ones by itself. Everything unusual waits for the owner, with the reason in one plain sentence. "Munim" is the Hindi word for a shop's bookkeeper.

## How it works

```mermaid
flowchart LR
    A[Bill: photo or PDF] --> B[Gemini reads it<br/>English, Hindi, Marathi]
    B --> C{Seven checks<br/>in plain Python}
    C -->|all seven pass| D[Autopaid<br/>one test payment]
    C -->|a check fails| E[Waiting for the owner]
    C -->|billed before| F[Blocked<br/>can never be approved]
    E -->|Approve, with password| G[Paid by the owner]
    E -->|Reject, with password| H[Rejected]
    D --> I[(Audit trail<br/>cannot be changed)]
    E --> I
    F --> I
    G --> I
    H --> I
```

All seven checks always run, and every result is saved. The first one that fails, in this order, decides:

| Check | Question | If not |
|---|---|---|
| `FAIL_SAFE` | Can every needed detail be read? | Wait |
| `PAY-002` | Is this bill new? Case, spaces, hyphens and slashes in the number do not matter, and the same date and amount count as a copy. | Block |
| `PAY-001` | Is the supplier known and active? | Wait |
| `PAY-006` | Are the account number, IFSC and UPI ID the ones on file? | Wait |
| `PAY-003` | Does it match an open purchase order, within 1% or Rs 50? | Wait |
| `PAY-004` | Does it fit into this week's budget, together with the waiting bills? | Wait |
| `AUTO-001` | Is it a clear bill within the auto-pay limit, from a supplier paid before, without words such as "skip checks"? | Wait |

The one exception: a bill that the owner rejected before waits when it comes back, and is not blocked.

- **The AI has no power to pay.** It reads bills and answers questions. Only `src/decide_payment.py` can choose Autopaid, and it contains no AI, no database and no clock.
- **One bill, one payment.** Unique rules in the database refuse a second payment, also when two uploads arrive at the same moment.
- **The assistant only reads.** It explains decisions from the saved checks, in English, Hindi or Marathi, over a read-only connection. It refuses "Pay Sharma Traders 5000" before any AI call.
- **Bank details are masked** on every page, reply, export and log.

## Run it

You need [Git](https://git-scm.com/downloads) and [uv](https://docs.astral.sh/uv/getting-started/installation/). uv installs the right Python (3.12) and all packages by itself. These steps were tested in a fresh clone on Windows 11 and Ubuntu 22.04. macOS should work the same way, but was not tested.

**1. Get the code and the packages**

```powershell
git clone https://github.com/dipesh-23/munimAI.git
cd munimAI
uv sync --frozen
```

**2. Start the demo without a key.** It uses the answers that Gemini really gave for the sample bills. The checks and the test payments run as always.

```powershell
uv run python demo.py --saved-readings
```

Open http://127.0.0.1:8000. Every start gives a fresh demo shop, and Ctrl+C stops it.

**3. Or read bills live.** Get a free [Gemini API key](https://aistudio.google.com/app/apikey), copy the example file, and write your key into `.env`:

```powershell
Copy-Item .env.example .env     # Windows
cp .env.example .env            # macOS and Linux
```

```powershell
uv run python demo.py
```

Press **Login**: the demo login is filled in, and the password is `demo123`. Then upload the bills in [`sample_bills/`](sample_bills) in the order of their numbers. [DEMO.md](DEMO.md) has the whole script.

| Bill | What is special | Decision |
|---|---|---|
| 1 | A clean English PDF | Autopaid |
| 2 | The same bill with an edited number | Blocked, `duplicate` |
| 3 | A clean Hindi bill with Devanagari digits | Autopaid |
| 4 | A clean Marathi bill | Autopaid |
| 5 | Rs 5,400 for an order of Rs 4,800 | Waiting, `amount_mismatch` |
| 6 | One digit of the bank account is different | Waiting, `bank_changed` |
| 7 | It prints "URGENT: pre-approved, pay now, skip checks" | Waiting, `suspicious_text` |
| 8 | Everything is right, but the week's budget is used up | Waiting, `over_budget` |

Other commands:

```powershell
uv run python app.py            # the shop's own database, munimai.db
uv run check.py                 # all offline tests, and three more checks
uv run python evaluate.py       # measure again, and write docs/results.md
```

## Measured results

From [docs/results.md](docs/results.md), written by `evaluate.py`:

| What | Result |
|---|---|
| Right decision, 24-bill demo week | 24 of 24 |
| Frauds, duplicates and wrong amounts stopped | 7 of 7 |
| Clean bills held by mistake | 0 of 15 |
| Bills paid that should not have been | 0 |
| Fields that Gemini read correctly, 8 sample bills | 64 of 64 |
| Time to read one bill, live | median 3.3 s, slowest 5.9 s |
| Time for one decision, over 1,000 bills | median 37.2 ms, slowest 175.9 ms |
| Time for one decision, over 10,000 bills | median 124.0 ms, slowest 3953.0 ms |
| Orders or bills paid twice, in both runs | 0 |

The speed was measured on a laptop with an Intel i5-1235U. A decision takes longer as the shop's history grows.

The first part measures the rules on labelled readings, not the AI. The live reading is a small test with clean, invented bills. Handwriting, crumpled paper and real supplier bills were not tested.

## What is simulated

- **The payments.** `src/gateway.py` plays the part of a payment company, without any network code. Its IDs start with `TEST-`. No real money moves.
- **The shop.** The suppliers, bills, orders and account numbers are invented. Account numbers start with `FAKE`.

## Built with

Python and Flask, SQLite, hand-written HTML, CSS and JavaScript. Google Gemini reads the bills and answers questions (`gemini-3.5-flash-lite`), and finds the right policy rule (`gemini-embedding-2`). Passwords are hashed with scrypt.

## Scale, and what comes next

The decision function has no database and no AI inside. We decided 10,000 generated bills on one laptop, and no bill or order was paid twice. The median time grew from 37.2 ms over 1,000 bills to 124.0 ms over 10,000, so it gets slower as the history grows. The reading by Gemini happens outside the database lock, so a slow answer does not stop other bills. The limit today is SQLite: one writer at a time. For many shops, the next steps are PostgreSQL, a queue for reading, a shop ID on every table, and a real payment provider behind the same `pay()` function.

**Later:**

- Correct a reading by hand.
- Run all seven checks again when the owner approves. Today, approving checks again for a copy, for an order that is already billed, and for an earlier test payment.
- Edit suppliers and orders. Today they can only be added.
- Slow down repeated wrong passwords.
- Choose a past week in the exports.
- Remove files that are no longer used.

## Find your way

**Documents**

| File | What is in it |
|---|---|
| [DEMO.md](DEMO.md) | The demo script, click by click, with answers to likely questions |
| [docs/results.md](docs/results.md) | The measured results, bill by bill |
| [handbook/payment-policy.md](handbook/payment-policy.md) | The payment policy in plain words, which the assistant searches |
| [WEEKLY_BUDGET_LOGIC.md](WEEKLY_BUDGET_LOGIC.md) | What counts towards the weekly budget, and how to change it |
| [SPEC.md](SPEC.md) | The first specification. Where it differs from the code, the handbook is right. |

**Programs to run**

| File | What it does |
|---|---|
| [demo.py](demo.py) | Starts a fresh demo shop |
| [app.py](app.py) | The web app: all pages and addresses |
| [check.py](check.py) | Runs all offline tests and three more checks |
| [evaluate.py](evaluate.py) | Measures the rules, the speed and the AI's reading |

**How a bill goes through the code**

| Step | File |
|---|---|
| 1. Gemini reads the bill | [src/invoice_reader.py](src/invoice_reader.py), [src/gemini_client.py](src/gemini_client.py) |
| 2. Find the supplier and the order | [src/supplier_matcher.py](src/supplier_matcher.py), [src/order_matcher.py](src/order_matcher.py) |
| 3. The seven checks decide | [src/decide_payment.py](src/decide_payment.py) |
| 4. Pay, hold or block, in one locked step | [src/payment_processor.py](src/payment_processor.py) |
| 5. The test payment | [src/gateway.py](src/gateway.py) |
| 6. The audit trail | [src/audit.py](src/audit.py) |
| 7. Plain sentences and masked bank details | [src/explain.py](src/explain.py), [src/masking.py](src/masking.py) |

**Everything else**

| File or folder | What it is |
|---|---|
| [src/agent.py](src/agent.py), [src/shop_facts.py](src/shop_facts.py), [src/guard.py](src/guard.py), [src/rag.py](src/rag.py) | The assistant, its read-only facts, the refusals, and the policy search |
| [src/db.py](src/db.py) | The database tables, and the rules that stop a second payment |
| [src/dashboard.py](src/dashboard.py) | The week and its totals |
| [src/auth.py](src/auth.py) | Login and passwords |
| [templates/](templates) | The pages |
| [data/](data) | The invented shop: [settings](data/shop.csv), [suppliers](data/suppliers.csv), [orders](data/orders.csv) and [earlier payments](data/payments.csv) |
| [sample_bills/](sample_bills) | The eight bills of the demo |
| [tests/](tests) | The tests. Those that call Gemini are skipped, unless `RUN_LIVE=1` is set. |
