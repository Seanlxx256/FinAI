# English-market pilot runner (AU + HK) — 2026-12-16

- mode: **T1_EXCHANGE+T1_SEC+T1_EXCHANGE_DATA+T3_ISSUER_IR_LEAD** · rules-only (no LLM, no T2 hint) · events: 6
- **core PASS (amount/record/pay): 6/6** · 5-field all PASS (incl announcement/ex): 6/6 · v2 lifecycle+currency PASS: 6/6
- allowed tiers: T1_EXCHANGE, T1_SEC, T1_EXCHANGE_DATA, T3_ISSUER_IR_LEAD; tiers actually used: ['T1_EXCHANGE', 'T1_EXCHANGE_DATA', 'T1_SEC', 'T3_ISSUER_IR_LEAD']

| Event | Market | Core | 5-field | v2 | Amount | Ex | Record | Pay | Currency | Approval | Status | Tiers | Missing |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| AU-BHP.AX-2026-08-18-CASH_DIVIDEND | AU | PASS | PASS | PASS | 0.99 USD ✅ | 2026-09-03 ✅ | 2026-09-04 ✅ | 2026-09-23 ✅ | USD ✅ | False ✅ | paid ✅ | T1_EXCHANGE,T1_EXCHANGE_DATA,T1_SEC | - |
| AU-CBA.AX-2026-08-12-CASH_DIVIDEND | AU | PASS | PASS | PASS | 2.7 AUD ✅ | 2026-08-19 ✅ | 2026-08-20 ✅ | 2026-09-29 ✅ | AUD ✅ | False ✅ | paid ✅ | T1_EXCHANGE,T1_EXCHANGE_DATA,T3_ISSUER_IR_LEAD | - |
| AU-WBC.AX-2026-11-02-CASH_DIVIDEND | AU | PASS | PASS | PASS | 0.77 AUD ✅ | 2026-11-05 ✅ | 2026-11-06 ✅ | 2026-12-21 ✅ | AUD ✅ | False ✅ | approved ✅ | T1_EXCHANGE,T1_EXCHANGE_DATA,T3_ISSUER_IR_LEAD | - |
| HK-0005.HK-2026-10-27-CASH_DIVIDEND | HK | PASS | PASS | PASS | 0.1 USD ✅ | 2026-11-05 ✅ | 2026-11-06 ✅ | 2026-12-17 ✅ | USD ✅ | False ✅ | approved ✅ | T1_EXCHANGE | - |
| HK-0941.HK-2026-08-13-CASH_DIVIDEND | HK | PASS | PASS | PASS | 2.51 CNY ✅ | 2026-08-25 ✅ | 2026-08-31 ✅ | 2026-09-30 ✅ | CNY ✅ | False ✅ | paid ✅ | T1_EXCHANGE | - |
| HK-0016.HK-2026-09-10-CASH_DIVIDEND | HK | PASS | PASS | PASS | 2.93 HKD ✅ | 2026-11-10 ✅ | 2026-11-12 ✅ | 2026-11-19 ✅ | HKD ✅ | True/2026-11-05 ✅ | paid ✅ | T1_EXCHANGE | - |

## Per-field accuracy

| Field | Pass |
|---|---|
| announcement_date | 6/6 |
| amount_per_share | 6/6 |
| record_date | 6/6 |
| payment_date | 6/6 |
| ex_date | 6/6 |
| currency | 6/6 |
| period_type | 6/6 |
| frequency | 6/6 |
| approval_required | 6/6 |
| approval_date | 6/6 |
| event_status | 6/6 |
| announcement_status | 6/6 |

## Per-event evidence & notes

### AU-BHP.AX-2026-08-18-CASH_DIVIDEND (BHP.AX, anchor 2026-08-18)
- **T1_EXCHANGE** · ASX announcement metadata (Dividend/Distribution - BHP) · https://www.asx.com.au/asx/v2/statistics/announcements.do?by=asxCode&asxCode=BHP&timeframe=Y&year=2026
  > 2026-08-18 Dividend/Distribution - BHP
- **T1_EXCHANGE_DATA** · ASX official dividends table (T1_EXCHANGE_DATA / T1-D) · https://www.asx.com.au/asx/v2/markets/dividends.do?asxCodes=bhp&by=asxCodes&view=all/1000
  > BHP BHP GROUP LIMITED 99c 03/09/2026 04/09/2026 23/09/2026 100% Final USD 0.99, 0.99 FRANK null
- **T1_SEC** · SEC 6-K dividend disclosure · https://www.sec.gov/Archives/edgar/data/811809/000119312526355840/d54971d6k.htm
  > Subsequent to year-end, on 18 August 2026, BHP Group Limited determined a final dividend of 99 US cents per share (US$5,029 million), which will be paid on 23 September 2026 (30 June 2025: final dividend of 60 US cents per share - US$3,045 million; 30 June 202
- **T1_SEC** · SEC 6-K dividend currency/record notice · https://www.sec.gov/Archives/edgar/data/811809/000119312526371991/d111252d6k.htm
  > s on a single day or an average period of days ending on or before the dividend Record Date, being 4 September 2026. The applicable foreign currency exchange rates will be announced to the market on 7 September 2026. The dividend will be paid on Wednesday, 23 September 2026. Authorised for release b
- note: ASX metadata: 2026-08-18 Dividend/Distribution - BHP
- note: ASX dividends table: 2026-09-03 ex / 2026-09-04 record / 2026-09-23 pay / USD 0.99 (Div Amount column is USD declared amount in cents; AUD equivalent differs)
- note: ASX 3A.1 PDF terms-gated; BHP IR robots-blocked (401/403); ASX dividends table + SEC 6-K used; BHP div amount declared USD 0.99 (ASX 'Div Amount' 99c is USD, not AUD); NYSE/JSE ex-dates differ by venue

### AU-CBA.AX-2026-08-12-CASH_DIVIDEND (CBA.AX, anchor 2026-08-12)
- **T1_EXCHANGE** · ASX announcement metadata (Dividend/Distribution - CBA) · https://www.asx.com.au/asx/v2/statistics/announcements.do?by=asxCode&asxCode=CBA&timeframe=Y&year=2026
  > 2026-08-12 Dividend/Distribution - CBA
- **T1_EXCHANGE_DATA** · ASX official dividends table (T1_EXCHANGE_DATA / T1-D) · https://www.asx.com.au/asx/v2/markets/dividends.do?asxCodes=cba&by=asxCodes&view=all/1000
  > CBA * COMMONWEALTH BANK. 270c 19/08/2026 20/08/2026 29/09/2026 100% Final AUD 2.7 FRANKED, 30% null
- **T3_ISSUER_IR_LEAD** · CBA dividend information · https://www.commbank.com.au/about-us/investors/dividend-information.html
  > Commonwealth Bank of Australia announced a final dividend of $2.70 per share for the second half of the financial year ended 30 June 2026.
- **T3_ISSUER_IR_LEAD** · CBA financial calendar · https://www.commbank.com.au/about-us/investors/financial-calendar.html
  > Full year results and final dividend announcement date 12 August 2026 Add Ex-dividend date for final dividend 19 August 2026 Add Record date for final dividend 20 August 2026 Add Dividend reinvestment plan (DRP) participation deadline 21 August 2026 Add Final dividend payment date 29 September 2026
- **T3_ISSUER_IR_LEAD** · CBA Appendix 3A.1 (issuer-hosted, update) · https://www.commbank.com.au/content/dam/commbank-assets/investors/2026/Dividend-Distribution-3A.1.pdf
  > 2A.4 +Record Date 20/8/2026 2A.5 Ex Date 19/8/2026 Ordinary Update/amendment to previous announcement Appendix 3A.1 - Notification of dividend / distribution Appendix 3A.1 - Notification of dividend / distribution 3 / 7 2A.6 Payment Date 29/9/2026
- note: ASX metadata: 2026-08-12 Dividend/Distribution - CBA
- note: ASX dividends table: 2026-08-19 ex / 2026-08-20 record / 2026-09-29 pay / AUD 2.7

### AU-WBC.AX-2026-11-02-CASH_DIVIDEND (WBC.AX, anchor 2026-11-02)
- **T1_EXCHANGE** · ASX announcement metadata (Dividend/Distribution - WBC) · https://www.asx.com.au/asx/v2/statistics/announcements.do?by=asxCode&asxCode=WBC&timeframe=Y&year=2026
  > 2026-11-02 Dividend/Distribution - WBC
- **T1_EXCHANGE_DATA** · ASX official dividends table (T1_EXCHANGE_DATA / T1-D) · https://www.asx.com.au/asx/v2/markets/dividends.do?asxCodes=wbc&by=asxCodes&view=all/1000
  > WBC * WESTPAC BANKING CORP 77c 05/11/2026 06/11/2026 21/12/2026 100% Final AUD 0.77 FRANKED, 30 null
- **T3_ISSUER_IR_LEAD** · WBC dividend information · https://www.westpac.com.au/about-westpac/investor-centre/dividend-information/
  > 2026 Final ordinary dividend 77 cents per share final ordinary dividend Westpac's 2026 final ordinary dividend was announced on 2 November 2026 and will be paid on 21 December 2026
- **T3_ISSUER_IR_LEAD** · WBC financial calendar · https://www.westpac.com.au/about-westpac/investor-centre/financial-information/financial-calendar/
  > Ex-dividend date for final dividend 5 November 2026 Record date for final dividend 6 November 2026 Annual General Meeting 16 December 2026 Final Dividend payable 21 December 2026
- **T3_ISSUER_IR_LEAD** · WBC FY26 results media release · https://www.westpac.com.au/about-westpac/media/media-releases/2026/2-november/
  > 77cents final dividend per share, fully franked
- note: ASX metadata: 2026-11-02 Dividend/Distribution - WBC
- note: ASX dividends table: 2026-11-05 ex / 2026-11-06 record / 2026-12-21 pay / AUD 0.77

### HK-0005.HK-2026-10-27-CASH_DIVIDEND (0005.HK, anchor 2026-10-27)
- **T1_EXCHANGE** · HKEXnews dividend announcement form · https://www1.hkexnews.hk/listedco/listconews/sehk/2026/1027/2026102700176.pdf
  > Dividend declared USD 0.1 per share Date of shareholders' approval Not applicable Information relating to Hong Kong share register Default currency and amount in which the dividend will be paid HKD amount to be announced Exchange rate To be announced Amount in which the dividend will be paid in alternative currency 1
- note: HKEXnews: Third Interim Dividend for 2026 (27/10/2026 12:00)
- note: book_close=Not applicable

### HK-0941.HK-2026-08-13-CASH_DIVIDEND (0941.HK, anchor 2026-08-13)
- **T1_EXCHANGE** · HKEXnews dividend announcement form · https://www1.hkexnews.hk/listedco/listconews/sehk/2026/0813/2026081300280.pdf
  > Dividend declared RMB 2.51 per share Date of shareholders' approval Not applicable Information relating to Hong Kong share register Default currency and amount in which the dividend will be paid HKD 2.9003 per share Exchange rate RMB 1 : HKD 1.1555 Ex-dividend date 25 August 2026 Latest time to lodge transfer documen
- note: HKEXnews: Interim Dividend for the Six Months Ended 30 June 2026 (13/08/2026 16:31)
- note: book_close=From 27 August 2026 to 31 August 2026

### HK-0016.HK-2026-09-10-CASH_DIVIDEND (0016.HK, anchor 2026-09-10)
- **T1_EXCHANGE** · HKEXnews dividend announcement form · https://www1.hkexnews.hk/listedco/listconews/sehk/2026/0910/2026091000372.pdf
  > Dividend declared HKD 2.93 per share Date of shareholders' approval 05 November 2026 Information relating to Hong Kong share register Default currency and amount in which the dividend will be paid HKD 2.93 per share Exchange rate HKD 1 : HKD 1 Ex-dividend date 10 November 2026 Latest time to lodge transfer documents 
- note: HKEXnews: Final Dividend for the year ended 30 June 2026 (10/09/2026 16:34)
- note: book_close=From 12 November 2026 to 12 November 2026

