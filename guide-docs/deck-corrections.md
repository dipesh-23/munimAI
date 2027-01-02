# Corrections for the slides

## Where the slide numbers come from

The Incursion 2027 deck itself is **not** in this repository. The wrong claims and slide numbers in the first table come from the audit of that deck, in `guide-docs/audit-report.md` ("Submission deck claims the code contradicts"). Compare them with the deck before you change it.

"Now true" means that the claim was wrong at the audit and the code does it today.

| Slide | The deck says | Write this |
|---|---|---|
| 4 | Only invoices that pass all 5 checks reach Autopay | Seven checks always run. A bill is Autopaid only if all seven pass. |
| 4 | No matching order: flag | Now true. A bill without a matching open order waits for the owner. |
| 4 | An uploaded invoice first passes a safety guard | The guard reads chat messages. An uploaded bill is protected by the seven checks, and by an AI that cannot pay. |
| 4 | Policy vectors are stored in SQLite | Now true. They are made again only when the policy text changes. |
| 4, 5 | Gemini 3.5 Flash | `gemini-3.5-flash-lite` for reading and chat, `gemini-embedding-2` for policy search. |
| 5, 7 | Passwords use bcrypt | Passwords are hashed with scrypt, each with its own salt. |
| 5 | Tailwind CSS | Hand-written CSS. |
| 5, 7 | The full suite runs without an API key | Now true. `uv run pytest` needs no key and no internet. The few tests that call Gemini are skipped, unless somebody asks for them. |
| 6 | Screenshot 1: "1₹" fraud prevented, "+28.5%", "No rules fired yet" | Take a new screenshot. `docs/screenshot.png` is a current one. The dashboard now shows only values from the database. |
| 6 | Screenshots 3 and 4 show a full account number | Take new screenshots. The app now shows only the last four characters. |
| 7 | Bank details are masked on screen | Now true on every page, reply, export and log. |
| 7 | Every action is saved in an audit log | Logins, uploads, readings, decisions, duplicates, payments, approvals, rejections and changes to suppliers, orders and limits are saved. The database refuses to change or delete an entry. |
| 7 | Low-confidence or unreadable invoices always go to the owner | Now true. Below 80% confidence, or with a missing detail, the bill waits for the owner, and its file is kept. |
| 8 | Exportable payment log is a next step | It works already, as CSV, Excel and PDF. |

## Claims in `PPT_SUMMARY.md`

If you copied any of these into a slide, change them. The numbers of these slides follow the plan at the end of `PPT_SUMMARY.md`.

| Slide | Wrong claim | Write this |
|---|---|---|
| 2 | Owners lose Rs 50,000 to Rs 1,00,000 a year and 15 to 20 hours a week | No source. Describe the problem without a number, or add a source that you have read. |
| 2 | 60 million businesses, 10 million shops | No source in this project. Add one that you have read, or remove it. |
| 4 | Fuzzy order matching with weights (supplier 25%, amount 35% and so on) | The same supplier, then the open order with the closest total, then the nearest date. The amount may differ by 1% or Rs 50, whichever is larger. |
| 4 | Matched invoices bypass other checks | Never. A matching order is one of seven checks. |
| 4, 11 | 100% duplicate prevention | Use the measured line from `docs/results.md`: how many of the frauds, duplicates and wrong amounts in the 24-bill demo week were stopped. |
| 6 | 25+ endpoints, 11 tables, Gemini 1.5 Flash | Remove the counts. Use the model names above. |
| 8 | 100% complete, 85%+ test coverage, 100+ tests | Coverage was never measured. Quote the last line that `uv run check.py` prints for the tests. |
| 9 | 85% less time, 30% less overspending, 95% fewer errors | Never measured. Remove them. Say: "Saved time and money are not measured yet. That needs a real shop." |
| 9 | Rs 1,500 to Rs 3,500 a month, breaks even in the first month | Never measured. Remove it. |
| 9 | 99.9% uptime, 90%+ reading accuracy | Never measured. Use the live reading result in `docs/results.md`, with the number of bills. |
| 9 | A beta with 10 to 20 shops is complete | It did not take place in this project, as far as the repository shows. Remove it, unless you can prove it. |
| 10 | Owner can approve, payment is made | Say "test payment". No real money moves. |
| 11 | The only solution that reads Hindi and Marathi | Not checked. Say: "Reads bills in English, Hindi and Marathi." |
| 12 | Production-ready | Say: "A working prototype for one shop, with test payments." |

## One sentence that is always safe

"The AI reads, fixed rules decide, the owner approves the exceptions, and every important action is logged."
