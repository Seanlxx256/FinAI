# English pilot GT quote verification — 2026-12-16

- events: 6 · evidence refs checked: 26 · exact-substring failures: **0**
- method: fetch each URL with robots-respecting Fetcher (PDFKit fallback), normalize text, check quote as exact substring.

| Event | Label | Fetch | Quote match | URL |
|---|---|---|---|---|
| AU-BHP.AX-2026-08-18-CASH_DIVIDEND | primary | True | PASS | https://www.sec.gov/Archives/edgar/data/811809/000119312526355840/d54971d6k.htm |
| AU-BHP.AX-2026-08-18-CASH_DIVIDEND | ASX official dividends table | True | PASS | https://www.asx.com.au/asx/v2/markets/dividends.do?asxCodes=bhp&by=asxCodes&view=all/1000 |
| AU-BHP.AX-2026-08-18-CASH_DIVIDEND | ASX announcement metadata | True | PASS | https://www.asx.com.au/asx/v2/statistics/announcements.do?by=asxCode&asxCode=BHP&timeframe=Y&year=2026 |
| AU-BHP.AX-2026-08-18-CASH_DIVIDEND | SEC 6-K currency/record notice (filed 2026-08-28) | True | PASS | https://www.sec.gov/Archives/edgar/data/811809/000119312526371991/d111252d6k.htm |
| AU-CBA.AX-2026-08-12-CASH_DIVIDEND | primary | True | PASS | https://www.asx.com.au/asx/v2/markets/dividends.do?asxCodes=cba&by=asxCodes&view=all/1000 |
| AU-CBA.AX-2026-08-12-CASH_DIVIDEND | ASX announcement metadata | True | PASS | https://www.asx.com.au/asx/v2/statistics/announcements.do?by=asxCode&asxCode=CBA&timeframe=Y&year=2026 |
| AU-CBA.AX-2026-08-12-CASH_DIVIDEND | CBA dividend information | True | PASS | https://www.commbank.com.au/about-us/investors/dividend-information.html |
| AU-CBA.AX-2026-08-12-CASH_DIVIDEND | CBA financial calendar FY26 | True | PASS | https://www.commbank.com.au/about-us/investors/financial-calendar.html |
| AU-CBA.AX-2026-08-12-CASH_DIVIDEND | CBA issuer-hosted Appendix 3A.1 update (dated 21/9/2026; update, not declaration) | True | PASS | https://www.commbank.com.au/content/dam/commbank-assets/investors/2026/Dividend-Distribution-3A.1.pdf |
| AU-WBC.AX-2026-11-02-CASH_DIVIDEND | primary | True | PASS | https://www.asx.com.au/asx/v2/markets/dividends.do?asxCodes=wbc&by=asxCodes&view=all/1000 |
| AU-WBC.AX-2026-11-02-CASH_DIVIDEND | ASX announcement metadata | True | PASS | https://www.asx.com.au/asx/v2/statistics/announcements.do?by=asxCode&asxCode=WBC&timeframe=Y&year=2026 |
| AU-WBC.AX-2026-11-02-CASH_DIVIDEND | WBC dividend information | True | PASS | https://www.westpac.com.au/about-westpac/investor-centre/dividend-information/ |
| AU-WBC.AX-2026-11-02-CASH_DIVIDEND | WBC financial calendar | True | PASS | https://www.westpac.com.au/about-westpac/investor-centre/financial-information/financial-calendar/ |
| AU-WBC.AX-2026-11-02-CASH_DIVIDEND | WBC FY26 results media release | True | PASS | https://www.westpac.com.au/about-westpac/media/media-releases/2026/2-november/ |
| HK-0005.HK-2026-10-27-CASH_DIVIDEND | primary | True | PASS | https://www1.hkexnews.hk/listedco/listconews/sehk/2026/1027/2026102700176.pdf |
| HK-0005.HK-2026-10-27-CASH_DIVIDEND | HKEXnews EF002 — Other information (Directors approval / pay / record) | True | PASS | https://www1.hkexnews.hk/listedco/listconews/sehk/2026/1027/2026102700176.pdf |
| HK-0005.HK-2026-10-27-CASH_DIVIDEND | HKEXnews rate-fix update (filed 2026-12-07; announcement date remains 2026-10-27) | True | PASS | https://www1.hkexnews.hk/listedco/listconews/sehk/2026/1207/2026120701749.pdf |
| HK-0005.HK-2026-10-27-CASH_DIVIDEND | HSBC IR dividend timetable | True | PASS | https://www.hsbc.com/investors/shareholder-and-dividend-information/dividend-information-and-timetable |
| HK-0941.HK-2026-08-13-CASH_DIVIDEND | primary | True | PASS | https://www1.hkexnews.hk/listedco/listconews/sehk/2026/0813/2026081300280.pdf |
| HK-0941.HK-2026-08-13-CASH_DIVIDEND | HKEXnews updated form (filed 2026-08-14; retains announcement date 2026-08-13) | True | PASS | https://www1.hkexnews.hk/listedco/listconews/sehk/2026/0814/2026081400069.pdf |
| HK-0941.HK-2026-08-13-CASH_DIVIDEND | China Mobile 2026 interim results (HKEXnews) | True | PASS | https://www1.hkexnews.hk/listedco/listconews/sehk/2026/0813/2026081300218.pdf |
| HK-0941.HK-2026-08-13-CASH_DIVIDEND | China Mobile IR dividend history | True | PASS | https://www.chinamobileltd.com/en/ir/dividend.php |
| HK-0016.HK-2026-09-10-CASH_DIVIDEND | primary | True | PASS | https://www1.hkexnews.hk/listedco/listconews/sehk/2026/0910/2026091000372.pdf |
| HK-0016.HK-2026-09-10-CASH_DIVIDEND | SHKP annual results FY2025/26 (HKEXnews) | True | PASS | https://www1.hkexnews.hk/listedco/listconews/sehk/2026/0910/2026091000334.pdf |
| HK-0016.HK-2026-09-10-CASH_DIVIDEND | SHKP AGM poll results (2026-11-05) | True | PASS | https://www1.hkexnews.hk/listedco/listconews/sehk/2026/1105/2026110500744.pdf |
| HK-0016.HK-2026-09-10-CASH_DIVIDEND | SHKP IR dividend history | True | PASS | https://www.shkp.com/en-US/investor-relations/stock-information/dividend-history |
