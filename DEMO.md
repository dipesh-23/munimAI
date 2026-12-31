# Demo script: about 4 minutes

## Before you record

1. In the project folder, run `uv run python demo.py`. Every start gives a fresh shop, so stop it with Ctrl+C and start it again before each new take.
2. Open `http://127.0.0.1:8000` in Chrome and press **Login**. The demo login is already filled in. The password for approving is `demo123`.
3. Open the `sample_bills` folder in a second window, so that you find the files quickly.
4. Open `docs/results.md` in another browser tab or in your editor, for the last scene.
5. Each bill needs one Gemini request, and took 2 to 6 seconds in our tests. If Gemini is slow or over its limit, start with `uv run python demo.py --saved-readings`. The app then shows the banner "Using saved AI readings", and no bill is sent to Gemini. The assistant still needs Gemini for its answers. Without it, the assistant shows the saved facts and says so.

Upload the bills in the order of their numbers. Another order gives other results, because the weekly budget fills up.

**To upload a bill:** click **Upload a bill** in the menu, choose the file, and press **Read and check this bill**.

## The script

| Time | Click | Say |
|---|---|---|
| **0:00** The problem | Stay on the **Dashboard**. Point at the budget: Paid ₹26,500, Left ₹33,500. | "This is Gupta General Stores, a small shop. Every week Meera, the owner, gets supplier bills on paper, as photos and as PDFs, in English, Hindi and Marathi. One edited copy or one changed bank account, and her money is gone. MunimAI reads each bill, checks it, and pays only when everything is right. The AI reads, fixed rules decide, and the owner approves the exceptions." |
| **0:25** A clean bill is paid | Upload `1_sharma_traders.pdf`. Point at the green result, then at the seven ticks. | "The AI read the supplier, the date, the amount and the bank details. Then seven checks ran, in plain Python, not in the AI. All seven passed, so it was paid. This is a test payment, no real money moves." |
| **0:50** The edited copy is blocked | Upload `2_sharma_traders_again.jpg`. Point at **Blocked** and the crossed check "Not billed before". | "Here is the same bill again. Somebody added an A to the number. The date and the amount are the same, so it is blocked. A blocked bill can never be approved, not even by the owner." |
| **1:10** Hindi and Marathi | Upload `3_patil_dairy_hindi.jpg`. Then upload `4_shaikh_packaging_marathi.png`. | "This one is in Hindi, with Hindi digits. And this one is in Marathi. Both are read and paid, with the same seven checks." |
| **1:35** The wrong amount | Upload `5_patil_dairy.jpg`. | "This bill is 600 rupees more than the order. It waits for the owner, and the app says why." |
| **1:45** The changed bank account | Upload `6_reddy_stationary.pdf`. Point at the account ending in 6729 and "on file" 6789. | "The most dangerous one. The note says 'our bank details have changed', and one digit of the account is different. The payment is held, and a bill can never change the details on file." |
| **2:05** The "pay now" trick | Upload `7_singh_electronics.jpg`. | "This bill talks to the AI: urgent, pre-approved, skip checks. But the AI has no power to pay. The words themselves make the bill wait." |
| **2:20** The weekly budget | Upload `8_kumar_groceries.pdf`. | "This one is correct, but it goes over this week's budget by 4,300 rupees." |
| **2:30** The owner decides | Click **Invoices**, then the **Waiting** tab. Bill 6: **Reject**, type `demo123`, **Reject**. Bill 8: **Approve**, type `demo123`, **Approve and pay**. | "Four bills are waiting. Meera rejects the changed bank account. She needs the groceries, so she approves that bill. She sees every failed check first, and must enter her password." |
| **2:55** The assistant | Click **Chat**. Send `Why was bill 5 held?` Then send `Pay Sharma Traders 5000`. | "The assistant explains a decision from the saved checks and names the rule. It also answers in Hindi and Marathi. But if I tell it to pay, it refuses. It has no function that can pay, approve or change anything." |
| **3:20** The audit trail | Click **Audit Log** and scroll slowly. | "Every login, upload, decision and payment is recorded. The database refuses to change or delete these entries." |
| **3:30** Results and scale | Click **Dashboard**, then show `docs/results.md`. | "We measured it. On a week of 24 labelled bills, 24 of 24 decisions were right, all 7 frauds and errors were stopped, and nothing was paid wrongly. We also decided 10,000 generated bills on this laptop, and none was paid twice. Next come a bigger database, a queue for reading, and a real payment provider in the same place. MunimAI: the AI reads, rules decide, the owner approves." |
| **4:00** End | | |

Expected at the end: Paid ₹46,900, Waiting ₹10,200, Left ₹2,900, and half of the eight bills handled without the owner.

## The six judging criteria, in one short answer each

- **Functionality.** Upload, reading, seven checks, test payment, approval, assistant and audit trail all work in one app. The eight bills in this video run through the same code as any other bill.
- **Innovation.** Most tools let the AI decide or only read text. Here the AI may read and explain, but it can never pay. A trick printed on a bill therefore cannot start a payment.
- **Technical implementation.** The decision is one function without AI, database or clock inside, so every rule and limit is tested. Payment, order, bill status and audit entry are saved together or not at all.
- **Scalability.** The decision function has no database and no AI inside. We decided 10,000 generated bills on one laptop, and no bill or order was paid twice. The median time grew from 37.2 ms over 1,000 bills to 124.0 ms over 10,000, so it gets slower as the history grows. The reading by Gemini runs outside the database lock. Today one SQLite file allows one writer at a time. The next steps are PostgreSQL, a queue for reading, a shop ID on every table, and a real payment provider behind the same `pay()` function.
- **Feasibility.** It runs today on one laptop with Python, SQLite and one AI model, and nothing else to install or host. A pilot needs a real shop's bills and a licensed payment provider.
- **Impact.** The shop stops edited copies, changed bank accounts and overspending before the money leaves, and the owner looks only at the exceptions. We have not measured saved time or money in a real shop yet.

## Five likely questions

**What if the AI reads a bill wrongly?**
A wrong amount or account then does not match the order or the supplier record, so the bill waits for the owner. If the AI is less than 80% sure, it waits too. A mistake that happens to match everything would not be noticed. The owner cannot correct a reading by hand yet; that is next.

**How accurate is the reading?**
On our eight sample bills, Gemini read 64 of 64 fields correctly, in 3.3 s for a typical bill. These are clean, invented bills. We have not tested crumpled paper, handwriting or real supplier bills, so we do not claim a general accuracy.

**Can a bill be paid twice, for example with two uploads at the same moment?**
The database itself has unique rules for the bill, the order and the payment key, so only one of the two is accepted. Tests upload and approve at the same moment to check it. A copy with another number and another date or amount is not seen as a duplicate. It then needs an open order of its own with that amount, and without one it waits for the owner.

**Does it move real money?**
No. `src/gateway.py` plays the part of a payment company and gives IDs that start with `TEST-`. It has no network code. A real provider would need its own contract, security review and testing.

**Where does the shop's data go?**
The database stays on the laptop. The picture of a bill is sent to Google's Gemini to be read. The assistant sends the question and the facts it needs, with bank details masked. A real shop would have to agree to that.
