# Five-issuer US dividend search comparison

The cohort was fixed before searching for reference releases. It comprises BBY, DRI, WSM, RSG and TROW outside the JGLO 46. The checked development reports, existing watchlists and planner regression tests had no matches for these tickers. The fixed observation window spans June 6 to December 2, 2026, inclusive, in New York dates.

Both versions receive the same tickers, window, `gpt-6.1-sol`, OpenAI Responses web search and budgets. Both use direct official-source reads and start with separate empty snapshot directories and model usage ledgers. The baseline uses commit `53124a7` plus a narrow compatibility patch for the shared OpenAI search adapter. It retains its original source discovery and document recovery rules. The runner freezes the current implementation for the challenger before either version starts. Reference values and URLs stay outside both runner inputs. Scoring opens the sealed references after both arms have sealed predictions and passed the evidence audit.

Run the comparison in the project terminal. The script uses the OpenAI key in the environment or prompts once without echoing the key. It first searches for MSFT, outside the five-stock holdout. The five-stock comparison begins after OpenAI returns a usable official-source link and the API usage receipt reconciles.

```sh
python3 tools/run_us_dividend_holdout_ab.py --plan
python3 tools/run_us_dividend_holdout_ab.py
```

The runner prints the output directory. The initial search writes `smoke.log`. Each version writes its progress to `baseline.log` or `challenger.log`. Pass `--smoke-only` to stop after the single search. Use `--resume RUN_DIRECTORY` to continue an OpenAI comparison under the same frozen inputs. After both arms finish, `comparison.json` includes reference document matches, field agreement, case states, per-ticker acquisition time and model usage, and total time and cost.

The reference set contains one issuer-supported provisional positive per ticker. The Best Buy Q3 earnings release and separate dividend notice refer to the same event. Republic Services declared its dividend on October 28 and published the cited results on October 29. Williams-Sonoma's later earnings exhibit is a document-level negative because it discusses paid dividends. A negative document the Agent never reaches is unexamined. This small sample supports reference match rates. Production verdicts remain subject to the existing cross-check and review process.

- [Best Buy quarterly results](https://investors.bestbuy.com/News--Events/news/news-details/2026/Best-Buy-Reports-Third-Quarter-Results/default.aspx) and [separate dividend notice](https://investors.bestbuy.com/News--Events/news/news-details/2026/Best-Buy-Announces-Regular-Quarterly-Cash-Dividend-bf0d2fad5/default.aspx).
- [Darden quarterly results and dividend declaration](https://investor.darden.com/news/news-details/2026/Darden-Restaurants-Reports-Fiscal-2027-First-Quarter-Results-Declares-Quarterly-Dividend-and-Reaffirms-Fiscal-2027-Outlook/default.aspx).
- [Williams-Sonoma dividend declaration](https://ir.williams-sonomainc.com/investor-information/news-releases/news-release-details/2026/Williams-Sonoma-Inc--declares-quarterly-cash-dividend-0ca7623b0/default.aspx) and [SEC earnings exhibit](https://www.sec.gov/Archives/edgar/data/719955/000071995526000244/exhibit991fy2026q3earnings.htm).
- [Republic Services quarterly release](https://investor.republicservices.com/news-releases/news-release-details/republic-services-inc-reports-third-quarter-2026-results) and [dividend history](https://investor.republicservices.com/stock-information-and-dividends).
- [T. Rowe Price quarterly declaration](https://investors.troweprice.com/news-releases/news-release-details/t-rowe-price-group-inc-declares-quarterly-dividend-3) and [dividend history](https://investors.troweprice.com/node/5931).
