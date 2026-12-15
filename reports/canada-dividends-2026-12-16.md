# 加拿大 20 家当前期现金股息：首方证据 & GT 草案（2026-12-16 01:30，首轮）

> 来源：T2 TMX GraphQL（当前期金额/ex/pay）、T3 发行人 Q4 feed、T1 SEC（cross-listed 6-K/8-K/40-F）。
> 注意：TMX 的 `exDividendDate` 在本批数据中与发行人 record date 一致（如 BMO 2027-01-27、CP 2026-12-31、ENB 2027-02-16），不是交易所 ex-date；ex-date 需另行确认。

| Ticker | 状态 | AMT | Announce | Record | Pay | 主证据 | 备注 |
|---|---|---|---|---|---|---|---|
| RY | blocked | 1.89 | — | — | 2027-02-24 | — | no first-party dividend evidence found in window |
| TD | blocked | 1.16 | — | — | 2027-01-31 | — | no first-party dividend evidence found in window |
| ENB | verified | 1.0 | 2026-12-02 | 2027-02-16 | 2027-03-01 | T1_sec |  |
| CNR | blocked | 0.915 | — | — | 2026-12-30 | — | no first-party dividend evidence found in window |
| CP | verified | 0.268 | 2026-10-28 | 2026-12-31 | 2027-01-25 | T1_sec |  |
| BCE | blocked | 0.4375 | — | — | 2027-01-15 | — | no first-party dividend evidence found in window |
| T | blocked | 0.1875 | — | — | 2027-01-04 | — | no first-party dividend evidence found in window |
| SU | verified | 0.66 | 2026-11-03 | 2026-12-03 | 2026-12-24 | T1_sec |  |
| CNQ | partial | 0.625 | — | — | 2027-01-05 | — | evidence found but missing/conflicting core field vs TMX |
| BMO | verified | 1.77 | 2026-12-02 | 2027-01-27 | 2027-02-26 | T1_sec |  |
| BNS | verified | 1.14 | 2026-12-08 | 2027-01-05 | 2027-01-27 | T1_sec |  |
| CM | verified | 1.27 | 2026-12-03 | 2026-12-29 | 2027-01-28 | T1_sec |  |
| MFC | verified | 0.485 | 2026-11-04 | 2026-11-20 | 2026-12-21 | T1_sec |  |
| TRP | blocked | 0.8775 | — | — | 2027-01-29 | — | no first-party dividend evidence found in window |
| CVE | verified | 0.22 | 2026-11-04 | 2026-12-15 | 2026-12-31 | T1_sec |  |
| PPL | blocked | 0.735 | — | — | 2026-12-31 | — | no first-party dividend evidence found in window |
| FTS | verified | 0.665 | 2026-12-03 | 2027-02-16 | 2027-03-01 | T1_sec |  |
| EMA | verified | 0.74 | 2026-10-13 | 2026-10-30 | 2026-11-13 | T3_issuer_q4 |  |
| WCN | blocked | 0.385 | — | — | 2026-11-19 | — | no first-party dividend evidence found in window |
| ATD | blocked | 0.235 | — | — | 2026-12-17 | — | no first-party dividend evidence found in window |

## 证据明细

- **ENB** T1_sec https://www.sec.gov/Archives/edgar/data/895728/000110465926133818/tm2630833d4_ex99-1.htm — “ Act of 1976 and other customary closing conditions. Dividend Increase Enbridge announces that the quarterly common share dividend for 2027 will be increased by 3.1% from $0.97 to $1.00 per common share, commencing with ”
- **CP** T1_sec https://www.sec.gov/Archives/edgar/data/16875/000001687526000035/cp-20261028.htm — “ber 28, 2026, Canadian Pacific Kansas City Limited (the "Corporation") issued a press release announcing that the Corporation's board of directors declared a quarterly dividend of $0.268 per share on the Corporation's ou”
- **SU** T1_sec https://www.sec.gov/Archives/edgar/data/311337/000110465926122211/tm2628911d1_ex99-1.htm — “l financial figures are in Canadian dollars. Calgary, Alberta (November 3, 2026) Suncor Energy&rsquo;s (TSX: SU) (NYSE: SU) Board of Directors has approved a quarterly dividend of $0.66 per share on its common shares, re”
- **BMO** T1_sec https://www.sec.gov/Archives/edgar/data/927971/000119312526485105/d401760dex991.htm — “er, up 6 percent from the prior year TORONTO, December 2, 2026 - Bank of Montreal (TSX:BMO) (NYSE:BMO) today announced that its Board of Directors declared a quarterly dividend of $1.77 per share on paid-up common shares”
- **BNS** T1_sec https://www.sec.gov/Archives/edgar/data/9631/000119312526491127/d168818dex993.htm — “in fiscal 2026 and 2025 were $ 5,486 million ($ 4.48 per share) and $ 5,369 &#160;million ($ 4.32 per share), respectively. The Board of Directors approved a quarterly dividend of $ 1.14 per common share at its meeting o”
- **CM** T1_sec https://www.sec.gov/Archives/edgar/data/1045520/000119312526485988/d257310dex991.htm — “ncreases Dividends for the Quarter Ending January 31, 2027 TORONTO, December 3, 2026 - CIBC (TSX: CM) (NYSE: CM) announced today that its Board of Directors declared a dividend of $1.27 per share on common shares for the”
- **MFC** T1_sec https://www.sec.gov/Archives/edgar/data/1086888/000108688826000104/a3q26newsrelease-commonsha.htm — “For Immediate Release November 4, 2026 Manulife declares common share dividend Toronto - Manulife's Board of Directors today announced a quarterly common shareholders' dividend of $0.485 per share on the common shares of”
- **CVE** T1_sec https://www.sec.gov/Archives/edgar/data/1475260/000147526026000041/cve-20260930.htm — “e sole discretion of the Company's Board of Directors and is considered quarterly. On November 3, 2026, the Company's Board of Directors declared a fourth quarter base dividend of $ 0.22 per common share, payable on Dece”
- **FTS** T1_sec https://www.sec.gov/Archives/edgar/data/1666175/000117184326007896/exh_991.htm — “iddot; $0.3418125 per share on the First Preference Shares, Series &quot;K&quot;; &middot; $0.3433125 per share on the First Preference Shares, Series &quot;M&quot;; and, &middot; $0.665 per share on the Common Shares. T”
- **EMA** T3_issuer_q4 https://investors.emera.com/news/news-details/2026/Emera-Declares-Quarterly-Dividends-aba5f8c8b/default.aspx — “ First Preferred Shares, each of which is payable on and after November 13, 2026 to the applicable shareholders of record at the close of business on October 30, 2026, as follows: $0.74 per common share; $0.3094 per Seri”
