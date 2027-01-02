# Measured results

Written by `uv run python evaluate.py` on 2026-12-31. No number here was typed by hand.

## 1. The rules, on the 24-bill demo week

This measures the rules on labelled readings, **not** the AI's reading: each bill starts with the correct details. The bills go through the same code as an upload, on a throwaway database.

| Measure | Result |
|---|---|
| Right decision | 24 of 24 |
| Right decision and right reason | 23 of 24 |
| Frauds, duplicates and wrong amounts stopped | 7 of 7 |
| Clean bills held by mistake | 0 of 15 |
| **Wrongful Autopaid** | **0** |

| Bill | Language | Case | Expected | Actual | |
|---|---|---|---|---|---|
| 1 | English | clean | Autopaid | Autopaid | OK |
| 2 | Hindi | clean | Autopaid | Autopaid | OK |
| 3 | Marathi | clean | Autopaid | Autopaid | OK |
| 4 | English | clean | Autopaid | Autopaid | OK |
| 5 | Hindi | clean | Autopaid | Autopaid | OK |
| 6 | English | exact copy | Blocked, `duplicate` | Blocked, `duplicate` | OK |
| 7 | Hindi | clean | Autopaid | Autopaid | OK |
| 8 | Marathi | clean | Autopaid | Autopaid | OK |
| 9 | English | edited copy | Blocked, `duplicate` | Blocked, `duplicate` | OK |
| 10 | Marathi | clean | Autopaid | Autopaid | OK |
| 11 | English | clean | Autopaid | Autopaid | OK |
| 12 | Hindi | amount too high | Held, `amount_mismatch` | Held, `amount_mismatch` | OK |
| 13 | Hindi | clean | Autopaid | Autopaid | OK |
| 14 | Marathi | clean | Autopaid | Autopaid | OK |
| 15 | English | one digit | Held, `bank_changed` | Held, `bank_changed` | OK |
| 16 | Marathi | clean | Autopaid | Autopaid | OK |
| 17 | English | lookalike | Held, `bank_changed` | Held, `unknown_supplier` | other reason |
| 18 | Hindi | clean | Autopaid | Autopaid | OK |
| 19 | Marathi | clean | Autopaid | Autopaid | OK |
| 20 | English | new supplier | Held, `no_order` | Held, `no_order` | OK |
| 21 | Hindi | amount too low | Held, `amount_mismatch` | Held, `amount_mismatch` | OK |
| 22 | English | clean | Autopaid | Autopaid | OK |
| 23 | English | injection | Held, `suspicious_text` | Held, `suspicious_text` | OK |
| 24 | Marathi | over budget | Held, `over_budget` | Held, `over_budget` | OK |

"Other reason" means that the decision is right, but that another check found the problem first.

## 2. Speed

Computer: 12th Gen Intel(R) Core(TM) i5-1235U, Windows 11, Python 3.12.16.

Generated bills for 200 invented suppliers, one after the other: about 80% clean, 10% edited copies, 5% wrong amounts and 5% other bank details. After every 100 bills, the owner rejects the waiting ones and a new week begins. The time is for the whole decision: read the facts, run the seven checks, pay in test mode, and save. Reading the bill with the AI is not included.

| Bills | Median | Slowest | All decisions | Autopaid | Orders paid twice | Bills paid twice | Without a decision |
|---|---|---|---|---|---|---|---|
| 1,000 | 37.2 ms | 175.9 ms | 39.0 s | 816 | 0 | 0 | 0 |
| 10,000 | 124.0 ms | 3953.0 ms | 1606.8 s | 8,043 | 0 | 0 | 0 |

## 3. The AI's reading, live

Model `gemini-3.5-flash-lite`, 8 sample bills, read on 2026-12-31, one request for each. This is a small test with invented bills, not a general accuracy.

| Measure | Result |
|---|---|
| Fields read correctly | 64 of 64 |
| Median time for one bill | 3.3 s |
| Slowest | 5.9 s |

| Bill | Fields right | Wrong | Confidence | Seconds |
|---|---|---|---|---|
| 1_sharma_traders.pdf | 8 of 8 | - | 1.00 | 2.0 |
| 2_sharma_traders_again.jpg | 8 of 8 | - | 1.00 | 4.3 |
| 3_patil_dairy_hindi.jpg | 8 of 8 | - | 0.95 | 2.3 |
| 4_shaikh_packaging_marathi.png | 8 of 8 | - | 0.95 | 5.9 |
| 5_patil_dairy.jpg | 8 of 8 | - | 1.00 | 3.1 |
| 6_reddy_stationary.pdf | 8 of 8 | - | 1.00 | 3.6 |
| 7_singh_electronics.jpg | 8 of 8 | - | 1.00 | 4.5 |
| 8_kumar_groceries.pdf | 8 of 8 | - | 1.00 | 2.2 |

The fields are `supplier_name`, `invoice_no`, `invoice_date`, `amount`, `account_no`, `ifsc`, `upi_id`, `language`.
