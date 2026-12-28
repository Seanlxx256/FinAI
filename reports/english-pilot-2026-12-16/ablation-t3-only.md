# English-market pilot runner (AU + HK) — 2026-12-16

- mode: **t3-only** · rules-only (no LLM, no T2 hint) · events: 6
- **core PASS (amount/record/pay): 2/6** · 5-field all PASS (incl announcement/ex): 2/6 · v2 lifecycle+currency PASS: 2/6
- allowed tiers: T3_ISSUER_IR_LEAD; tiers actually used: ['T3_ISSUER_IR_LEAD']

| Event | Market | Core | 5-field | v2 | Amount | Ex | Record | Pay | Currency | Approval | Status | Tiers | Missing |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| AU-BHP.AX-2026-08-18-CASH_DIVIDEND | AU | FAIL | FAIL | FAIL | None  ❌ | None ❌ | None ❌ | None ❌ | None ❌ | None ❌ | None ❌ |  | announcement_date,amount_per_share,record_date,payment_date,ex_date,currency,period_type,frequency,approval_required,event_status,announcement_status |
| AU-CBA.AX-2026-08-12-CASH_DIVIDEND | AU | PASS | PASS | PASS | 2.7 AUD ✅ | 2026-08-19 ✅ | 2026-08-20 ✅ | 2026-09-29 ✅ | AUD ✅ | False ✅ | paid ✅ | T3_ISSUER_IR_LEAD | - |
| AU-WBC.AX-2026-11-02-CASH_DIVIDEND | AU | PASS | PASS | PASS | 0.77 AUD ✅ | 2026-11-05 ✅ | 2026-11-06 ✅ | 2026-12-21 ✅ | AUD ✅ | False ✅ | approved ✅ | T3_ISSUER_IR_LEAD | - |
| HK-0005.HK-2026-10-27-CASH_DIVIDEND | HK | FAIL | FAIL | FAIL | None  ❌ | None ❌ | None ❌ | None ❌ | None ❌ | None ❌ | None ❌ |  | announcement_date,amount_per_share,record_date,payment_date,ex_date,currency,period_type,frequency,approval_required,event_status,announcement_status |
| HK-0941.HK-2026-08-13-CASH_DIVIDEND | HK | FAIL | FAIL | FAIL | None  ❌ | None ❌ | None ❌ | None ❌ | None ❌ | None ❌ | None ❌ |  | announcement_date,amount_per_share,record_date,payment_date,ex_date,currency,period_type,frequency,approval_required,event_status,announcement_status |
| HK-0016.HK-2026-09-10-CASH_DIVIDEND | HK | FAIL | FAIL | FAIL | None  ❌ | None ❌ | None ❌ | None ❌ | None ❌ | None ❌ | None ❌ |  | announcement_date,amount_per_share,record_date,payment_date,ex_date,currency,period_type,frequency,approval_required,approval_date,event_status,announcement_status |

## Per-field accuracy

| Field | Pass |
|---|---|
| announcement_date | 2/6 |
| amount_per_share | 2/6 |
| record_date | 2/6 |
| payment_date | 2/6 |
| ex_date | 2/6 |
| currency | 2/6 |
| period_type | 2/6 |
| frequency | 2/6 |
| approval_required | 2/6 |
| approval_date | 5/6 |
| event_status | 2/6 |
| announcement_status | 2/6 |

## Per-event evidence & notes

### AU-BHP.AX-2026-08-18-CASH_DIVIDEND (BHP.AX, anchor 2026-08-18)
- note: ASX 3A.1 PDF terms-gated; BHP IR robots-blocked (401/403); ASX dividends table + SEC 6-K used; BHP div amount declared USD 0.99 (ASX 'Div Amount' 99c is USD, not AUD); NYSE/JSE ex-dates differ by venue
- ERROR: incomplete_fields

### AU-CBA.AX-2026-08-12-CASH_DIVIDEND (CBA.AX, anchor 2026-08-12)
- **T3_ISSUER_IR_LEAD** · CBA dividend information · https://www.commbank.com.au/about-us/investors/dividend-information.html
  > Commonwealth Bank of Australia announced a final dividend of $2.70 per share for the second half of the financial year ended 30 June 2026.
- **T3_ISSUER_IR_LEAD** · CBA financial calendar · https://www.commbank.com.au/about-us/investors/financial-calendar.html
  > Full year results and final dividend announcement date 12 August 2026 Add Ex-dividend date for final dividend 19 August 2026 Add Record date for final dividend 20 August 2026 Add Dividend reinvestment plan (DRP) participation deadline 21 August 2026 Add Final dividend payment date 29 September 2026
- **T3_ISSUER_IR_LEAD** · CBA Appendix 3A.1 (issuer-hosted, update) · https://www.commbank.com.au/content/dam/commbank-assets/investors/2026/Dividend-Distribution-3A.1.pdf
  > 2A.4 +Record Date 20/8/2026 2A.5 Ex Date 19/8/2026 Ordinary Update/amendment to previous announcement Appendix 3A.1 - Notification of dividend / distribution Appendix 3A.1 - Notification of dividend / distribution 3 / 7 2A.6 Payment Date 29/9/2026

### AU-WBC.AX-2026-11-02-CASH_DIVIDEND (WBC.AX, anchor 2026-11-02)
- **T3_ISSUER_IR_LEAD** · WBC dividend information · https://www.westpac.com.au/about-westpac/investor-centre/dividend-information/
  > 2026 Final ordinary dividend 77 cents per share final ordinary dividend Westpac's 2026 final ordinary dividend was announced on 2 November 2026 and will be paid on 21 December 2026
- **T3_ISSUER_IR_LEAD** · WBC financial calendar · https://www.westpac.com.au/about-westpac/investor-centre/financial-information/financial-calendar/
  > Ex-dividend date for final dividend 5 November 2026 Record date for final dividend 6 November 2026 Annual General Meeting 16 December 2026 Final Dividend payable 21 December 2026
- **T3_ISSUER_IR_LEAD** · WBC FY26 results media release · https://www.westpac.com.au/about-westpac/media/media-releases/2026/2-november/
  > 77cents final dividend per share, fully franked

### HK-0005.HK-2026-10-27-CASH_DIVIDEND (0005.HK, anchor 2026-10-27)
- ERROR: no_hkex_dividend_form

### HK-0941.HK-2026-08-13-CASH_DIVIDEND (0941.HK, anchor 2026-08-13)
- ERROR: no_hkex_dividend_form

### HK-0016.HK-2026-09-10-CASH_DIVIDEND (0016.HK, anchor 2026-09-10)
- ERROR: no_hkex_dividend_form

