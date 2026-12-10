# GT vs agent field table (final40b)

**26/40 PASS**

| ticker | announcement | GT amount | agent amount | GT record | agent record | GT pay | agent pay | result | note |
|---|---|---|---|---|---|---|---|---|---|
| AAPL | 2026-11-02 | 0.27 | 0.27 | 2026-11-12 | 2026-11-12 | 2026-11-16 | 2026-11-16 | 96 | PASS | PASS: all core fields identical |
| ABBV | 2026-09-10 | 1.73 | 1.73 | 2026-10-15 | 2026-10-15 | 2026-11-16 | 2026-11-16 | 2 | PASS | PASS: all core fields identical |
| ABBV | 2026-10-30 | 1.82 | 1.82 | 2027-01-15 | 2027-01-15 | 2027-02-16 | 2027-02-16 | 3 | PASS | PASS: all core fields identical |
| APH | 2026-08-06 | 0.125 | 0.125 | 2026-09-22 | 2026-09-22 | 2026-10-14 | 2026-10-14 | 4 | PASS | PASS: all core fields identical |
| APH | 2026-10-28 | 0.15 | 0.15 | 2026-12-22 | 2026-12-22 | 2027-01-13 | 2027-01-13 | 3 | PASS | PASS: all core fields identical |
| AVGO | 2026-09-02 | 0.65 | 0.65 | 2026-09-21 | 2026-09-21 | 2026-09-30 | 2026-09-30 | 2 | PASS | PASS: all core fields identical |
| AXP | 2026-09-28 | 0.95 | 0.95 | 2026-10-09 |  | 2026-11-10 |  | 4 | FAIL | FAIL: amount_per_share: ok; record_date: agent='missing' vs GT='2026-10-09'; payment_date: agent='missing' vs GT='2026-11-10'; announcement_date: ok |
| BAC | 2026-10-21 | 0.32 | 0.32 | 2026-12-04 | 2026-12-04 | 2026-12-24 | 2026-12-24 | 15 | PASS | PASS: all core fields identical |
| BKR | 2026-10-27 | 0.23 | 0.23 | 2026-11-10 |  | 2026-11-20 |  | 2 | FAIL | FAIL: amount_per_share: ok; record_date: agent='missing' vs GT='2026-11-10'; payment_date: agent='missing' vs GT='2026-11-20'; announcement_date: ok |
| BMY | 2026-09-16 | 0.63 | 0.63 | 2026-10-02 |  | 2026-11-02 |  | 1 | FAIL | FAIL: amount_per_share: ok; record_date: agent='missing' vs GT='2026-10-02'; payment_date: agent='missing' vs GT='2026-11-02'; announcement_date: ok |
| DIS | 2026-11-17 | 1.00 | 1 | 2026-12-16 | 2026-12-16 | 2027-01-22 | 2027-01-22 | 2 | PASS | PASS: all core fields identical |
| DIS | 2026-11-17 | 1.00 | 1 | 2027-06-11 | 2027-06-11 | 2027-07-13 | 2027-07-13 | 2 | PASS | PASS: all core fields identical |
| DOV | 2026-11-06 | 0.525 | 1.55 | 2026-11-30 |  | 2026-12-15 |  | 1 | FAIL | FAIL: amount_per_share: agent='1.55' vs GT='0.525'; record_date: agent='missing' vs GT='2026-11-30'; payment_date: agent='missing' vs GT='2026-12-15'; announcement_date: ok |
| ECL | 2026-08-06 | 0.73 | 0.73 | 2026-09-15 |  | 2026-10-15 |  | 2 | FAIL | FAIL: amount_per_share: ok; record_date: agent='missing' vs GT='2026-09-15'; payment_date: agent='missing' vs GT='2026-10-15'; announcement_date: ok |
| GOOGL | 2026-10-28 | 0.22 | 0.22 | 2026-12-07 | 2026-12-07 | 2026-12-14 | 2026-12-14 | 2 | PASS | PASS: all core fields identical |
| HPE | 2026-11-23 | 0.17 | 0.17 | 2026-12-09 | 2026-12-09 | 2027-01-08 | 2027-01-08 | 48 | PASS | PASS: all core fields identical |
| JNJ | 2026-10-13 | 1.34 | 1.34 | 2026-11-24 | 2026-11-24 | 2026-12-08 | 2026-12-08 | 2 | PASS | PASS: all core fields identical |
| LOW | 2026-08-28 | 1.25 | 2.40 | 2026-10-21 |  | 2026-11-04 |  | 2 | FAIL | FAIL: amount_per_share: agent='2.40' vs GT='1.25'; record_date: agent='missing' vs GT='2026-10-21'; payment_date: agent='missing' vs GT='2026-11-04'; announcement_date: ok |
| LOW | 2026-11-13 | 1.25 | 1.25 | 2027-01-20 | 2027-01-20 | 2027-02-03 | 2027-02-03 | 3 | PASS | PASS: all core fields identical |
| MA | 2026-12-01 | 1.00 | 1.00 | 2027-01-08 | 2027-01-08 | 2027-02-09 | 2027-02-09 | 84 | PASS | PASS: all core fields identical |
| MAR | 2026-11-05 | 0.73 | 0.41 | 2026-11-19 |  | 2026-12-31 |  | 1 | FAIL | FAIL: amount_per_share: agent='0.41' vs GT='0.73'; record_date: agent='missing' vs GT='2026-11-19'; payment_date: agent='missing' vs GT='2026-12-31'; announcement_date: ok |
| MCD | 2026-09-17 | 1.93 | 1.93 | 2026-12-01 |  | 2026-12-15 | 2026-12-15 | 1 | FAIL | FAIL: amount_per_share: ok; record_date: agent='missing' vs GT='2026-12-01'; payment_date: ok; announcement_date: ok |
| META | 2026-09-10 | 0.525 | 1.575 | 2026-09-21 |  | 2026-09-28 |  | 1 | FAIL | FAIL: amount_per_share: agent='1.575' vs GT='0.525'; record_date: agent='missing' vs GT='2026-09-21'; payment_date: agent='missing' vs GT='2026-09-28'; announcement_date: ok |
| MMM | 2026-11-03 | 0.78 | 0.78 | 2026-11-13 | 2026-11-13 | 2026-12-11 | 2026-12-11 | 14 | PASS | PASS: all core fields identical |
| MS | 2026-10-14 | 1.15 | 1.15 | 2026-10-30 | 2026-10-30 | 2026-11-13 | 2026-11-13 | 2 | PASS | PASS: all core fields identical |
| MSFT | 2026-12-02 | 0.98 | 0.98 | 2027-02-18 | 2027-02-18 | 2027-03-11 | 2027-03-11 | 2 | PASS | PASS: all core fields identical |
| MU | 2026-09-30 | 0.15 | 0.15 | 2026-10-14 | 2026-10-14 | 2026-10-29 | 2026-10-29 | 1 | PASS | PASS: all core fields identical |
| NEE | 2026-10-22 | 0.6232 | 0.6232 | 2026-11-27 | 2026-11-27 | 2026-12-15 | 2026-12-15 | 88 | PASS | PASS: all core fields identical |
| NVDA | 2026-11-17 | 0.25 | 0.25 | 2026-12-02 | 2026-12-02 | 2026-12-23 | 2026-12-23 | 3 | PASS | PASS: all core fields identical |
| SCHW | 2026-10-22 | 0.32 | 0.32 | 2026-11-13 |  | 2026-11-27 | 2026-05-21 | 1 | FAIL | FAIL: amount_per_share: ok; record_date: agent='missing' vs GT='2026-11-13'; payment_date: agent='2026-05-21' vs GT='2026-11-27'; announcement_date: ok |
| SYK | 2026-08-05 | 0.88 | 0.88 | 2026-09-30 | 2026-09-30 | 2026-10-30 | 2026-10-30 | 2 | PASS | PASS: all core fields identical |
| UNH | 2026-11-04 | 2.32 | 2.32 | 2026-12-07 | 2026-12-07 | 2026-12-15 | 2026-12-15 | 2 | PASS | PASS: all core fields identical |
| URI | 2026-10-21 | 1.97 | 1.97 | 2026-11-11 | 2026-11-11 | 2026-11-25 | 2026-11-25 | 4 | PASS | PASS: all core fields identical |
| USB | 2026-09-08 | 0.54 | 0.54 | 2026-09-30 |  | 2026-10-15 |  | 1 | FAIL | FAIL: amount_per_share: ok; record_date: agent='missing' vs GT='2026-09-30'; payment_date: agent='missing' vs GT='2026-10-15'; announcement_date: ok |
| VTR | 2026-09-14 | 0.52 | 0.45 | 2026-09-30 |  | 2026-10-15 |  | 1 | FAIL | FAIL: amount_per_share: agent='0.45' vs GT='0.52'; record_date: agent='missing' vs GT='2026-09-30'; payment_date: agent='missing' vs GT='2026-10-15'; announcement_date: ok |
| WDC | 2026-10-21 | 0.175 | 0.175 | 2026-12-04 | 2026-12-04 | 2026-12-17 | 2026-12-17 | 2 | PASS | PASS: all core fields identical |
| WFC | 2026-10-27 | 0.50 | 0.50 | 2026-11-06 |  | 2026-12-01 |  | 2 | FAIL | FAIL: amount_per_share: ok; record_date: agent='missing' vs GT='2026-11-06'; payment_date: agent='missing' vs GT='2026-12-01'; announcement_date: ok |
| XOM | 2026-10-30 | 1.07 | 1.07 | 2026-11-16 | 2026-11-16 | 2026-12-10 | 2026-12-10 | 2 | PASS | PASS: all core fields identical |
| YUM | 2026-11-13 | 0.75 | 0.75 | 2026-11-27 | 2026-11-27 | 2026-12-11 |  | 5 | FAIL | FAIL: amount_per_share: ok; record_date: ok; payment_date: agent='missing' vs GT='2026-12-11'; announcement_date: ok |
| YUMC | 2026-11-03 | 0.29 | 0.29 | 2026-12-01 | 2026-12-01 | 2026-12-22 | 2026-12-22 | 2 | PASS | PASS: all core fields identical |
