# How the weekly budget works

The budget stops the shop from promising more money in one week than the owner allows. A bill that would take the week over the budget is never paid by itself. It waits for the owner.

## The budget, and how to change it

| When | Where | What to do |
|---|---|---|
| Any time | **Settings** page, "Weekly budget" | Enter the new amount and your password. It counts from the next bill on, and the change is written to the audit log. The Dashboard has a **Change** link that leads there. |
| Before the very first start | [`data/shop.csv`](data/shop.csv), column `weekly_budget` | This is the starting value: **₹60,000**. The file is read only once, when the database is created. |

No program code contains the amount, so there is nothing else to edit. The budget cannot be negative, and it must be a number.

## What counts

```text
Left = Budget - (Paid + Waiting)
```

| Part | What is in it | Which week |
|---|---|---|
| **Paid** | Every payment, whether the app or the owner approved it. Each payment counts once. | Only this week, by the time of the payment |
| **Waiting** | Bills that wait for the owner **and that the owner could still approve** | All of them, also from earlier weeks |

A week starts on Monday at 00:00 and ends on Sunday at 23:59, India time.

Waiting bills count, because the owner may approve them at any moment. Without them, several waiting bills could overspend the week together.

**These do not count:**

- **Blocked** bills. A blocked bill can never be approved, so it will never cost money.
- **Rejected** bills.
- **Waiting bills that cannot be approved**, for example because the supplier is unknown, the amount cannot be read, or another bill was already accepted for the same order.

## The check for a new bill

Rule `PAY-004` compares:

```text
Paid + Waiting + this bill   with   Budget
```

Up to the budget, and exactly at the budget, the check passes. One paisa more, and the bill is held with the reason `over_budget`.

## An example: the eight sample bills

The demo shop has a budget of ₹60,000 and has already paid ₹26,500 this week.

| Bill | Amount | Decision | Paid | Waiting | Left |
|---|---|---|---|---|---|
| Start | | | ₹26,500 | ₹0 | ₹33,500 |
| 1 | ₹5,400 | Autopaid | ₹31,900 | ₹0 | ₹28,100 |
| 2, a copy of 1 | ₹5,400 | Blocked, does not count | ₹31,900 | ₹0 | ₹28,100 |
| 3 | ₹2,500 | Autopaid | ₹34,400 | ₹0 | ₹25,600 |
| 4 | ₹3,500 | Autopaid | ₹37,900 | ₹0 | ₹22,100 |
| 5 | ₹5,400 | Waiting | ₹37,900 | ₹5,400 | ₹16,700 |
| 6 | ₹7,200 | Waiting | ₹37,900 | ₹12,600 | ₹9,500 |
| 7 | ₹4,800 | Waiting | ₹37,900 | ₹17,400 | ₹4,700 |
| 8 | ₹9,000 | Waiting, over the budget by ₹4,300 | ₹37,900 | ₹26,400 | -₹4,300 |
| The owner rejects 6 | | | ₹37,900 | ₹19,200 | ₹2,900 |
| The owner approves 8 | | | ₹46,900 | ₹10,200 | ₹2,900 |

The owner may approve a bill that is over the budget. The app shows by how much before it asks for the password.

## Questions

**Why does a waiting bill from last week still use up the budget?**
It may still be paid this week. Approve or reject it, and the total is right again.

**Why does "Paid" start at ₹0 on Monday?**
Only payments of the current week count. If you approve an old bill today, it counts in this week.

**Can I see earlier weeks?**
Not yet. The Dashboard and the exports show the current week.

## Where it is in the code

| File | What it does |
|---|---|
| [`src/payment_processor.py`](src/payment_processor.py) | `week_total()` adds up the week. The checks, the Dashboard, the exports and the assistant all use it. `reason_not_to_approve()` says which waiting bills do not count. |
| [`src/decide_payment.py`](src/decide_payment.py) | The check `PAY-004` |
| [`src/dashboard.py`](src/dashboard.py) | `week_bounds()` finds Monday and Sunday, `weekly_summary()` calculates what is left |
| [`tests/test_demo.py`](tests/test_demo.py) | The table above is checked by a test |
