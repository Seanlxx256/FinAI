# P0 human review dossier - real cases

Nothing in this file is a human judgement. Every verdict cell is blank.
Sign-off must be entered by a person; the machine must not fill it.

## AAPL-2026-11-12

- pipeline status: **VERIFIED** (ALL_FIELDS_EVIDENCED)
- claim source: https://stockanalysis.com/stocks/aapl/dividend/
- label source: machine_attestation

- `distribution_amount`: claim 0.270 -> **SUPPORTED** value 0.27
  - quote: "Thanks to our very high levels of customer satisfaction and loyalty, our installed base of active devices reached a new all-time high across all major product categories and geographic segments.” Apple’s board of directors has declared a cash dividend of $0.27 per share of the Company’s common stock"
  - span [2006, 2033] in https://www.sec.gov/Archives/edgar/data/320193/000032019326000024/a8-kex991q4202609262026.htm
  - snapshot `/Users/slxx256/Desktop/QIS/data/snapshots/9a/9a9cd364261c994395c58b05bb3318d82a3095f7e453243f9c031e052570aa54.body`
- `currency`: claim USD -> **DERIVED** value USD
  - quote: "Thanks to our very high levels of customer satisfaction and loyalty, our installed base of active devices reached a new all-time high across all major product categories and geographic segments.” Apple’s board of directors has declared a cash dividend of $0.27 per share of the Company’s common stock"
  - span [2006, 2033] in https://www.sec.gov/Archives/edgar/data/320193/000032019326000024/a8-kex991q4202609262026.htm
  - snapshot `/Users/slxx256/Desktop/QIS/data/snapshots/9a/9a9cd364261c994395c58b05bb3318d82a3095f7e453243f9c031e052570aa54.body`
- `ex_date`: claim 2026-11-12 -> **DERIVED** value 2026-11-12
  - quote: "The dividend is payable on November 16, 2026, to shareholders of record as of the close of business on November 12, 2026"
  - span [2114, 2185] in https://www.sec.gov/Archives/edgar/data/320193/000032019326000024/a8-kex991q4202609262026.htm
  - snapshot `/Users/slxx256/Desktop/QIS/data/snapshots/9a/9a9cd364261c994395c58b05bb3318d82a3095f7e453243f9c031e052570aa54.body`
- `record_date`: claim 2026-11-12 -> **SUPPORTED** value 2026-11-12
  - quote: "The dividend is payable on November 16, 2026, to shareholders of record as of the close of business on November 12, 2026"
  - span [2114, 2185] in https://www.sec.gov/Archives/edgar/data/320193/000032019326000024/a8-kex991q4202609262026.htm
  - snapshot `/Users/slxx256/Desktop/QIS/data/snapshots/9a/9a9cd364261c994395c58b05bb3318d82a3095f7e453243f9c031e052570aa54.body`
- `pay_date`: claim 2026-11-16 -> **SUPPORTED** value 2026-11-16
  - quote: "The dividend is payable on November 16, 2026, to shareholders of record as of the close of business on November 12, 2026"
  - span [2081, 2109] in https://www.sec.gov/Archives/edgar/data/320193/000032019326000024/a8-kex991q4202609262026.htm
  - snapshot `/Users/slxx256/Desktop/QIS/data/snapshots/9a/9a9cd364261c994395c58b05bb3318d82a3095f7e453243f9c031e052570aa54.body`

## MSFT-2026-11-19

- pipeline status: **VERIFIED** (ALL_FIELDS_EVIDENCED)
- claim source: https://stockanalysis.com/stocks/msft/dividend/
- label source: machine_attestation

- `distribution_amount`: claim 0.980 -> **SUPPORTED** value 0.98
  - quote: "September 15, 2026 November 19, 2026 December 10, 2026 $ 0.98 $ 7,279"
  - span [76338, 76407] in https://www.sec.gov/Archives/edgar/data/789019/000119312526436133/msft-20260930.htm
  - snapshot `/Users/slxx256/Desktop/QIS/data/snapshots/04/049d1a9065596b53d97f2b5ac0b7497276b0d39a4832a0023cdcf8cec42fb517.body`
- `currency`: claim USD -> **DERIVED** value USD
  - quote: "September 15, 2026 November 19, 2026 December 10, 2026 $ 0.98 $ 7,279"
  - span [76338, 76407] in https://www.sec.gov/Archives/edgar/data/789019/000119312526436133/msft-20260930.htm
  - snapshot `/Users/slxx256/Desktop/QIS/data/snapshots/04/049d1a9065596b53d97f2b5ac0b7497276b0d39a4832a0023cdcf8cec42fb517.body`
- `ex_date`: claim 2026-11-19 -> **DERIVED** value 2026-11-19
  - quote: "September 15, 2026 November 19, 2026 December 10, 2026 $ 0.98 $ 7,279"
  - span [76338, 76407] in https://www.sec.gov/Archives/edgar/data/789019/000119312526436133/msft-20260930.htm
  - snapshot `/Users/slxx256/Desktop/QIS/data/snapshots/04/049d1a9065596b53d97f2b5ac0b7497276b0d39a4832a0023cdcf8cec42fb517.body`
- `record_date`: claim 2026-11-19 -> **SUPPORTED** value 2026-11-19
  - quote: "September 15, 2026 November 19, 2026 December 10, 2026 $ 0.98 $ 7,279"
  - span [76338, 76407] in https://www.sec.gov/Archives/edgar/data/789019/000119312526436133/msft-20260930.htm
  - snapshot `/Users/slxx256/Desktop/QIS/data/snapshots/04/049d1a9065596b53d97f2b5ac0b7497276b0d39a4832a0023cdcf8cec42fb517.body`
- `pay_date`: claim 2026-12-10 -> **SUPPORTED** value 2026-12-10
  - quote: "September 15, 2026 November 19, 2026 December 10, 2026 $ 0.98 $ 7,279"
  - span [76338, 76407] in https://www.sec.gov/Archives/edgar/data/789019/000119312526436133/msft-20260930.htm
  - snapshot `/Users/slxx256/Desktop/QIS/data/snapshots/04/049d1a9065596b53d97f2b5ac0b7497276b0d39a4832a0023cdcf8cec42fb517.body`

## KO-2026-09-15

- pipeline status: **VERIFIED** (ALL_FIELDS_EVIDENCED)
- claim source: https://stockanalysis.com/stocks/ko/dividend/
- label source: machine_attestation

- `distribution_amount`: claim 0.530 -> **SUPPORTED** value 0.53
  - quote: "Our Board of Directors approved the Company’s regular quarterly dividend of $0.53 per share at its July 2026 meeting"
  - span [213527, 213554] in https://www.sec.gov/Archives/edgar/data/21344/000162828026050503/ko-20260703.htm
  - snapshot `/Users/slxx256/Desktop/QIS/data/snapshots/48/48858d2585c59704b463ba59a01562f548aff04aeeedb50e9521e2123bd75f46.body`
- `currency`: claim USD -> **DERIVED** value USD
  - quote: "Our Board of Directors approved the Company’s regular quarterly dividend of $0.53 per share at its July 2026 meeting"
  - span [213527, 213554] in https://www.sec.gov/Archives/edgar/data/21344/000162828026050503/ko-20260703.htm
  - snapshot `/Users/slxx256/Desktop/QIS/data/snapshots/48/48858d2585c59704b463ba59a01562f548aff04aeeedb50e9521e2123bd75f46.body`
- `ex_date`: claim 2026-09-15 -> **DERIVED** value 2026-09-15
  - quote: "This dividend is payable on October 1, 2026 to shareowners of record as of the close of business on September 15, 2026"
  - span [213628, 213699] in https://www.sec.gov/Archives/edgar/data/21344/000162828026050503/ko-20260703.htm
  - snapshot `/Users/slxx256/Desktop/QIS/data/snapshots/48/48858d2585c59704b463ba59a01562f548aff04aeeedb50e9521e2123bd75f46.body`
- `record_date`: claim 2026-09-15 -> **SUPPORTED** value 2026-09-15
  - quote: "This dividend is payable on October 1, 2026 to shareowners of record as of the close of business on September 15, 2026"
  - span [213628, 213699] in https://www.sec.gov/Archives/edgar/data/21344/000162828026050503/ko-20260703.htm
  - snapshot `/Users/slxx256/Desktop/QIS/data/snapshots/48/48858d2585c59704b463ba59a01562f548aff04aeeedb50e9521e2123bd75f46.body`
- `pay_date`: claim 2026-10-01 -> **SUPPORTED** value 2026-10-01
  - quote: "This dividend is payable on October 1, 2026 to shareowners of record as of the close of business on September 15, 2026"
  - span [213598, 213624] in https://www.sec.gov/Archives/edgar/data/21344/000162828026050503/ko-20260703.htm
  - snapshot `/Users/slxx256/Desktop/QIS/data/snapshots/48/48858d2585c59704b463ba59a01562f548aff04aeeedb50e9521e2123bd75f46.body`

## JNJ-2026-11-24

- pipeline status: **BLOCKED** (EVENT_IDENTITY_UNMATCHED, FIELD_MISSING, NON_CRITICAL_MISSING)
- claim source: https://stockanalysis.com/stocks/jnj/dividend/
- label source: pending_review

- `distribution_amount`: claim 1.340 -> **MISSING**, no evidence located
- `currency`: claim USD -> **MISSING**, no evidence located
- `ex_date`: claim 2026-11-24 -> **MISSING**, no evidence located
- `record_date`: claim 2026-11-24 -> **MISSING**, no evidence located
- `pay_date`: claim 2026-12-08 -> **MISSING**, no evidence located

## PG-2026-10-23

- pipeline status: **BLOCKED** (NO_EVIDENCE_FOUND, FIELD_MISSING, NON_CRITICAL_MISSING)
- claim source: https://stockanalysis.com/stocks/pg/dividend/
- label source: pending_review

- `distribution_amount`: claim 1.0885 -> **MISSING**, no evidence located
- `currency`: claim USD -> **MISSING**, no evidence located
- `ex_date`: claim 2026-10-23 -> **MISSING**, no evidence located
- `record_date`: claim 2026-10-23 -> **MISSING**, no evidence located
- `pay_date`: claim 2026-11-16 -> **MISSING**, no evidence located

## O-2026-10-30

- pipeline status: **BLOCKED** (EVENT_IDENTITY_UNMATCHED, FIELD_MISSING, NON_CRITICAL_MISSING)
- claim source: https://stockanalysis.com/stocks/o/dividend/
- label source: pending_review

- `distribution_amount`: claim 0.2715 -> **MISSING**, no evidence located
- `currency`: claim USD -> **MISSING**, no evidence located
- `ex_date`: claim 2026-10-30 -> **MISSING**, no evidence located
- `record_date`: claim 2026-10-30 -> **MISSING**, no evidence located
- `pay_date`: claim 2026-11-13 -> **MISSING**, no evidence located

## MAIN-2026-11-06

- pipeline status: **BLOCKED** (EVENT_IDENTITY_UNMATCHED, FIELD_MISSING, NON_CRITICAL_MISSING)
- claim source: https://stockanalysis.com/stocks/main/dividend/
- label source: pending_review

- `distribution_amount`: claim 0.265 -> **MISSING**, no evidence located
- `currency`: claim USD -> **MISSING**, no evidence located
- `ex_date`: claim 2026-11-06 -> **MISSING**, no evidence located
- `record_date`: claim 2026-11-06 -> **MISSING**, no evidence located
- `pay_date`: claim 2026-11-13 -> **MISSING**, no evidence located

## VZ-2026-10-09

- pipeline status: **BLOCKED** (NO_EVIDENCE_FOUND, FIELD_MISSING, NON_CRITICAL_MISSING)
- claim source: https://stockanalysis.com/stocks/vz/dividend/
- label source: pending_review

- `distribution_amount`: claim 0.7075 -> **MISSING**, no evidence located
- `currency`: claim USD -> **MISSING**, no evidence located
- `ex_date`: claim 2026-10-09 -> **MISSING**, no evidence located
- `record_date`: claim 2026-10-09 -> **MISSING**, no evidence located
- `pay_date`: claim 2026-11-02 -> **MISSING**, no evidence located

## PEP-2026-09-04

- pipeline status: **BLOCKED** (EVENT_IDENTITY_UNMATCHED, FIELD_MISSING, NON_CRITICAL_MISSING)
- claim source: https://stockanalysis.com/stocks/pep/dividend/
- label source: pending_review

- `distribution_amount`: claim 1.480 -> **SUPPORTED** value 1.48
  - quote: "CommonStockDividendsPerShareDeclared = 1.48 USD/shares for the period 2026-06-14 to 2026-09-05, reported on form 10-Q filed 2026-10-08 (accession 0000077476-26-000048)"
  - span [0, 167] in https://data.sec.gov/api/xbrl/companyconcept/CIK0000077476/us-gaap/CommonStockDividendsPerShareDeclared.json
  - snapshot `/Users/slxx256/Desktop/QIS/data/snapshots/a8/a809770b093bf568fb9dbedbbc412aca5a0ae387724aaab9a4107ac052e46f29.body`
- `currency`: claim USD -> **SUPPORTED** value USD
  - quote: "CommonStockDividendsPerShareDeclared = 1.48 USD/shares for the period 2026-06-14 to 2026-09-05, reported on form 10-Q filed 2026-10-08 (accession 0000077476-26-000048)"
  - span [0, 167] in https://data.sec.gov/api/xbrl/companyconcept/CIK0000077476/us-gaap/CommonStockDividendsPerShareDeclared.json
  - snapshot `/Users/slxx256/Desktop/QIS/data/snapshots/a8/a809770b093bf568fb9dbedbbc412aca5a0ae387724aaab9a4107ac052e46f29.body`
- `ex_date`: claim 2026-09-04 -> **MISSING**, no evidence located
- `record_date`: claim 2026-09-04 -> **MISSING**, no evidence located
- `pay_date`: claim 2026-09-30 -> **MISSING**, no evidence located

## XOM-2026-11-16

- pipeline status: **VERIFIED** (ALL_FIELDS_EVIDENCED)
- claim source: https://stockanalysis.com/stocks/xom/dividend/
- label source: machine_attestation

- `distribution_amount`: claim 1.070 -> **SUPPORTED** value 1.07
  - quote: "Declared a fourth-quarter dividend of $1.07 per share, payable on December 10, 2026, to shareholders of record of common stock at the close of business on November 16, 2026 2 EARNINGS AND VOLUME SUMMARY BY SEGMENT 3Q26 2Q26 Dollars in millions (unless otherwise noted) YTD 2026 YTD 2025 Earnings/(Loss) (U.S"
  - span [3308, 3335] in https://www.sec.gov/Archives/edgar/data/2115436/000211543626000018/livef8k3q26991.htm
  - snapshot `/Users/slxx256/Desktop/QIS/data/snapshots/1d/1db1deaa722d048df657f7f3d155c563d6f0d0beacdb1375b27b26f27d2bf49e.body`
- `currency`: claim USD -> **DERIVED** value USD
  - quote: "Declared a fourth-quarter dividend of $1.07 per share, payable on December 10, 2026, to shareholders of record of common stock at the close of business on November 16, 2026 2 EARNINGS AND VOLUME SUMMARY BY SEGMENT 3Q26 2Q26 Dollars in millions (unless otherwise noted) YTD 2026 YTD 2025 Earnings/(Loss) (U.S"
  - span [3308, 3335] in https://www.sec.gov/Archives/edgar/data/2115436/000211543626000018/livef8k3q26991.htm
  - snapshot `/Users/slxx256/Desktop/QIS/data/snapshots/1d/1db1deaa722d048df657f7f3d155c563d6f0d0beacdb1375b27b26f27d2bf49e.body`
- `ex_date`: claim 2026-11-16 -> **DERIVED** value 2026-11-16
  - quote: "Declared a fourth-quarter dividend of $1.07 per share, payable on December 10, 2026, to shareholders of record of common stock at the close of business on November 16, 2026 2 EARNINGS AND VOLUME SUMMARY BY SEGMENT 3Q26 2Q26 Dollars in millions (unless otherwise noted) YTD 2026 YTD 2025 Earnings/(Loss) (U.S"
  - span [3370, 3454] in https://www.sec.gov/Archives/edgar/data/2115436/000211543626000018/livef8k3q26991.htm
  - snapshot `/Users/slxx256/Desktop/QIS/data/snapshots/1d/1db1deaa722d048df657f7f3d155c563d6f0d0beacdb1375b27b26f27d2bf49e.body`
- `record_date`: claim 2026-11-16 -> **SUPPORTED** value 2026-11-16
  - quote: "Declared a fourth-quarter dividend of $1.07 per share, payable on December 10, 2026, to shareholders of record of common stock at the close of business on November 16, 2026 2 EARNINGS AND VOLUME SUMMARY BY SEGMENT 3Q26 2Q26 Dollars in millions (unless otherwise noted) YTD 2026 YTD 2025 Earnings/(Loss) (U.S"
  - span [3370, 3454] in https://www.sec.gov/Archives/edgar/data/2115436/000211543626000018/livef8k3q26991.htm
  - snapshot `/Users/slxx256/Desktop/QIS/data/snapshots/1d/1db1deaa722d048df657f7f3d155c563d6f0d0beacdb1375b27b26f27d2bf49e.body`
- `pay_date`: claim 2026-12-10 -> **SUPPORTED** value 2026-12-10
  - quote: "Declared a fourth-quarter dividend of $1.07 per share, payable on December 10, 2026, to shareholders of record of common stock at the close of business on November 16, 2026 2 EARNINGS AND VOLUME SUMMARY BY SEGMENT 3Q26 2Q26 Dollars in millions (unless otherwise noted) YTD 2026 YTD 2025 Earnings/(Loss) (U.S"
  - span [3337, 3365] in https://www.sec.gov/Archives/edgar/data/2115436/000211543626000018/livef8k3q26991.htm
  - snapshot `/Users/slxx256/Desktop/QIS/data/snapshots/1d/1db1deaa722d048df657f7f3d155c563d6f0d0beacdb1375b27b26f27d2bf49e.body`

## HD-2026-09-03

- pipeline status: **VERIFIED** (ALL_FIELDS_EVIDENCED)
- claim source: https://stockanalysis.com/stocks/hd/dividend/
- label source: pending_review

- `distribution_amount`: claim 2.330 -> **SUPPORTED** value 2.330000
  - quote: "08/20/26 09/03/26 09/03/26 09/17/26 $2.330000 Cash, quarterly"
  - span [1683, 1744] in https://ir.homedepot.com/stock-information/dividend-history
  - snapshot `/Users/slxx256/Desktop/QIS/data/snapshots/d5/d58a38333839994ea3a2f9d6427ad36e886d2add6fa8310225c36980cf290364.body`
- `currency`: claim USD -> **DERIVED** value USD
  - quote: "08/20/26 09/03/26 09/03/26 09/17/26 $2.330000 Cash, quarterly"
  - span [1683, 1744] in https://ir.homedepot.com/stock-information/dividend-history
  - snapshot `/Users/slxx256/Desktop/QIS/data/snapshots/d5/d58a38333839994ea3a2f9d6427ad36e886d2add6fa8310225c36980cf290364.body`
- `ex_date`: claim 2026-09-03 -> **SUPPORTED** value 2026-09-03
  - quote: "08/20/26 09/03/26 09/03/26 09/17/26 $2.330000 Cash, quarterly"
  - span [1683, 1744] in https://ir.homedepot.com/stock-information/dividend-history
  - snapshot `/Users/slxx256/Desktop/QIS/data/snapshots/d5/d58a38333839994ea3a2f9d6427ad36e886d2add6fa8310225c36980cf290364.body`
- `record_date`: claim 2026-09-03 -> **SUPPORTED** value 2026-09-03
  - quote: "08/20/26 09/03/26 09/03/26 09/17/26 $2.330000 Cash, quarterly"
  - span [1683, 1744] in https://ir.homedepot.com/stock-information/dividend-history
  - snapshot `/Users/slxx256/Desktop/QIS/data/snapshots/d5/d58a38333839994ea3a2f9d6427ad36e886d2add6fa8310225c36980cf290364.body`
- `pay_date`: claim 2026-09-17 -> **SUPPORTED** value 2026-09-17
  - quote: "08/20/26 09/03/26 09/03/26 09/17/26 $2.330000 Cash, quarterly"
  - span [1683, 1744] in https://ir.homedepot.com/stock-information/dividend-history
  - snapshot `/Users/slxx256/Desktop/QIS/data/snapshots/d5/d58a38333839994ea3a2f9d6427ad36e886d2add6fa8310225c36980cf290364.body`

## IBM-2026-11-10

- pipeline status: **VERIFIED** (ALL_FIELDS_EVIDENCED)
- claim source: https://stockanalysis.com/stocks/ibm/dividend/
- label source: machine_attestation

- `distribution_amount`: claim 1.690 -> **SUPPORTED** value 1.69
  - quote: "Subsequent Events : On October 21, 2026, the company announced that the Board of Directors approved a quarterly dividend of $ 1.69 per common share"
  - span [170338, 170373] in https://www.sec.gov/Archives/edgar/data/51143/000005114326000095/ibm-20260930.htm
  - snapshot `/Users/slxx256/Desktop/QIS/data/snapshots/ec/ec60f2447e62f8488a4e1f1fa1e5d4a1c3440f0f027983a8ca0fbeae421f2104.body`
- `currency`: claim USD -> **DERIVED** value USD
  - quote: "Subsequent Events : On October 21, 2026, the company announced that the Board of Directors approved a quarterly dividend of $ 1.69 per common share"
  - span [170338, 170373] in https://www.sec.gov/Archives/edgar/data/51143/000005114326000095/ibm-20260930.htm
  - snapshot `/Users/slxx256/Desktop/QIS/data/snapshots/ec/ec60f2447e62f8488a4e1f1fa1e5d4a1c3440f0f027983a8ca0fbeae421f2104.body`
- `ex_date`: claim 2026-11-10 -> **DERIVED** value 2026-11-10
  - quote: "The dividend is payable December 10, 2026 to stockholders of record on November 10, 2026"
  - span [170420, 170463] in https://www.sec.gov/Archives/edgar/data/51143/000005114326000095/ibm-20260930.htm
  - snapshot `/Users/slxx256/Desktop/QIS/data/snapshots/ec/ec60f2447e62f8488a4e1f1fa1e5d4a1c3440f0f027983a8ca0fbeae421f2104.body`
- `record_date`: claim 2026-11-10 -> **SUPPORTED** value 2026-11-10
  - quote: "The dividend is payable December 10, 2026 to stockholders of record on November 10, 2026"
  - span [170420, 170463] in https://www.sec.gov/Archives/edgar/data/51143/000005114326000095/ibm-20260930.htm
  - snapshot `/Users/slxx256/Desktop/QIS/data/snapshots/ec/ec60f2447e62f8488a4e1f1fa1e5d4a1c3440f0f027983a8ca0fbeae421f2104.body`
- `pay_date`: claim 2026-12-10 -> **SUPPORTED** value 2026-12-10
  - quote: "The dividend is payable December 10, 2026 to stockholders of record on November 10, 2026"
  - span [170391, 170416] in https://www.sec.gov/Archives/edgar/data/51143/000005114326000095/ibm-20260930.htm
  - snapshot `/Users/slxx256/Desktop/QIS/data/snapshots/ec/ec60f2447e62f8488a4e1f1fa1e5d4a1c3440f0f027983a8ca0fbeae421f2104.body`

## AVGO-2026-09-21

- pipeline status: **VERIFIED** (ALL_FIELDS_EVIDENCED)
- claim source: https://stockanalysis.com/stocks/avgo/dividend/
- label source: machine_attestation

- `distribution_amount`: claim 0.650 -> **SUPPORTED** value 0.65
  - quote: "Subsequent Events Cash Dividends Declared On September 1, 2026 , our Board of Directors declared a quarterly cash dividend of $ 0.65 per share on our common stock, payable on September 30, 2026 to stockholders of record on September 21, 2026"
  - span [72453, 72481] in https://www.sec.gov/Archives/edgar/data/1730168/000173016826000080/avgo-20260802.htm
  - snapshot `/Users/slxx256/Desktop/QIS/data/snapshots/72/721a96cd48f28b4c0aa3b0d96426c9b7f35ae0485da7fab581693b75009f979e.body`
- `currency`: claim USD -> **DERIVED** value USD
  - quote: "Subsequent Events Cash Dividends Declared On September 1, 2026 , our Board of Directors declared a quarterly cash dividend of $ 0.65 per share on our common stock, payable on September 30, 2026 to stockholders of record on September 21, 2026"
  - span [72453, 72481] in https://www.sec.gov/Archives/edgar/data/1730168/000173016826000080/avgo-20260802.htm
  - snapshot `/Users/slxx256/Desktop/QIS/data/snapshots/72/721a96cd48f28b4c0aa3b0d96426c9b7f35ae0485da7fab581693b75009f979e.body`
- `ex_date`: claim 2026-09-21 -> **DERIVED** value 2026-09-21
  - quote: "Subsequent Events Cash Dividends Declared On September 1, 2026 , our Board of Directors declared a quarterly cash dividend of $ 0.65 per share on our common stock, payable on September 30, 2026 to stockholders of record on September 21, 2026"
  - span [72536, 72580] in https://www.sec.gov/Archives/edgar/data/1730168/000173016826000080/avgo-20260802.htm
  - snapshot `/Users/slxx256/Desktop/QIS/data/snapshots/72/721a96cd48f28b4c0aa3b0d96426c9b7f35ae0485da7fab581693b75009f979e.body`
- `record_date`: claim 2026-09-21 -> **SUPPORTED** value 2026-09-21
  - quote: "Subsequent Events Cash Dividends Declared On September 1, 2026 , our Board of Directors declared a quarterly cash dividend of $ 0.65 per share on our common stock, payable on September 30, 2026 to stockholders of record on September 21, 2026"
  - span [72536, 72580] in https://www.sec.gov/Archives/edgar/data/1730168/000173016826000080/avgo-20260802.htm
  - snapshot `/Users/slxx256/Desktop/QIS/data/snapshots/72/721a96cd48f28b4c0aa3b0d96426c9b7f35ae0485da7fab581693b75009f979e.body`
- `pay_date`: claim 2026-09-30 -> **SUPPORTED** value 2026-09-30
  - quote: "Subsequent Events Cash Dividends Declared On September 1, 2026 , our Board of Directors declared a quarterly cash dividend of $ 0.65 per share on our common stock, payable on September 30, 2026 to stockholders of record on September 21, 2026"
  - span [72503, 72532] in https://www.sec.gov/Archives/edgar/data/1730168/000173016826000080/avgo-20260802.htm
  - snapshot `/Users/slxx256/Desktop/QIS/data/snapshots/72/721a96cd48f28b4c0aa3b0d96426c9b7f35ae0485da7fab581693b75009f979e.body`

## CSCO-2026-10-02

- pipeline status: **VERIFIED** (ALL_FIELDS_EVIDENCED)
- claim source: https://stockanalysis.com/stocks/csco/dividend/
- label source: machine_attestation

- `distribution_amount`: claim 0.420 -> **SUPPORTED** value 0.42
  - quote: "Years Ended Per Share Amount Shares Weighted-Average Price per Share Amount Amount July 25, 2026 $ 1.66 $ 6,553 76 $ 80.26 $ 6,106 $ 12,659 July 26, 2025 $ 1.62 $ 6,437 105 $ 56.53 $ 5,995 $ 12,432 July 27, 2024 $ 1.58 $ 6,384 117 $ 49.45 $ 5,764 $ 12,148 On August 12, 2026, our Board of Directors declared a quarterly dividend of $0.42 per common share to be paid on October 21, 2026, to all stockh"
  - span [252447, 252481] in https://www.sec.gov/Archives/edgar/data/858877/000085887726000132/csco-20260725.htm
  - snapshot `/Users/slxx256/Desktop/QIS/data/snapshots/a0/a0def52d8fe8c152cbefdf35c19183942cd0e3677bf9cb8822fd96d4b77c514a.body`
- `distribution_amount`: claim 0.420 -> **SUPPORTED** value 0.42
  - quote: "CommonStockDividendsPerShareDeclared = 0.42 USD/shares for the period 2026-07-26 to 2026-10-24, reported on form 10-Q filed 2026-11-17 (accession 0000858877-26-000185)"
  - span [0, 167] in https://data.sec.gov/api/xbrl/companyconcept/CIK0000858877/us-gaap/CommonStockDividendsPerShareDeclared.json
  - snapshot `/Users/slxx256/Desktop/QIS/data/snapshots/e4/e46b6a26dcb1ec277654c6f4681c639f2166bcebdb724fbdc248e8885a101e64.body`
- `currency`: claim USD -> **SUPPORTED** value USD
  - quote: "Years Ended Per Share Amount Shares Weighted-Average Price per Share Amount Amount July 25, 2026 $ 1.66 $ 6,553 76 $ 80.26 $ 6,106 $ 12,659 July 26, 2025 $ 1.62 $ 6,437 105 $ 56.53 $ 5,995 $ 12,432 July 27, 2024 $ 1.58 $ 6,384 117 $ 49.45 $ 5,764 $ 12,148 On August 12, 2026, our Board of Directors declared a quarterly dividend of $0.42 per common share to be paid on October 21, 2026, to all stockh"
  - span [252447, 252481] in https://www.sec.gov/Archives/edgar/data/858877/000085887726000132/csco-20260725.htm
  - snapshot `/Users/slxx256/Desktop/QIS/data/snapshots/a0/a0def52d8fe8c152cbefdf35c19183942cd0e3677bf9cb8822fd96d4b77c514a.body`
- `currency`: claim USD -> **SUPPORTED** value USD
  - quote: "CommonStockDividendsPerShareDeclared = 0.42 USD/shares for the period 2026-07-26 to 2026-10-24, reported on form 10-Q filed 2026-11-17 (accession 0000858877-26-000185)"
  - span [0, 167] in https://data.sec.gov/api/xbrl/companyconcept/CIK0000858877/us-gaap/CommonStockDividendsPerShareDeclared.json
  - snapshot `/Users/slxx256/Desktop/QIS/data/snapshots/e4/e46b6a26dcb1ec277654c6f4681c639f2166bcebdb724fbdc248e8885a101e64.body`
- `ex_date`: claim 2026-10-02 -> **DERIVED** value 2026-10-02
  - quote: "t Amount July 25, 2026 $ 1.66 $ 6,553 76 $ 80.26 $ 6,106 $ 12,659 July 26, 2025 $ 1.62 $ 6,437 105 $ 56.53 $ 5,995 $ 12,432 July 27, 2024 $ 1.58 $ 6,384 117 $ 49.45 $ 5,764 $ 12,148 On August 12, 2026, our Board of Directors declared a quarterly dividend of $0.42 per common share to be paid on October 21, 2026, to all stockholders of record as of the close of business on October 2, 2026"
  - span [252521, 252590] in https://www.sec.gov/Archives/edgar/data/858877/000085887726000132/csco-20260725.htm
  - snapshot `/Users/slxx256/Desktop/QIS/data/snapshots/a0/a0def52d8fe8c152cbefdf35c19183942cd0e3677bf9cb8822fd96d4b77c514a.body`
- `record_date`: claim 2026-10-02 -> **SUPPORTED** value 2026-10-02
  - quote: "t Amount July 25, 2026 $ 1.66 $ 6,553 76 $ 80.26 $ 6,106 $ 12,659 July 26, 2025 $ 1.62 $ 6,437 105 $ 56.53 $ 5,995 $ 12,432 July 27, 2024 $ 1.58 $ 6,384 117 $ 49.45 $ 5,764 $ 12,148 On August 12, 2026, our Board of Directors declared a quarterly dividend of $0.42 per common share to be paid on October 21, 2026, to all stockholders of record as of the close of business on October 2, 2026"
  - span [252521, 252590] in https://www.sec.gov/Archives/edgar/data/858877/000085887726000132/csco-20260725.htm
  - snapshot `/Users/slxx256/Desktop/QIS/data/snapshots/a0/a0def52d8fe8c152cbefdf35c19183942cd0e3677bf9cb8822fd96d4b77c514a.body`
- `pay_date`: claim 2026-10-21 -> **SUPPORTED** value 2026-10-21
  - quote: "ted-Average Price per Share Amount Amount July 25, 2026 $ 1.66 $ 6,553 76 $ 80.26 $ 6,106 $ 12,659 July 26, 2025 $ 1.62 $ 6,437 105 $ 56.53 $ 5,995 $ 12,432 July 27, 2024 $ 1.58 $ 6,384 117 $ 49.45 $ 5,764 $ 12,148 On August 12, 2026, our Board of Directors declared a quarterly dividend of $0.42 per common share to be paid on October 21, 2026, to all stockholders of record as of the close of busin"
  - span [252488, 252512] in https://www.sec.gov/Archives/edgar/data/858877/000085887726000132/csco-20260725.htm
  - snapshot `/Users/slxx256/Desktop/QIS/data/snapshots/a0/a0def52d8fe8c152cbefdf35c19183942cd0e3677bf9cb8822fd96d4b77c514a.body`

## ADP-2026-09-11

- pipeline status: **BLOCKED** (EVENT_IDENTITY_UNMATCHED, FIELD_MISSING, NON_CRITICAL_MISSING)
- claim source: https://stockanalysis.com/stocks/adp/dividend/
- label source: pending_review

- `distribution_amount`: claim 1.700 -> **SUPPORTED** value 1.7
  - quote: "CommonStockDividendsPerShareDeclared = 1.7 USD/shares for the period 2026-07-01 to 2026-09-30, reported on form 10-Q filed 2026-10-30 (accession 0000008670-26-000044)"
  - span [0, 166] in https://data.sec.gov/api/xbrl/companyconcept/CIK0000008670/us-gaap/CommonStockDividendsPerShareDeclared.json
  - snapshot `/Users/slxx256/Desktop/QIS/data/snapshots/2c/2c502f5254ad7913d0c805f4e95b8038e95916a189c799c069fc4709e8f8eb23.body`
- `currency`: claim USD -> **SUPPORTED** value USD
  - quote: "CommonStockDividendsPerShareDeclared = 1.7 USD/shares for the period 2026-07-01 to 2026-09-30, reported on form 10-Q filed 2026-10-30 (accession 0000008670-26-000044)"
  - span [0, 166] in https://data.sec.gov/api/xbrl/companyconcept/CIK0000008670/us-gaap/CommonStockDividendsPerShareDeclared.json
  - snapshot `/Users/slxx256/Desktop/QIS/data/snapshots/2c/2c502f5254ad7913d0c805f4e95b8038e95916a189c799c069fc4709e8f8eb23.body`
- `ex_date`: claim 2026-09-11 -> **MISSING**, no evidence located
- `record_date`: claim 2026-09-11 -> **MISSING**, no evidence located
- `pay_date`: claim 2026-10-01 -> **MISSING**, no evidence located

## AFL-2026-11-18

- pipeline status: **VERIFIED** (ALL_FIELDS_EVIDENCED)
- claim source: https://stockanalysis.com/stocks/afl/dividend/
- label source: pending_review

- `distribution_amount`: claim 0.610 -> **SUPPORTED** value 0.61
  - quote: "(In millions) 2026 2025 Dividends paid in cash $ 898 $ 906 Dividends through issuance of treasury shares 31 33 Total dividends to shareholders $ 929 $ 939 In November 2026, the board of directors declared the fourth quarter cash dividend of $.61 per share, an increase of 5.2% compared with the same period in 2025"
  - span [457120, 457146] in https://www.sec.gov/Archives/edgar/data/4977/000162828026070776/afl-20260930.htm
  - snapshot `/Users/slxx256/Desktop/QIS/data/snapshots/8d/8dcc59d39becbd1f82a2af8b7436516709be443a7152ec7cfff9fa5067fe59e8.body`
- `currency`: claim USD -> **DERIVED** value USD
  - quote: "(In millions) 2026 2025 Dividends paid in cash $ 898 $ 906 Dividends through issuance of treasury shares 31 33 Total dividends to shareholders $ 929 $ 939 In November 2026, the board of directors declared the fourth quarter cash dividend of $.61 per share, an increase of 5.2% compared with the same period in 2025"
  - span [457120, 457146] in https://www.sec.gov/Archives/edgar/data/4977/000162828026070776/afl-20260930.htm
  - snapshot `/Users/slxx256/Desktop/QIS/data/snapshots/8d/8dcc59d39becbd1f82a2af8b7436516709be443a7152ec7cfff9fa5067fe59e8.body`
- `ex_date`: claim 2026-11-18 -> **DERIVED** value 2026-11-18
  - quote: "The dividend is payable on December 1, 2026 to shareholders of record at the close of business on November 18, 2026"
  - span [457254, 457322] in https://www.sec.gov/Archives/edgar/data/4977/000162828026070776/afl-20260930.htm
  - snapshot `/Users/slxx256/Desktop/QIS/data/snapshots/8d/8dcc59d39becbd1f82a2af8b7436516709be443a7152ec7cfff9fa5067fe59e8.body`
- `record_date`: claim 2026-11-18 -> **SUPPORTED** value 2026-11-18
  - quote: "The dividend is payable on December 1, 2026 to shareholders of record at the close of business on November 18, 2026"
  - span [457254, 457322] in https://www.sec.gov/Archives/edgar/data/4977/000162828026070776/afl-20260930.htm
  - snapshot `/Users/slxx256/Desktop/QIS/data/snapshots/8d/8dcc59d39becbd1f82a2af8b7436516709be443a7152ec7cfff9fa5067fe59e8.body`
- `pay_date`: claim 2026-12-01 -> **SUPPORTED** value 2026-12-01
  - quote: "The dividend is payable on December 1, 2026 to shareholders of record at the close of business on November 18, 2026"
  - span [457223, 457250] in https://www.sec.gov/Archives/edgar/data/4977/000162828026070776/afl-20260930.htm
  - snapshot `/Users/slxx256/Desktop/QIS/data/snapshots/8d/8dcc59d39becbd1f82a2af8b7436516709be443a7152ec7cfff9fa5067fe59e8.body`

## DUK-2026-11-13

- pipeline status: **BLOCKED** (EVENT_TYPE_CONFLICT)
- claim source: https://stockanalysis.com/stocks/duk/dividend/
- label source: pending_review

- `distribution_amount`: claim 1.085 -> **SUPPORTED** value 1.085
  - quote: "11/13/2026 11/13/2026 12/16/2026 $1.085"
  - span [1631, 1670] in https://investors.duke-energy.com/stock-info/dividend-history/default.aspx
  - snapshot `/Users/slxx256/Desktop/QIS/data/snapshots/3f/3f57ef4ef6c765755d3980258faae4534cb4cbe3196bcf362290a8bb2b85814f.body`
- `currency`: claim USD -> **DERIVED** value USD
  - quote: "11/13/2026 11/13/2026 12/16/2026 $1.085"
  - span [1631, 1670] in https://investors.duke-energy.com/stock-info/dividend-history/default.aspx
  - snapshot `/Users/slxx256/Desktop/QIS/data/snapshots/3f/3f57ef4ef6c765755d3980258faae4534cb4cbe3196bcf362290a8bb2b85814f.body`
- `ex_date`: claim 2026-11-13 -> **SUPPORTED** value 2026-11-13
  - quote: "11/13/2026 11/13/2026 12/16/2026 $1.085"
  - span [1631, 1670] in https://investors.duke-energy.com/stock-info/dividend-history/default.aspx
  - snapshot `/Users/slxx256/Desktop/QIS/data/snapshots/3f/3f57ef4ef6c765755d3980258faae4534cb4cbe3196bcf362290a8bb2b85814f.body`
- `record_date`: claim 2026-11-13 -> **SUPPORTED** value 2026-11-13
  - quote: "11/13/2026 11/13/2026 12/16/2026 $1.085"
  - span [1631, 1670] in https://investors.duke-energy.com/stock-info/dividend-history/default.aspx
  - snapshot `/Users/slxx256/Desktop/QIS/data/snapshots/3f/3f57ef4ef6c765755d3980258faae4534cb4cbe3196bcf362290a8bb2b85814f.body`
- `pay_date`: claim 2026-12-16 -> **SUPPORTED** value 2026-12-16
  - quote: "11/13/2026 11/13/2026 12/16/2026 $1.085"
  - span [1631, 1670] in https://investors.duke-energy.com/stock-info/dividend-history/default.aspx
  - snapshot `/Users/slxx256/Desktop/QIS/data/snapshots/3f/3f57ef4ef6c765755d3980258faae4534cb4cbe3196bcf362290a8bb2b85814f.body`

## EMR-2026-11-13

- pipeline status: **VERIFIED** (ALL_FIELDS_EVIDENCED)
- claim source: https://stockanalysis.com/stocks/emr/dividend/
- label source: pending_review

- `distribution_amount`: claim 0.595 -> **SUPPORTED** value 0.595
  - quote: "Emerson also declared a 7% quarterly cash dividend increase to $0.595 per share of common stock payable December 10, 2026 to stockholders of record November 13, 2026"
  - span [324, 361] in https://www.sec.gov/Archives/edgar/data/32604/000003260426000049/a2026q4release_ex991.htm
  - snapshot `/Users/slxx256/Desktop/QIS/data/snapshots/b4/b42769686473042b3bb339e764f97a774bfc7466e2e6871fa63a7953b553850e.body`
- `currency`: claim USD -> **DERIVED** value USD
  - quote: "Emerson also declared a 7% quarterly cash dividend increase to $0.595 per share of common stock payable December 10, 2026 to stockholders of record November 13, 2026"
  - span [324, 361] in https://www.sec.gov/Archives/edgar/data/32604/000003260426000049/a2026q4release_ex991.htm
  - snapshot `/Users/slxx256/Desktop/QIS/data/snapshots/b4/b42769686473042b3bb339e764f97a774bfc7466e2e6871fa63a7953b553850e.body`
- `ex_date`: claim 2026-11-13 -> **DERIVED** value 2026-11-13
  - quote: "Emerson also declared a 7% quarterly cash dividend increase to $0.595 per share of common stock payable December 10, 2026 to stockholders of record November 13, 2026"
  - span [407, 447] in https://www.sec.gov/Archives/edgar/data/32604/000003260426000049/a2026q4release_ex991.htm
  - snapshot `/Users/slxx256/Desktop/QIS/data/snapshots/b4/b42769686473042b3bb339e764f97a774bfc7466e2e6871fa63a7953b553850e.body`
- `record_date`: claim 2026-11-13 -> **SUPPORTED** value 2026-11-13
  - quote: "Emerson also declared a 7% quarterly cash dividend increase to $0.595 per share of common stock payable December 10, 2026 to stockholders of record November 13, 2026"
  - span [407, 447] in https://www.sec.gov/Archives/edgar/data/32604/000003260426000049/a2026q4release_ex991.htm
  - snapshot `/Users/slxx256/Desktop/QIS/data/snapshots/b4/b42769686473042b3bb339e764f97a774bfc7466e2e6871fa63a7953b553850e.body`
- `pay_date`: claim 2026-12-10 -> **SUPPORTED** value 2026-12-10
  - quote: "Emerson also declared a 7% quarterly cash dividend increase to $0.595 per share of common stock payable December 10, 2026 to stockholders of record November 13, 2026"
  - span [378, 403] in https://www.sec.gov/Archives/edgar/data/32604/000003260426000049/a2026q4release_ex991.htm
  - snapshot `/Users/slxx256/Desktop/QIS/data/snapshots/b4/b42769686473042b3bb339e764f97a774bfc7466e2e6871fa63a7953b553850e.body`

## HSY-2026-11-16

- pipeline status: **BLOCKED** (EVENT_IDENTITY_UNMATCHED, FIELD_MISSING, NON_CRITICAL_MISSING)
- claim source: https://stockanalysis.com/stocks/hsy/dividend/
- label source: pending_review

- `distribution_amount`: claim 1.452 -> **MISSING**, no evidence located
- `currency`: claim USD -> **MISSING**, no evidence located
- `ex_date`: claim 2026-11-16 -> **MISSING**, no evidence located
- `record_date`: claim 2026-11-16 -> **MISSING**, no evidence located
- `pay_date`: claim 2026-12-15 -> **MISSING**, no evidence located

## ITW-2026-09-30

- pipeline status: **BLOCKED** (EVENT_IDENTITY_UNMATCHED, FIELD_MISSING, NON_CRITICAL_MISSING)
- claim source: https://stockanalysis.com/stocks/itw/dividend/
- label source: pending_review

- `distribution_amount`: claim 1.720 -> **SUPPORTED** value 1.72
  - quote: "CommonStockDividendsPerShareDeclared = 1.72 USD/shares for the period 2026-07-01 to 2026-09-30, reported on form 10-Q filed 2026-10-28 (accession 0000049826-26-000060)"
  - span [0, 167] in https://data.sec.gov/api/xbrl/companyconcept/CIK0000049826/us-gaap/CommonStockDividendsPerShareDeclared.json
  - snapshot `/Users/slxx256/Desktop/QIS/data/snapshots/d3/d3f5445da9089e8328e227353f727c417dbacfc5e741f50897698cbb73b6bead.body`
- `currency`: claim USD -> **SUPPORTED** value USD
  - quote: "CommonStockDividendsPerShareDeclared = 1.72 USD/shares for the period 2026-07-01 to 2026-09-30, reported on form 10-Q filed 2026-10-28 (accession 0000049826-26-000060)"
  - span [0, 167] in https://data.sec.gov/api/xbrl/companyconcept/CIK0000049826/us-gaap/CommonStockDividendsPerShareDeclared.json
  - snapshot `/Users/slxx256/Desktop/QIS/data/snapshots/d3/d3f5445da9089e8328e227353f727c417dbacfc5e741f50897698cbb73b6bead.body`
- `ex_date`: claim 2026-09-30 -> **MISSING**, no evidence located
- `record_date`: claim 2026-09-30 -> **MISSING**, no evidence located
- `pay_date`: claim 2026-10-09 -> **MISSING**, no evidence located

## NUE-2026-09-30

- pipeline status: **VERIFIED** (ALL_FIELDS_EVIDENCED)
- claim source: https://stockanalysis.com/stocks/nue/dividend/
- label source: pending_review

- `distribution_amount`: claim 0.560 -> **SUPPORTED** value 0.56
  - quote: "On September 18, 2026, Nucor’s Board of Directors declared a cash dividend of $0.56 per share"
  - span [4607, 4634] in https://www.sec.gov/Archives/edgar/data/73309/000119312526432117/d129328dex991.htm
  - snapshot `/Users/slxx256/Desktop/QIS/data/snapshots/49/49ebabf8c1c98716a5c85422a034b02fb37c97a1f9ccb3e3d27c632bd3eacfb5.body`
- `distribution_amount`: claim 0.560 -> **SUPPORTED** value 0.56
  - quote: "CommonStockDividendsPerShareDeclared = 0.56 USD/shares for the period 2026-07-05 to 2026-10-03, reported on form 10-Q filed 2026-11-10 (accession 0001193125-26-454565)"
  - span [0, 167] in https://data.sec.gov/api/xbrl/companyconcept/CIK0000073309/us-gaap/CommonStockDividendsPerShareDeclared.json
  - snapshot `/Users/slxx256/Desktop/QIS/data/snapshots/72/724b7573bf3541091cd3002820cb6e49b31c9f6c0b49c74c310352dc8adfea1e.body`
- `currency`: claim USD -> **SUPPORTED** value USD
  - quote: "On September 18, 2026, Nucor’s Board of Directors declared a cash dividend of $0.56 per share"
  - span [4607, 4634] in https://www.sec.gov/Archives/edgar/data/73309/000119312526432117/d129328dex991.htm
  - snapshot `/Users/slxx256/Desktop/QIS/data/snapshots/49/49ebabf8c1c98716a5c85422a034b02fb37c97a1f9ccb3e3d27c632bd3eacfb5.body`
- `currency`: claim USD -> **SUPPORTED** value USD
  - quote: "CommonStockDividendsPerShareDeclared = 0.56 USD/shares for the period 2026-07-05 to 2026-10-03, reported on form 10-Q filed 2026-11-10 (accession 0001193125-26-454565)"
  - span [0, 167] in https://data.sec.gov/api/xbrl/companyconcept/CIK0000073309/us-gaap/CommonStockDividendsPerShareDeclared.json
  - snapshot `/Users/slxx256/Desktop/QIS/data/snapshots/72/724b7573bf3541091cd3002820cb6e49b31c9f6c0b49c74c310352dc8adfea1e.body`
- `ex_date`: claim 2026-09-30 -> **DERIVED** value 2026-09-30
  - quote: "This cash dividend is payable on November 10, 2026, to stockholders of record as of September 30, 2026 and is Nucor’s 214 th consecutive quarterly cash dividend"
  - span [4691, 4738] in https://www.sec.gov/Archives/edgar/data/73309/000119312526432117/d129328dex991.htm
  - snapshot `/Users/slxx256/Desktop/QIS/data/snapshots/49/49ebabf8c1c98716a5c85422a034b02fb37c97a1f9ccb3e3d27c632bd3eacfb5.body`
- `record_date`: claim 2026-09-30 -> **SUPPORTED** value 2026-09-30
  - quote: "This cash dividend is payable on November 10, 2026, to stockholders of record as of September 30, 2026 and is Nucor’s 214 th consecutive quarterly cash dividend"
  - span [4691, 4738] in https://www.sec.gov/Archives/edgar/data/73309/000119312526432117/d129328dex991.htm
  - snapshot `/Users/slxx256/Desktop/QIS/data/snapshots/49/49ebabf8c1c98716a5c85422a034b02fb37c97a1f9ccb3e3d27c632bd3eacfb5.body`
- `pay_date`: claim 2026-11-10 -> **SUPPORTED** value 2026-11-10
  - quote: "This cash dividend is payable on November 10, 2026, to stockholders of record as of September 30, 2026 and is Nucor’s 214 th consecutive quarterly cash dividend"
  - span [4658, 4686] in https://www.sec.gov/Archives/edgar/data/73309/000119312526432117/d129328dex991.htm
  - snapshot `/Users/slxx256/Desktop/QIS/data/snapshots/49/49ebabf8c1c98716a5c85422a034b02fb37c97a1f9ccb3e3d27c632bd3eacfb5.body`

## PAYX-2026-10-26

- pipeline status: **VERIFIED** (ALL_FIELDS_EVIDENCED)
- claim source: https://stockanalysis.com/stocks/payx/dividend/
- label source: pending_review

- `distribution_amount`: claim 1.190 -> **SUPPORTED** value 1.19
  - quote: "(Nasdaq: PAYX) declared a regular quarterly cash dividend on Paychex common stock of $1.19 per share, payable on November 25, 2026, to shareholders of record as of October 26, 2026"
  - span [1020, 1071] in https://investor.paychex.com/news-events/press-releases/detail/855/paychex-declares-quarterly-dividend
  - snapshot `/Users/slxx256/Desktop/QIS/data/snapshots/6a/6a034ccdf43960d4b96eb5722e5715526d2cfc9698d959e3d2777b309e106e97.body`
- `currency`: claim USD -> **DERIVED** value USD
  - quote: "(Nasdaq: PAYX) declared a regular quarterly cash dividend on Paychex common stock of $1.19 per share, payable on November 25, 2026, to shareholders of record as of October 26, 2026"
  - span [1020, 1071] in https://investor.paychex.com/news-events/press-releases/detail/855/paychex-declares-quarterly-dividend
  - snapshot `/Users/slxx256/Desktop/QIS/data/snapshots/6a/6a034ccdf43960d4b96eb5722e5715526d2cfc9698d959e3d2777b309e106e97.body`
- `ex_date`: claim 2026-10-26 -> **DERIVED** value 2026-10-26
  - quote: "(Nasdaq: PAYX) declared a regular quarterly cash dividend on Paychex common stock of $1.19 per share, payable on November 25, 2026, to shareholders of record as of October 26, 2026"
  - span [1106, 1151] in https://investor.paychex.com/news-events/press-releases/detail/855/paychex-declares-quarterly-dividend
  - snapshot `/Users/slxx256/Desktop/QIS/data/snapshots/6a/6a034ccdf43960d4b96eb5722e5715526d2cfc9698d959e3d2777b309e106e97.body`
- `record_date`: claim 2026-10-26 -> **SUPPORTED** value 2026-10-26
  - quote: "(Nasdaq: PAYX) declared a regular quarterly cash dividend on Paychex common stock of $1.19 per share, payable on November 25, 2026, to shareholders of record as of October 26, 2026"
  - span [1106, 1151] in https://investor.paychex.com/news-events/press-releases/detail/855/paychex-declares-quarterly-dividend
  - snapshot `/Users/slxx256/Desktop/QIS/data/snapshots/6a/6a034ccdf43960d4b96eb5722e5715526d2cfc9698d959e3d2777b309e106e97.body`
- `pay_date`: claim 2026-11-25 -> **SUPPORTED** value 2026-11-25
  - quote: "(Nasdaq: PAYX) declared a regular quarterly cash dividend on Paychex common stock of $1.19 per share, payable on November 25, 2026, to shareholders of record as of October 26, 2026"
  - span [1073, 1101] in https://investor.paychex.com/news-events/press-releases/detail/855/paychex-declares-quarterly-dividend
  - snapshot `/Users/slxx256/Desktop/QIS/data/snapshots/6a/6a034ccdf43960d4b96eb5722e5715526d2cfc9698d959e3d2777b309e106e97.body`

## SYY-2026-10-02

- pipeline status: **BLOCKED** (EVENT_TYPE_CONFLICT, CONFLICTING_EVIDENCE)
- claim source: https://stockanalysis.com/stocks/syy/dividend/
- label source: pending_review

- `distribution_amount`: claim 0.550 -> **SUPPORTED** value 0.5500
  - quote: "08/20/26 10/01/26 10/02/26 10/23/26 $0.5500 U.S. Currency"
  - span [2814, 2871] in https://investors.sysco.com/stock-information/dividend-history
  - snapshot `/Users/slxx256/Desktop/QIS/data/snapshots/ac/acf82de28c104ee3ddfbd0df48065e2f7cf86e95c3a9d0b5c735e3ed9ea4687f.body`
- `currency`: claim USD -> **DERIVED** value USD
  - quote: "08/20/26 10/01/26 10/02/26 10/23/26 $0.5500 U.S. Currency"
  - span [2814, 2871] in https://investors.sysco.com/stock-information/dividend-history
  - snapshot `/Users/slxx256/Desktop/QIS/data/snapshots/ac/acf82de28c104ee3ddfbd0df48065e2f7cf86e95c3a9d0b5c735e3ed9ea4687f.body`
- `ex_date`: claim 2026-10-02 -> **CONFLICT** value 2026-10-01
  - quote: "08/20/26 10/01/26 10/02/26 10/23/26 $0.5500 U.S. Currency"
  - span [2814, 2871] in https://investors.sysco.com/stock-information/dividend-history
  - snapshot `/Users/slxx256/Desktop/QIS/data/snapshots/ac/acf82de28c104ee3ddfbd0df48065e2f7cf86e95c3a9d0b5c735e3ed9ea4687f.body`
- `record_date`: claim 2026-10-02 -> **SUPPORTED** value 2026-10-02
  - quote: "08/20/26 10/01/26 10/02/26 10/23/26 $0.5500 U.S. Currency"
  - span [2814, 2871] in https://investors.sysco.com/stock-information/dividend-history
  - snapshot `/Users/slxx256/Desktop/QIS/data/snapshots/ac/acf82de28c104ee3ddfbd0df48065e2f7cf86e95c3a9d0b5c735e3ed9ea4687f.body`
- `pay_date`: claim 2026-10-23 -> **SUPPORTED** value 2026-10-23
  - quote: "08/20/26 10/01/26 10/02/26 10/23/26 $0.5500 U.S. Currency"
  - span [2814, 2871] in https://investors.sysco.com/stock-information/dividend-history
  - snapshot `/Users/slxx256/Desktop/QIS/data/snapshots/ac/acf82de28c104ee3ddfbd0df48065e2f7cf86e95c3a9d0b5c735e3ed9ea4687f.body`

