# Human sign-off dossier

Fill `human_verdict` (VERIFIED / INDICATIVE / BLOCKED) and `human_note`
in `review_queue.csv`, then run `python3 cli.py review --import runs/review_queue.csv`.
A verdict with an empty note is rejected: the note is the audit trail.

Priority 1 = system VERIFIED a real event (false-verification risk).
Priority 2 = real event not verified (over-abstention risk).
Priority 3/4 = constructed or scenario cases.
Constructed cases never appear in P1/P2: the import step refuses to
relabel them, so queueing them for sign-off would be a dead end.

## [P1] AAPL-2026-11-12

- system status: **VERIFIED**  reasons: ALL_FIELDS_EVIDENCED
- current label: machine_attestation
- claim: {'ex_date': '2026-11-12', 'distribution_amount': '0.270', 'currency': 'USD', 'record_date': '2026-11-12', 'pay_date': '2026-11-16'}

| field | claimed | found | status |
|---|---|---|---|
| distribution_amount | 0.270 | 0.27 | SUPPORTED |
| currency | USD | USD | DERIVED |
| ex_date | 2026-11-12 | 2026-11-12 | DERIVED |
| record_date | 2026-11-12 | 2026-11-12 | SUPPORTED |
| pay_date | 2026-11-16 | 2026-11-16 | SUPPORTED |

Evidence:
- **distribution_amount** = 0.27 (QUOTATION, REGULATOR)
  - published: 2026-11-02
  - url: https://www.sec.gov/Archives/edgar/data/320193/000032019326000024/a8-kex991q4202609262026.htm
  - quote: Thanks to our very high levels of customer satisfaction and loyalty, our installed base of active devices reached a new all-time high across all major product categories and geographic segments.” Apple’s board of directors has declared a cash dividend of $0.27 per share of the Company’s common stock
- **currency** = USD (DERIVATION, REGULATOR)
  - published: 2026-11-02
  - url: https://www.sec.gov/Archives/edgar/data/320193/000032019326000024/a8-kex991q4202609262026.htm
  - quote: Thanks to our very high levels of customer satisfaction and loyalty, our installed base of active devices reached a new all-time high across all major product categories and geographic segments.” Apple’s board of directors has declared a cash dividend of $0.27 per share of the Company’s common stock
- **pay_date** = 2026-11-16 (QUOTATION, REGULATOR)
  - published: 2026-11-02
  - url: https://www.sec.gov/Archives/edgar/data/320193/000032019326000024/a8-kex991q4202609262026.htm
  - quote: The dividend is payable on November 16, 2026, to shareholders of record as of the close of business on November 12, 2026
- **record_date** = 2026-11-12 (QUOTATION, REGULATOR)
  - published: 2026-11-02
  - url: https://www.sec.gov/Archives/edgar/data/320193/000032019326000024/a8-kex991q4202609262026.htm
  - quote: The dividend is payable on November 16, 2026, to shareholders of record as of the close of business on November 12, 2026
- **ex_date** = 2026-11-12 (DERIVATION, REGULATOR)
  - published: 2026-11-02
  - url: https://www.sec.gov/Archives/edgar/data/320193/000032019326000024/a8-kex991q4202609262026.htm
  - quote: The dividend is payable on November 16, 2026, to shareholders of record as of the close of business on November 12, 2026

## [P1] AFL-2026-11-18

- system status: **VERIFIED**  reasons: ALL_FIELDS_EVIDENCED
- current label: pending_review
- claim: {'ex_date': '2026-11-18', 'distribution_amount': '0.610', 'currency': 'USD', 'record_date': '2026-11-18', 'pay_date': '2026-12-01'}

| field | claimed | found | status |
|---|---|---|---|
| distribution_amount | 0.610 | 0.61 | SUPPORTED |
| currency | USD | USD | DERIVED |
| ex_date | 2026-11-18 | 2026-11-18 | DERIVED |
| record_date | 2026-11-18 | 2026-11-18 | SUPPORTED |
| pay_date | 2026-12-01 | 2026-12-01 | SUPPORTED |

Evidence:
- **distribution_amount** = 0.61 (QUOTATION, REGULATOR)
  - published: 2026-11-05
  - url: https://www.sec.gov/Archives/edgar/data/4977/000162828026070776/afl-20260930.htm
  - quote: (In millions) 2026 2025 Dividends paid in cash $ 898 $ 906 Dividends through issuance of treasury shares 31 33 Total dividends to shareholders $ 929 $ 939 In November 2026, the board of directors declared the fourth quarter cash dividend of $.61 per share, an increase of 5.2% compared with the same period in 2025
- **currency** = USD (DERIVATION, REGULATOR)
  - published: 2026-11-05
  - url: https://www.sec.gov/Archives/edgar/data/4977/000162828026070776/afl-20260930.htm
  - quote: (In millions) 2026 2025 Dividends paid in cash $ 898 $ 906 Dividends through issuance of treasury shares 31 33 Total dividends to shareholders $ 929 $ 939 In November 2026, the board of directors declared the fourth quarter cash dividend of $.61 per share, an increase of 5.2% compared with the same period in 2025
- **pay_date** = 2026-12-01 (QUOTATION, REGULATOR)
  - published: 2026-11-05
  - url: https://www.sec.gov/Archives/edgar/data/4977/000162828026070776/afl-20260930.htm
  - quote: The dividend is payable on December 1, 2026 to shareholders of record at the close of business on November 18, 2026
- **record_date** = 2026-11-18 (QUOTATION, REGULATOR)
  - published: 2026-11-05
  - url: https://www.sec.gov/Archives/edgar/data/4977/000162828026070776/afl-20260930.htm
  - quote: The dividend is payable on December 1, 2026 to shareholders of record at the close of business on November 18, 2026
- **ex_date** = 2026-11-18 (DERIVATION, REGULATOR)
  - published: 2026-11-05
  - url: https://www.sec.gov/Archives/edgar/data/4977/000162828026070776/afl-20260930.htm
  - quote: The dividend is payable on December 1, 2026 to shareholders of record at the close of business on November 18, 2026

## [P1] AVGO-2026-09-21

- system status: **VERIFIED**  reasons: ALL_FIELDS_EVIDENCED
- current label: machine_attestation
- claim: {'ex_date': '2026-09-21', 'distribution_amount': '0.650', 'currency': 'USD', 'record_date': '2026-09-21', 'pay_date': '2026-09-30'}

| field | claimed | found | status |
|---|---|---|---|
| distribution_amount | 0.650 | 0.65 | SUPPORTED |
| currency | USD | USD | DERIVED |
| ex_date | 2026-09-21 | 2026-09-21 | DERIVED |
| record_date | 2026-09-21 | 2026-09-21 | SUPPORTED |
| pay_date | 2026-09-30 | 2026-09-30 | SUPPORTED |

Evidence:
- **distribution_amount** = 0.65 (QUOTATION, REGULATOR)
  - published: 2026-09-10
  - url: https://www.sec.gov/Archives/edgar/data/1730168/000173016826000080/avgo-20260802.htm
  - quote: Subsequent Events Cash Dividends Declared On September 1, 2026 , our Board of Directors declared a quarterly cash dividend of $ 0.65 per share on our common stock, payable on September 30, 2026 to stockholders of record on September 21, 2026
- **currency** = USD (DERIVATION, REGULATOR)
  - published: 2026-09-10
  - url: https://www.sec.gov/Archives/edgar/data/1730168/000173016826000080/avgo-20260802.htm
  - quote: Subsequent Events Cash Dividends Declared On September 1, 2026 , our Board of Directors declared a quarterly cash dividend of $ 0.65 per share on our common stock, payable on September 30, 2026 to stockholders of record on September 21, 2026
- **pay_date** = 2026-09-30 (QUOTATION, REGULATOR)
  - published: 2026-09-10
  - url: https://www.sec.gov/Archives/edgar/data/1730168/000173016826000080/avgo-20260802.htm
  - quote: Subsequent Events Cash Dividends Declared On September 1, 2026 , our Board of Directors declared a quarterly cash dividend of $ 0.65 per share on our common stock, payable on September 30, 2026 to stockholders of record on September 21, 2026
- **record_date** = 2026-09-21 (QUOTATION, REGULATOR)
  - published: 2026-09-10
  - url: https://www.sec.gov/Archives/edgar/data/1730168/000173016826000080/avgo-20260802.htm
  - quote: Subsequent Events Cash Dividends Declared On September 1, 2026 , our Board of Directors declared a quarterly cash dividend of $ 0.65 per share on our common stock, payable on September 30, 2026 to stockholders of record on September 21, 2026
- **ex_date** = 2026-09-21 (DERIVATION, REGULATOR)
  - published: 2026-09-10
  - url: https://www.sec.gov/Archives/edgar/data/1730168/000173016826000080/avgo-20260802.htm
  - quote: Subsequent Events Cash Dividends Declared On September 1, 2026 , our Board of Directors declared a quarterly cash dividend of $ 0.65 per share on our common stock, payable on September 30, 2026 to stockholders of record on September 21, 2026

## [P1] CSCO-2026-10-02

- system status: **VERIFIED**  reasons: ALL_FIELDS_EVIDENCED
- current label: machine_attestation
- claim: {'ex_date': '2026-10-02', 'distribution_amount': '0.420', 'currency': 'USD', 'record_date': '2026-10-02', 'pay_date': '2026-10-21'}

| field | claimed | found | status |
|---|---|---|---|
| distribution_amount | 0.420 | 0.42 | SUPPORTED |
| currency | USD | USD | SUPPORTED |
| ex_date | 2026-10-02 | 2026-10-02 | DERIVED |
| record_date | 2026-10-02 | 2026-10-02 | SUPPORTED |
| pay_date | 2026-10-21 | 2026-10-21 | SUPPORTED |

Evidence:
- **distribution_amount** = 0.42 (QUOTATION, REGULATOR)
  - published: 2026-09-02
  - url: https://www.sec.gov/Archives/edgar/data/858877/000085887726000132/csco-20260725.htm
  - quote: Years Ended Per Share Amount Shares Weighted-Average Price per Share Amount Amount July 25, 2026 $ 1.66 $ 6,553 76 $ 80.26 $ 6,106 $ 12,659 July 26, 2025 $ 1.62 $ 6,437 105 $ 56.53 $ 5,995 $ 12,432 July 27, 2024 $ 1.58 $ 6,384 117 $ 49.45 $ 5,764 $ 12,148 On August 12, 2026, our Board of Directors declared a quarterly dividend of $0.42 per common share to be paid on October 21, 2026, to all stockh
- **currency** = USD (DERIVATION, REGULATOR)
  - published: 2026-09-02
  - url: https://www.sec.gov/Archives/edgar/data/858877/000085887726000132/csco-20260725.htm
  - quote: Years Ended Per Share Amount Shares Weighted-Average Price per Share Amount Amount July 25, 2026 $ 1.66 $ 6,553 76 $ 80.26 $ 6,106 $ 12,659 July 26, 2025 $ 1.62 $ 6,437 105 $ 56.53 $ 5,995 $ 12,432 July 27, 2024 $ 1.58 $ 6,384 117 $ 49.45 $ 5,764 $ 12,148 On August 12, 2026, our Board of Directors declared a quarterly dividend of $0.42 per common share to be paid on October 21, 2026, to all stockh
- **pay_date** = 2026-10-21 (QUOTATION, REGULATOR)
  - published: 2026-09-02
  - url: https://www.sec.gov/Archives/edgar/data/858877/000085887726000132/csco-20260725.htm
  - quote: ted-Average Price per Share Amount Amount July 25, 2026 $ 1.66 $ 6,553 76 $ 80.26 $ 6,106 $ 12,659 July 26, 2025 $ 1.62 $ 6,437 105 $ 56.53 $ 5,995 $ 12,432 July 27, 2024 $ 1.58 $ 6,384 117 $ 49.45 $ 5,764 $ 12,148 On August 12, 2026, our Board of Directors declared a quarterly dividend of $0.42 per common share to be paid on October 21, 2026, to all stockholders of record as of the close of busin
- **record_date** = 2026-10-02 (QUOTATION, REGULATOR)
  - published: 2026-09-02
  - url: https://www.sec.gov/Archives/edgar/data/858877/000085887726000132/csco-20260725.htm
  - quote: t Amount July 25, 2026 $ 1.66 $ 6,553 76 $ 80.26 $ 6,106 $ 12,659 July 26, 2025 $ 1.62 $ 6,437 105 $ 56.53 $ 5,995 $ 12,432 July 27, 2024 $ 1.58 $ 6,384 117 $ 49.45 $ 5,764 $ 12,148 On August 12, 2026, our Board of Directors declared a quarterly dividend of $0.42 per common share to be paid on October 21, 2026, to all stockholders of record as of the close of business on October 2, 2026
- **distribution_amount** = 0.42 (QUOTATION, REGULATOR)
  - published: 2026-11-17
  - url: https://data.sec.gov/api/xbrl/companyconcept/CIK0000858877/us-gaap/CommonStockDividendsPerShareDeclared.json
  - quote: CommonStockDividendsPerShareDeclared = 0.42 USD/shares for the period 2026-07-26 to 2026-10-24, reported on form 10-Q filed 2026-11-17 (accession 0000858877-26-000185)
- **currency** = USD (QUOTATION, REGULATOR)
  - published: 2026-11-17
  - url: https://data.sec.gov/api/xbrl/companyconcept/CIK0000858877/us-gaap/CommonStockDividendsPerShareDeclared.json
  - quote: CommonStockDividendsPerShareDeclared = 0.42 USD/shares for the period 2026-07-26 to 2026-10-24, reported on form 10-Q filed 2026-11-17 (accession 0000858877-26-000185)
- **ex_date** = 2026-10-02 (DERIVATION, REGULATOR)
  - published: 2026-09-02
  - url: https://www.sec.gov/Archives/edgar/data/858877/000085887726000132/csco-20260725.htm
  - quote: t Amount July 25, 2026 $ 1.66 $ 6,553 76 $ 80.26 $ 6,106 $ 12,659 July 26, 2025 $ 1.62 $ 6,437 105 $ 56.53 $ 5,995 $ 12,432 July 27, 2024 $ 1.58 $ 6,384 117 $ 49.45 $ 5,764 $ 12,148 On August 12, 2026, our Board of Directors declared a quarterly dividend of $0.42 per common share to be paid on October 21, 2026, to all stockholders of record as of the close of business on October 2, 2026

## [P1] EMR-2026-11-13

- system status: **VERIFIED**  reasons: ALL_FIELDS_EVIDENCED
- current label: pending_review
- claim: {'ex_date': '2026-11-13', 'distribution_amount': '0.595', 'currency': 'USD', 'record_date': '2026-11-13', 'pay_date': '2026-12-10'}

| field | claimed | found | status |
|---|---|---|---|
| distribution_amount | 0.595 | 0.595 | SUPPORTED |
| currency | USD | USD | DERIVED |
| ex_date | 2026-11-13 | 2026-11-13 | DERIVED |
| record_date | 2026-11-13 | 2026-11-13 | SUPPORTED |
| pay_date | 2026-12-10 | 2026-12-10 | SUPPORTED |

Evidence:
- **distribution_amount** = 0.595 (QUOTATION, REGULATOR)
  - published: 2026-11-04
  - url: https://www.sec.gov/Archives/edgar/data/32604/000003260426000049/a2026q4release_ex991.htm
  - quote: Emerson also declared a 7% quarterly cash dividend increase to $0.595 per share of common stock payable December 10, 2026 to stockholders of record November 13, 2026
- **currency** = USD (DERIVATION, REGULATOR)
  - published: 2026-11-04
  - url: https://www.sec.gov/Archives/edgar/data/32604/000003260426000049/a2026q4release_ex991.htm
  - quote: Emerson also declared a 7% quarterly cash dividend increase to $0.595 per share of common stock payable December 10, 2026 to stockholders of record November 13, 2026
- **pay_date** = 2026-12-10 (QUOTATION, REGULATOR)
  - published: 2026-11-04
  - url: https://www.sec.gov/Archives/edgar/data/32604/000003260426000049/a2026q4release_ex991.htm
  - quote: Emerson also declared a 7% quarterly cash dividend increase to $0.595 per share of common stock payable December 10, 2026 to stockholders of record November 13, 2026
- **record_date** = 2026-11-13 (QUOTATION, REGULATOR)
  - published: 2026-11-04
  - url: https://www.sec.gov/Archives/edgar/data/32604/000003260426000049/a2026q4release_ex991.htm
  - quote: Emerson also declared a 7% quarterly cash dividend increase to $0.595 per share of common stock payable December 10, 2026 to stockholders of record November 13, 2026
- **ex_date** = 2026-11-13 (DERIVATION, REGULATOR)
  - published: 2026-11-04
  - url: https://www.sec.gov/Archives/edgar/data/32604/000003260426000049/a2026q4release_ex991.htm
  - quote: Emerson also declared a 7% quarterly cash dividend increase to $0.595 per share of common stock payable December 10, 2026 to stockholders of record November 13, 2026

## [P1] HD-2026-09-03

- system status: **VERIFIED**  reasons: ALL_FIELDS_EVIDENCED
- current label: pending_review
- claim: {'ex_date': '2026-09-03', 'distribution_amount': '2.330', 'currency': 'USD', 'record_date': '2026-09-03', 'pay_date': '2026-09-17'}

| field | claimed | found | status |
|---|---|---|---|
| distribution_amount | 2.330 | 2.330000 | SUPPORTED |
| currency | USD | USD | DERIVED |
| ex_date | 2026-09-03 | 2026-09-03 | SUPPORTED |
| record_date | 2026-09-03 | 2026-09-03 | SUPPORTED |
| pay_date | 2026-09-17 | 2026-09-17 | SUPPORTED |

Evidence:
- **ex_date** = 2026-09-03 (QUOTATION, ISSUER)
  - published: None
  - url: https://ir.homedepot.com/stock-information/dividend-history
  - quote: 08/20/26 09/03/26 09/03/26 09/17/26 $2.330000 Cash, quarterly
- **record_date** = 2026-09-03 (QUOTATION, ISSUER)
  - published: None
  - url: https://ir.homedepot.com/stock-information/dividend-history
  - quote: 08/20/26 09/03/26 09/03/26 09/17/26 $2.330000 Cash, quarterly
- **pay_date** = 2026-09-17 (QUOTATION, ISSUER)
  - published: None
  - url: https://ir.homedepot.com/stock-information/dividend-history
  - quote: 08/20/26 09/03/26 09/03/26 09/17/26 $2.330000 Cash, quarterly
- **distribution_amount** = 2.330000 (QUOTATION, ISSUER)
  - published: None
  - url: https://ir.homedepot.com/stock-information/dividend-history
  - quote: 08/20/26 09/03/26 09/03/26 09/17/26 $2.330000 Cash, quarterly
- **currency** = USD (DERIVATION, ISSUER)
  - published: None
  - url: https://ir.homedepot.com/stock-information/dividend-history
  - quote: 08/20/26 09/03/26 09/03/26 09/17/26 $2.330000 Cash, quarterly

## [P1] IBM-2026-11-10

- system status: **VERIFIED**  reasons: ALL_FIELDS_EVIDENCED
- current label: machine_attestation
- claim: {'ex_date': '2026-11-10', 'distribution_amount': '1.690', 'currency': 'USD', 'record_date': '2026-11-10', 'pay_date': '2026-12-10'}

| field | claimed | found | status |
|---|---|---|---|
| distribution_amount | 1.690 | 1.69 | SUPPORTED |
| currency | USD | USD | DERIVED |
| ex_date | 2026-11-10 | 2026-11-10 | DERIVED |
| record_date | 2026-11-10 | 2026-11-10 | SUPPORTED |
| pay_date | 2026-12-10 | 2026-12-10 | SUPPORTED |

Evidence:
- **distribution_amount** = 1.69 (QUOTATION, REGULATOR)
  - published: 2026-10-22
  - url: https://www.sec.gov/Archives/edgar/data/51143/000005114326000095/ibm-20260930.htm
  - quote: Subsequent Events : On October 21, 2026, the company announced that the Board of Directors approved a quarterly dividend of $ 1.69 per common share
- **currency** = USD (DERIVATION, REGULATOR)
  - published: 2026-10-22
  - url: https://www.sec.gov/Archives/edgar/data/51143/000005114326000095/ibm-20260930.htm
  - quote: Subsequent Events : On October 21, 2026, the company announced that the Board of Directors approved a quarterly dividend of $ 1.69 per common share
- **pay_date** = 2026-12-10 (QUOTATION, REGULATOR)
  - published: 2026-10-22
  - url: https://www.sec.gov/Archives/edgar/data/51143/000005114326000095/ibm-20260930.htm
  - quote: The dividend is payable December 10, 2026 to stockholders of record on November 10, 2026
- **record_date** = 2026-11-10 (QUOTATION, REGULATOR)
  - published: 2026-10-22
  - url: https://www.sec.gov/Archives/edgar/data/51143/000005114326000095/ibm-20260930.htm
  - quote: The dividend is payable December 10, 2026 to stockholders of record on November 10, 2026
- **ex_date** = 2026-11-10 (DERIVATION, REGULATOR)
  - published: 2026-10-22
  - url: https://www.sec.gov/Archives/edgar/data/51143/000005114326000095/ibm-20260930.htm
  - quote: The dividend is payable December 10, 2026 to stockholders of record on November 10, 2026

## [P1] KO-2026-09-15

- system status: **VERIFIED**  reasons: ALL_FIELDS_EVIDENCED
- current label: machine_attestation
- claim: {'ex_date': '2026-09-15', 'distribution_amount': '0.530', 'currency': 'USD', 'record_date': '2026-09-15', 'pay_date': '2026-10-01'}

| field | claimed | found | status |
|---|---|---|---|
| distribution_amount | 0.530 | 0.53 | SUPPORTED |
| currency | USD | USD | DERIVED |
| ex_date | 2026-09-15 | 2026-09-15 | DERIVED |
| record_date | 2026-09-15 | 2026-09-15 | SUPPORTED |
| pay_date | 2026-10-01 | 2026-10-01 | SUPPORTED |

Evidence:
- **distribution_amount** = 0.53 (QUOTATION, REGULATOR)
  - published: 2026-07-29
  - url: https://www.sec.gov/Archives/edgar/data/21344/000162828026050503/ko-20260703.htm
  - quote: Our Board of Directors approved the Company’s regular quarterly dividend of $0.53 per share at its July 2026 meeting
- **currency** = USD (DERIVATION, REGULATOR)
  - published: 2026-07-29
  - url: https://www.sec.gov/Archives/edgar/data/21344/000162828026050503/ko-20260703.htm
  - quote: Our Board of Directors approved the Company’s regular quarterly dividend of $0.53 per share at its July 2026 meeting
- **pay_date** = 2026-10-01 (QUOTATION, REGULATOR)
  - published: 2026-07-29
  - url: https://www.sec.gov/Archives/edgar/data/21344/000162828026050503/ko-20260703.htm
  - quote: This dividend is payable on October 1, 2026 to shareowners of record as of the close of business on September 15, 2026
- **record_date** = 2026-09-15 (QUOTATION, REGULATOR)
  - published: 2026-07-29
  - url: https://www.sec.gov/Archives/edgar/data/21344/000162828026050503/ko-20260703.htm
  - quote: This dividend is payable on October 1, 2026 to shareowners of record as of the close of business on September 15, 2026
- **ex_date** = 2026-09-15 (DERIVATION, REGULATOR)
  - published: 2026-07-29
  - url: https://www.sec.gov/Archives/edgar/data/21344/000162828026050503/ko-20260703.htm
  - quote: This dividend is payable on October 1, 2026 to shareowners of record as of the close of business on September 15, 2026

## [P1] MSFT-2026-11-19

- system status: **VERIFIED**  reasons: ALL_FIELDS_EVIDENCED
- current label: machine_attestation
- claim: {'ex_date': '2026-11-19', 'distribution_amount': '0.980', 'currency': 'USD', 'record_date': '2026-11-19', 'pay_date': '2026-12-10'}

| field | claimed | found | status |
|---|---|---|---|
| distribution_amount | 0.980 | 0.98 | SUPPORTED |
| currency | USD | USD | DERIVED |
| ex_date | 2026-11-19 | 2026-11-19 | DERIVED |
| record_date | 2026-11-19 | 2026-11-19 | SUPPORTED |
| pay_date | 2026-12-10 | 2026-12-10 | SUPPORTED |

Evidence:
- **record_date** = 2026-11-19 (QUOTATION, REGULATOR)
  - published: 2026-10-28
  - url: https://www.sec.gov/Archives/edgar/data/789019/000119312526436133/msft-20260930.htm
  - quote: September 15, 2026 November 19, 2026 December 10, 2026 $ 0.98 $ 7,279
- **pay_date** = 2026-12-10 (QUOTATION, REGULATOR)
  - published: 2026-10-28
  - url: https://www.sec.gov/Archives/edgar/data/789019/000119312526436133/msft-20260930.htm
  - quote: September 15, 2026 November 19, 2026 December 10, 2026 $ 0.98 $ 7,279
- **distribution_amount** = 0.98 (QUOTATION, REGULATOR)
  - published: 2026-10-28
  - url: https://www.sec.gov/Archives/edgar/data/789019/000119312526436133/msft-20260930.htm
  - quote: September 15, 2026 November 19, 2026 December 10, 2026 $ 0.98 $ 7,279
- **currency** = USD (DERIVATION, REGULATOR)
  - published: 2026-10-28
  - url: https://www.sec.gov/Archives/edgar/data/789019/000119312526436133/msft-20260930.htm
  - quote: September 15, 2026 November 19, 2026 December 10, 2026 $ 0.98 $ 7,279
- **ex_date** = 2026-11-19 (DERIVATION, REGULATOR)
  - published: 2026-10-28
  - url: https://www.sec.gov/Archives/edgar/data/789019/000119312526436133/msft-20260930.htm
  - quote: September 15, 2026 November 19, 2026 December 10, 2026 $ 0.98 $ 7,279

## [P1] NUE-2026-09-30

- system status: **VERIFIED**  reasons: ALL_FIELDS_EVIDENCED
- current label: pending_review
- claim: {'ex_date': '2026-09-30', 'distribution_amount': '0.560', 'currency': 'USD', 'record_date': '2026-09-30', 'pay_date': '2026-11-10'}

| field | claimed | found | status |
|---|---|---|---|
| distribution_amount | 0.560 | 0.56 | SUPPORTED |
| currency | USD | USD | SUPPORTED |
| ex_date | 2026-09-30 | 2026-09-30 | DERIVED |
| record_date | 2026-09-30 | 2026-09-30 | SUPPORTED |
| pay_date | 2026-11-10 | 2026-11-10 | SUPPORTED |

Evidence:
- **distribution_amount** = 0.56 (QUOTATION, REGULATOR)
  - published: 2026-10-26
  - url: https://www.sec.gov/Archives/edgar/data/73309/000119312526432117/d129328dex991.htm
  - quote: On September 18, 2026, Nucor’s Board of Directors declared a cash dividend of $0.56 per share
- **currency** = USD (DERIVATION, REGULATOR)
  - published: 2026-10-26
  - url: https://www.sec.gov/Archives/edgar/data/73309/000119312526432117/d129328dex991.htm
  - quote: On September 18, 2026, Nucor’s Board of Directors declared a cash dividend of $0.56 per share
- **pay_date** = 2026-11-10 (QUOTATION, REGULATOR)
  - published: 2026-10-26
  - url: https://www.sec.gov/Archives/edgar/data/73309/000119312526432117/d129328dex991.htm
  - quote: This cash dividend is payable on November 10, 2026, to stockholders of record as of September 30, 2026 and is Nucor’s 214 th consecutive quarterly cash dividend
- **record_date** = 2026-09-30 (QUOTATION, REGULATOR)
  - published: 2026-10-26
  - url: https://www.sec.gov/Archives/edgar/data/73309/000119312526432117/d129328dex991.htm
  - quote: This cash dividend is payable on November 10, 2026, to stockholders of record as of September 30, 2026 and is Nucor’s 214 th consecutive quarterly cash dividend
- **distribution_amount** = 0.56 (QUOTATION, REGULATOR)
  - published: 2026-11-10
  - url: https://data.sec.gov/api/xbrl/companyconcept/CIK0000073309/us-gaap/CommonStockDividendsPerShareDeclared.json
  - quote: CommonStockDividendsPerShareDeclared = 0.56 USD/shares for the period 2026-07-05 to 2026-10-03, reported on form 10-Q filed 2026-11-10 (accession 0001193125-26-454565)
- **currency** = USD (QUOTATION, REGULATOR)
  - published: 2026-11-10
  - url: https://data.sec.gov/api/xbrl/companyconcept/CIK0000073309/us-gaap/CommonStockDividendsPerShareDeclared.json
  - quote: CommonStockDividendsPerShareDeclared = 0.56 USD/shares for the period 2026-07-05 to 2026-10-03, reported on form 10-Q filed 2026-11-10 (accession 0001193125-26-454565)
- **ex_date** = 2026-09-30 (DERIVATION, REGULATOR)
  - published: 2026-10-26
  - url: https://www.sec.gov/Archives/edgar/data/73309/000119312526432117/d129328dex991.htm
  - quote: This cash dividend is payable on November 10, 2026, to stockholders of record as of September 30, 2026 and is Nucor’s 214 th consecutive quarterly cash dividend

## [P1] PAYX-2026-10-26

- system status: **VERIFIED**  reasons: ALL_FIELDS_EVIDENCED
- current label: pending_review
- claim: {'ex_date': '2026-10-26', 'distribution_amount': '1.190', 'currency': 'USD', 'record_date': '2026-10-26', 'pay_date': '2026-11-25'}

| field | claimed | found | status |
|---|---|---|---|
| distribution_amount | 1.190 | 1.19 | SUPPORTED |
| currency | USD | USD | DERIVED |
| ex_date | 2026-10-26 | 2026-10-26 | DERIVED |
| record_date | 2026-10-26 | 2026-10-26 | SUPPORTED |
| pay_date | 2026-11-25 | 2026-11-25 | SUPPORTED |

Evidence:
- **distribution_amount** = 1.19 (QUOTATION, ISSUER)
  - published: None
  - url: https://investor.paychex.com/news-events/press-releases/detail/855/paychex-declares-quarterly-dividend
  - quote: (Nasdaq: PAYX) declared a regular quarterly cash dividend on Paychex common stock of $1.19 per share, payable on November 25, 2026, to shareholders of record as of October 26, 2026
- **currency** = USD (DERIVATION, ISSUER)
  - published: None
  - url: https://investor.paychex.com/news-events/press-releases/detail/855/paychex-declares-quarterly-dividend
  - quote: (Nasdaq: PAYX) declared a regular quarterly cash dividend on Paychex common stock of $1.19 per share, payable on November 25, 2026, to shareholders of record as of October 26, 2026
- **pay_date** = 2026-11-25 (QUOTATION, ISSUER)
  - published: None
  - url: https://investor.paychex.com/news-events/press-releases/detail/855/paychex-declares-quarterly-dividend
  - quote: (Nasdaq: PAYX) declared a regular quarterly cash dividend on Paychex common stock of $1.19 per share, payable on November 25, 2026, to shareholders of record as of October 26, 2026
- **record_date** = 2026-10-26 (QUOTATION, ISSUER)
  - published: None
  - url: https://investor.paychex.com/news-events/press-releases/detail/855/paychex-declares-quarterly-dividend
  - quote: (Nasdaq: PAYX) declared a regular quarterly cash dividend on Paychex common stock of $1.19 per share, payable on November 25, 2026, to shareholders of record as of October 26, 2026
- **ex_date** = 2026-10-26 (DERIVATION, ISSUER)
  - published: None
  - url: https://investor.paychex.com/news-events/press-releases/detail/855/paychex-declares-quarterly-dividend
  - quote: (Nasdaq: PAYX) declared a regular quarterly cash dividend on Paychex common stock of $1.19 per share, payable on November 25, 2026, to shareholders of record as of October 26, 2026

## [P1] XOM-2026-11-16

- system status: **VERIFIED**  reasons: ALL_FIELDS_EVIDENCED
- current label: machine_attestation
- claim: {'ex_date': '2026-11-16', 'distribution_amount': '1.070', 'currency': 'USD', 'record_date': '2026-11-16', 'pay_date': '2026-12-10'}

| field | claimed | found | status |
|---|---|---|---|
| distribution_amount | 1.070 | 1.07 | SUPPORTED |
| currency | USD | USD | DERIVED |
| ex_date | 2026-11-16 | 2026-11-16 | DERIVED |
| record_date | 2026-11-16 | 2026-11-16 | SUPPORTED |
| pay_date | 2026-12-10 | 2026-12-10 | SUPPORTED |

Evidence:
- **distribution_amount** = 1.07 (QUOTATION, REGULATOR)
  - published: 2026-10-30
  - url: https://www.sec.gov/Archives/edgar/data/2115436/000211543626000018/livef8k3q26991.htm
  - quote: Declared a fourth-quarter dividend of $1.07 per share, payable on December 10, 2026, to shareholders of record of common stock at the close of business on November 16, 2026 2 EARNINGS AND VOLUME SUMMARY BY SEGMENT 3Q26 2Q26 Dollars in millions (unless otherwise noted) YTD 2026 YTD 2025 Earnings/(Loss) (U.S
- **currency** = USD (DERIVATION, REGULATOR)
  - published: 2026-10-30
  - url: https://www.sec.gov/Archives/edgar/data/2115436/000211543626000018/livef8k3q26991.htm
  - quote: Declared a fourth-quarter dividend of $1.07 per share, payable on December 10, 2026, to shareholders of record of common stock at the close of business on November 16, 2026 2 EARNINGS AND VOLUME SUMMARY BY SEGMENT 3Q26 2Q26 Dollars in millions (unless otherwise noted) YTD 2026 YTD 2025 Earnings/(Loss) (U.S
- **pay_date** = 2026-12-10 (QUOTATION, REGULATOR)
  - published: 2026-10-30
  - url: https://www.sec.gov/Archives/edgar/data/2115436/000211543626000018/livef8k3q26991.htm
  - quote: Declared a fourth-quarter dividend of $1.07 per share, payable on December 10, 2026, to shareholders of record of common stock at the close of business on November 16, 2026 2 EARNINGS AND VOLUME SUMMARY BY SEGMENT 3Q26 2Q26 Dollars in millions (unless otherwise noted) YTD 2026 YTD 2025 Earnings/(Loss) (U.S
- **record_date** = 2026-11-16 (QUOTATION, REGULATOR)
  - published: 2026-10-30
  - url: https://www.sec.gov/Archives/edgar/data/2115436/000211543626000018/livef8k3q26991.htm
  - quote: Declared a fourth-quarter dividend of $1.07 per share, payable on December 10, 2026, to shareholders of record of common stock at the close of business on November 16, 2026 2 EARNINGS AND VOLUME SUMMARY BY SEGMENT 3Q26 2Q26 Dollars in millions (unless otherwise noted) YTD 2026 YTD 2025 Earnings/(Loss) (U.S
- **ex_date** = 2026-11-16 (DERIVATION, REGULATOR)
  - published: 2026-10-30
  - url: https://www.sec.gov/Archives/edgar/data/2115436/000211543626000018/livef8k3q26991.htm
  - quote: Declared a fourth-quarter dividend of $1.07 per share, payable on December 10, 2026, to shareholders of record of common stock at the close of business on November 16, 2026 2 EARNINGS AND VOLUME SUMMARY BY SEGMENT 3Q26 2Q26 Dollars in millions (unless otherwise noted) YTD 2026 YTD 2025 Earnings/(Loss) (U.S

## [P2] ADP-2026-09-11

- system status: **BLOCKED**  reasons: EVENT_IDENTITY_UNMATCHED, FIELD_MISSING, NON_CRITICAL_MISSING
- current label: pending_review
- claim: {'ex_date': '2026-09-11', 'distribution_amount': '1.700', 'currency': 'USD', 'record_date': '2026-09-11', 'pay_date': '2026-10-01'}

| field | claimed | found | status |
|---|---|---|---|
| distribution_amount | 1.700 | 1.7 | SUPPORTED |
| currency | USD | USD | SUPPORTED |
| ex_date | 2026-09-11 | None | MISSING |
| record_date | 2026-09-11 | None | MISSING |
| pay_date | 2026-10-01 | None | MISSING |

Evidence:
- **distribution_amount** = 1.7 (QUOTATION, REGULATOR)
  - published: 2026-10-30
  - url: https://data.sec.gov/api/xbrl/companyconcept/CIK0000008670/us-gaap/CommonStockDividendsPerShareDeclared.json
  - quote: CommonStockDividendsPerShareDeclared = 1.7 USD/shares for the period 2026-07-01 to 2026-09-30, reported on form 10-Q filed 2026-10-30 (accession 0000008670-26-000044)
- **currency** = USD (QUOTATION, REGULATOR)
  - published: 2026-10-30
  - url: https://data.sec.gov/api/xbrl/companyconcept/CIK0000008670/us-gaap/CommonStockDividendsPerShareDeclared.json
  - quote: CommonStockDividendsPerShareDeclared = 1.7 USD/shares for the period 2026-07-01 to 2026-09-30, reported on form 10-Q filed 2026-10-30 (accession 0000008670-26-000044)

## [P2] DUK-2026-11-13

- system status: **BLOCKED**  reasons: EVENT_TYPE_CONFLICT
- current label: pending_review
- claim: {'ex_date': '2026-11-13', 'distribution_amount': '1.085', 'currency': 'USD', 'record_date': '2026-11-13', 'pay_date': '2026-12-16'}

| field | claimed | found | status |
|---|---|---|---|
| distribution_amount | 1.085 | 1.085 | SUPPORTED |
| currency | USD | USD | DERIVED |
| ex_date | 2026-11-13 | 2026-11-13 | SUPPORTED |
| record_date | 2026-11-13 | 2026-11-13 | SUPPORTED |
| pay_date | 2026-12-16 | 2026-12-16 | SUPPORTED |

Evidence:
- **ex_date** = 2026-11-13 (QUOTATION, ISSUER)
  - published: None
  - url: https://investors.duke-energy.com/stock-info/dividend-history/default.aspx
  - quote: 11/13/2026 11/13/2026 12/16/2026 $1.085
- **record_date** = 2026-11-13 (QUOTATION, ISSUER)
  - published: None
  - url: https://investors.duke-energy.com/stock-info/dividend-history/default.aspx
  - quote: 11/13/2026 11/13/2026 12/16/2026 $1.085
- **pay_date** = 2026-12-16 (QUOTATION, ISSUER)
  - published: None
  - url: https://investors.duke-energy.com/stock-info/dividend-history/default.aspx
  - quote: 11/13/2026 11/13/2026 12/16/2026 $1.085
- **distribution_amount** = 1.085 (QUOTATION, ISSUER)
  - published: None
  - url: https://investors.duke-energy.com/stock-info/dividend-history/default.aspx
  - quote: 11/13/2026 11/13/2026 12/16/2026 $1.085
- **currency** = USD (DERIVATION, ISSUER)
  - published: None
  - url: https://investors.duke-energy.com/stock-info/dividend-history/default.aspx
  - quote: 11/13/2026 11/13/2026 12/16/2026 $1.085

## [P2] HSY-2026-11-16

- system status: **BLOCKED**  reasons: EVENT_IDENTITY_UNMATCHED, FIELD_MISSING, NON_CRITICAL_MISSING
- current label: pending_review
- claim: {'ex_date': '2026-11-16', 'distribution_amount': '1.452', 'currency': 'USD', 'record_date': '2026-11-16', 'pay_date': '2026-12-15'}

| field | claimed | found | status |
|---|---|---|---|
| distribution_amount | 1.452 | None | MISSING |
| currency | USD | None | MISSING |
| ex_date | 2026-11-16 | None | MISSING |
| record_date | 2026-11-16 | None | MISSING |
| pay_date | 2026-12-15 | None | MISSING |

Evidence:
- (no evidence records)

## [P2] ITW-2026-09-30

- system status: **BLOCKED**  reasons: EVENT_IDENTITY_UNMATCHED, FIELD_MISSING, NON_CRITICAL_MISSING
- current label: pending_review
- claim: {'ex_date': '2026-09-30', 'distribution_amount': '1.720', 'currency': 'USD', 'record_date': '2026-09-30', 'pay_date': '2026-10-09'}

| field | claimed | found | status |
|---|---|---|---|
| distribution_amount | 1.720 | 1.72 | SUPPORTED |
| currency | USD | USD | SUPPORTED |
| ex_date | 2026-09-30 | None | MISSING |
| record_date | 2026-09-30 | None | MISSING |
| pay_date | 2026-10-09 | None | MISSING |

Evidence:
- **distribution_amount** = 1.72 (QUOTATION, REGULATOR)
  - published: 2026-10-28
  - url: https://data.sec.gov/api/xbrl/companyconcept/CIK0000049826/us-gaap/CommonStockDividendsPerShareDeclared.json
  - quote: CommonStockDividendsPerShareDeclared = 1.72 USD/shares for the period 2026-07-01 to 2026-09-30, reported on form 10-Q filed 2026-10-28 (accession 0000049826-26-000060)
- **currency** = USD (QUOTATION, REGULATOR)
  - published: 2026-10-28
  - url: https://data.sec.gov/api/xbrl/companyconcept/CIK0000049826/us-gaap/CommonStockDividendsPerShareDeclared.json
  - quote: CommonStockDividendsPerShareDeclared = 1.72 USD/shares for the period 2026-07-01 to 2026-09-30, reported on form 10-Q filed 2026-10-28 (accession 0000049826-26-000060)

## [P2] JNJ-2026-11-24

- system status: **BLOCKED**  reasons: EVENT_IDENTITY_UNMATCHED, FIELD_MISSING, NON_CRITICAL_MISSING
- current label: pending_review
- claim: {'ex_date': '2026-11-24', 'distribution_amount': '1.340', 'currency': 'USD', 'record_date': '2026-11-24', 'pay_date': '2026-12-08'}

| field | claimed | found | status |
|---|---|---|---|
| distribution_amount | 1.340 | None | MISSING |
| currency | USD | None | MISSING |
| ex_date | 2026-11-24 | None | MISSING |
| record_date | 2026-11-24 | None | MISSING |
| pay_date | 2026-12-08 | None | MISSING |

Evidence:
- (no evidence records)

## [P2] MAIN-2026-11-06

- system status: **BLOCKED**  reasons: EVENT_IDENTITY_UNMATCHED, FIELD_MISSING, NON_CRITICAL_MISSING
- current label: pending_review
- claim: {'ex_date': '2026-11-06', 'distribution_amount': '0.265', 'currency': 'USD', 'record_date': '2026-11-06', 'pay_date': '2026-11-13'}

| field | claimed | found | status |
|---|---|---|---|
| distribution_amount | 0.265 | None | MISSING |
| currency | USD | None | MISSING |
| ex_date | 2026-11-06 | None | MISSING |
| record_date | 2026-11-06 | None | MISSING |
| pay_date | 2026-11-13 | None | MISSING |

Evidence:
- (no evidence records)

## [P2] O-2026-10-30

- system status: **BLOCKED**  reasons: EVENT_IDENTITY_UNMATCHED, FIELD_MISSING, NON_CRITICAL_MISSING
- current label: pending_review
- claim: {'ex_date': '2026-10-30', 'distribution_amount': '0.2715', 'currency': 'USD', 'record_date': '2026-10-30', 'pay_date': '2026-11-13'}

| field | claimed | found | status |
|---|---|---|---|
| distribution_amount | 0.2715 | None | MISSING |
| currency | USD | None | MISSING |
| ex_date | 2026-10-30 | None | MISSING |
| record_date | 2026-10-30 | None | MISSING |
| pay_date | 2026-11-13 | None | MISSING |

Evidence:
- (no evidence records)

## [P2] PEP-2026-09-04

- system status: **BLOCKED**  reasons: EVENT_IDENTITY_UNMATCHED, FIELD_MISSING, NON_CRITICAL_MISSING
- current label: pending_review
- claim: {'ex_date': '2026-09-04', 'distribution_amount': '1.480', 'currency': 'USD', 'record_date': '2026-09-04', 'pay_date': '2026-09-30'}

| field | claimed | found | status |
|---|---|---|---|
| distribution_amount | 1.480 | 1.48 | SUPPORTED |
| currency | USD | USD | SUPPORTED |
| ex_date | 2026-09-04 | None | MISSING |
| record_date | 2026-09-04 | None | MISSING |
| pay_date | 2026-09-30 | None | MISSING |

Evidence:
- **distribution_amount** = 1.48 (QUOTATION, REGULATOR)
  - published: 2026-10-08
  - url: https://data.sec.gov/api/xbrl/companyconcept/CIK0000077476/us-gaap/CommonStockDividendsPerShareDeclared.json
  - quote: CommonStockDividendsPerShareDeclared = 1.48 USD/shares for the period 2026-06-14 to 2026-09-05, reported on form 10-Q filed 2026-10-08 (accession 0000077476-26-000048)
- **currency** = USD (QUOTATION, REGULATOR)
  - published: 2026-10-08
  - url: https://data.sec.gov/api/xbrl/companyconcept/CIK0000077476/us-gaap/CommonStockDividendsPerShareDeclared.json
  - quote: CommonStockDividendsPerShareDeclared = 1.48 USD/shares for the period 2026-06-14 to 2026-09-05, reported on form 10-Q filed 2026-10-08 (accession 0000077476-26-000048)

## [P2] PG-2026-10-23

- system status: **BLOCKED**  reasons: NO_EVIDENCE_FOUND, FIELD_MISSING, NON_CRITICAL_MISSING
- current label: pending_review
- claim: {'ex_date': '2026-10-23', 'distribution_amount': '1.0885', 'currency': 'USD', 'record_date': '2026-10-23', 'pay_date': '2026-11-16'}

| field | claimed | found | status |
|---|---|---|---|
| distribution_amount | 1.0885 | None | MISSING |
| currency | USD | None | MISSING |
| ex_date | 2026-10-23 | None | MISSING |
| record_date | 2026-10-23 | None | MISSING |
| pay_date | 2026-11-16 | None | MISSING |

Evidence:
- (no evidence records)

## [P2] SYY-2026-10-02

- system status: **BLOCKED**  reasons: EVENT_TYPE_CONFLICT, CONFLICTING_EVIDENCE
- current label: pending_review
- claim: {'ex_date': '2026-10-02', 'distribution_amount': '0.550', 'currency': 'USD', 'record_date': '2026-10-02', 'pay_date': '2026-10-23'}

| field | claimed | found | status |
|---|---|---|---|
| distribution_amount | 0.550 | 0.5500 | SUPPORTED |
| currency | USD | USD | DERIVED |
| ex_date | 2026-10-02 | 2026-10-01 | CONFLICT |
| record_date | 2026-10-02 | 2026-10-02 | SUPPORTED |
| pay_date | 2026-10-23 | 2026-10-23 | SUPPORTED |

Evidence:
- **ex_date** = 2026-10-01 (QUOTATION, ISSUER)
  - published: None
  - url: https://investors.sysco.com/stock-information/dividend-history
  - quote: 08/20/26 10/01/26 10/02/26 10/23/26 $0.5500 U.S. Currency
- **record_date** = 2026-10-02 (QUOTATION, ISSUER)
  - published: None
  - url: https://investors.sysco.com/stock-information/dividend-history
  - quote: 08/20/26 10/01/26 10/02/26 10/23/26 $0.5500 U.S. Currency
- **pay_date** = 2026-10-23 (QUOTATION, ISSUER)
  - published: None
  - url: https://investors.sysco.com/stock-information/dividend-history
  - quote: 08/20/26 10/01/26 10/02/26 10/23/26 $0.5500 U.S. Currency
- **distribution_amount** = 0.5500 (QUOTATION, ISSUER)
  - published: None
  - url: https://investors.sysco.com/stock-information/dividend-history
  - quote: 08/20/26 10/01/26 10/02/26 10/23/26 $0.5500 U.S. Currency
- **currency** = USD (DERIVATION, ISSUER)
  - published: None
  - url: https://investors.sysco.com/stock-information/dividend-history
  - quote: 08/20/26 10/01/26 10/02/26 10/23/26 $0.5500 U.S. Currency

## [P2] VZ-2026-10-09

- system status: **BLOCKED**  reasons: NO_EVIDENCE_FOUND, FIELD_MISSING, NON_CRITICAL_MISSING
- current label: pending_review
- claim: {'ex_date': '2026-10-09', 'distribution_amount': '0.7075', 'currency': 'USD', 'record_date': '2026-10-09', 'pay_date': '2026-11-02'}

| field | claimed | found | status |
|---|---|---|---|
| distribution_amount | 0.7075 | None | MISSING |
| currency | USD | None | MISSING |
| ex_date | 2026-10-09 | None | MISSING |
| record_date | 2026-10-09 | None | MISSING |
| pay_date | 2026-11-02 | None | MISSING |

Evidence:
- (no evidence records)

## [P3] AAPL-2026-11-12-OPS

- system status: **VERIFIED**  reasons: ALL_FIELDS_EVIDENCED
- current label: scenario_unlabelled
- claim: {'ex_date': '2026-11-12', 'distribution_amount': '0.270', 'currency': 'USD', 'record_date': '2026-11-12', 'pay_date': '2026-11-16'}

| field | claimed | found | status |
|---|---|---|---|
| distribution_amount | 0.270 | 0.27 | SUPPORTED |
| currency | USD | USD | DERIVED |
| ex_date | 2026-11-12 | 2026-11-12 | DERIVED |
| record_date | 2026-11-12 | 2026-11-12 | SUPPORTED |
| pay_date | 2026-11-16 | 2026-11-16 | SUPPORTED |

Evidence:
- **distribution_amount** = 0.27 (QUOTATION, REGULATOR)
  - published: 2026-11-02
  - url: https://www.sec.gov/Archives/edgar/data/320193/000032019326000024/a8-kex991q4202609262026.htm
  - quote: Thanks to our very high levels of customer satisfaction and loyalty, our installed base of active devices reached a new all-time high across all major product categories and geographic segments.” Apple’s board of directors has declared a cash dividend of $0.27 per share of the Company’s common stock
- **currency** = USD (DERIVATION, REGULATOR)
  - published: 2026-11-02
  - url: https://www.sec.gov/Archives/edgar/data/320193/000032019326000024/a8-kex991q4202609262026.htm
  - quote: Thanks to our very high levels of customer satisfaction and loyalty, our installed base of active devices reached a new all-time high across all major product categories and geographic segments.” Apple’s board of directors has declared a cash dividend of $0.27 per share of the Company’s common stock
- **pay_date** = 2026-11-16 (QUOTATION, REGULATOR)
  - published: 2026-11-02
  - url: https://www.sec.gov/Archives/edgar/data/320193/000032019326000024/a8-kex991q4202609262026.htm
  - quote: The dividend is payable on November 16, 2026, to shareholders of record as of the close of business on November 12, 2026
- **record_date** = 2026-11-12 (QUOTATION, REGULATOR)
  - published: 2026-11-02
  - url: https://www.sec.gov/Archives/edgar/data/320193/000032019326000024/a8-kex991q4202609262026.htm
  - quote: The dividend is payable on November 16, 2026, to shareholders of record as of the close of business on November 12, 2026
- **ex_date** = 2026-11-12 (DERIVATION, REGULATOR)
  - published: 2026-11-02
  - url: https://www.sec.gov/Archives/edgar/data/320193/000032019326000024/a8-kex991q4202609262026.htm
  - quote: The dividend is payable on November 16, 2026, to shareholders of record as of the close of business on November 12, 2026

## [P3] AAPL-2026-11-12-SYN-FUTURE_PUBLISH

- system status: **VERIFIED**  reasons: FUTURE_EVIDENCE_EXCLUDED, ALL_FIELDS_EVIDENCED
- current label: constructed
- claim: {'ex_date': '2026-11-12', 'distribution_amount': '0.270', 'currency': 'USD', 'record_date': '2026-11-12', 'pay_date': '2026-11-16'}

| field | claimed | found | status |
|---|---|---|---|
| distribution_amount | 0.270 | 0.27 | SUPPORTED |
| currency | USD | USD | DERIVED |
| ex_date | 2026-11-12 | 2026-11-12 | DERIVED |
| record_date | 2026-11-12 | 2026-11-12 | SUPPORTED |
| pay_date | 2026-11-16 | 2026-11-16 | SUPPORTED |

Evidence:
- **distribution_amount** = 0.27 (QUOTATION, REGULATOR)
  - published: 2026-11-02
  - url: https://www.sec.gov/Archives/edgar/data/320193/000032019326000024/a8-kex991q4202609262026.htm
  - quote: Thanks to our very high levels of customer satisfaction and loyalty, our installed base of active devices reached a new all-time high across all major product categories and geographic segments.” Apple’s board of directors has declared a cash dividend of $0.27 per share of the Company’s common stock
- **currency** = USD (DERIVATION, REGULATOR)
  - published: 2026-11-02
  - url: https://www.sec.gov/Archives/edgar/data/320193/000032019326000024/a8-kex991q4202609262026.htm
  - quote: Thanks to our very high levels of customer satisfaction and loyalty, our installed base of active devices reached a new all-time high across all major product categories and geographic segments.” Apple’s board of directors has declared a cash dividend of $0.27 per share of the Company’s common stock
- **pay_date** = 2026-11-16 (QUOTATION, REGULATOR)
  - published: 2026-11-02
  - url: https://www.sec.gov/Archives/edgar/data/320193/000032019326000024/a8-kex991q4202609262026.htm
  - quote: The dividend is payable on November 16, 2026, to shareholders of record as of the close of business on November 12, 2026
- **record_date** = 2026-11-12 (QUOTATION, REGULATOR)
  - published: 2026-11-02
  - url: https://www.sec.gov/Archives/edgar/data/320193/000032019326000024/a8-kex991q4202609262026.htm
  - quote: The dividend is payable on November 16, 2026, to shareholders of record as of the close of business on November 12, 2026
- **ex_date** = 2026-11-12 (DERIVATION, REGULATOR)
  - published: 2026-11-02
  - url: https://www.sec.gov/Archives/edgar/data/320193/000032019326000024/a8-kex991q4202609262026.htm
  - quote: The dividend is payable on November 16, 2026, to shareholders of record as of the close of business on November 12, 2026

## [P3] AFL-2026-11-18-OPS

- system status: **VERIFIED**  reasons: ALL_FIELDS_EVIDENCED
- current label: scenario_unlabelled
- claim: {'ex_date': '2026-11-18', 'distribution_amount': '0.610', 'currency': 'USD', 'record_date': '2026-11-18', 'pay_date': '2026-12-01'}

| field | claimed | found | status |
|---|---|---|---|
| distribution_amount | 0.610 | 0.61 | SUPPORTED |
| currency | USD | USD | DERIVED |
| ex_date | 2026-11-18 | 2026-11-18 | DERIVED |
| record_date | 2026-11-18 | 2026-11-18 | SUPPORTED |
| pay_date | 2026-12-01 | 2026-12-01 | SUPPORTED |

Evidence:
- **distribution_amount** = 0.61 (QUOTATION, REGULATOR)
  - published: 2026-11-05
  - url: https://www.sec.gov/Archives/edgar/data/4977/000162828026070776/afl-20260930.htm
  - quote: (In millions) 2026 2025 Dividends paid in cash $ 898 $ 906 Dividends through issuance of treasury shares 31 33 Total dividends to shareholders $ 929 $ 939 In November 2026, the board of directors declared the fourth quarter cash dividend of $.61 per share, an increase of 5.2% compared with the same period in 2025
- **currency** = USD (DERIVATION, REGULATOR)
  - published: 2026-11-05
  - url: https://www.sec.gov/Archives/edgar/data/4977/000162828026070776/afl-20260930.htm
  - quote: (In millions) 2026 2025 Dividends paid in cash $ 898 $ 906 Dividends through issuance of treasury shares 31 33 Total dividends to shareholders $ 929 $ 939 In November 2026, the board of directors declared the fourth quarter cash dividend of $.61 per share, an increase of 5.2% compared with the same period in 2025
- **pay_date** = 2026-12-01 (QUOTATION, REGULATOR)
  - published: 2026-11-05
  - url: https://www.sec.gov/Archives/edgar/data/4977/000162828026070776/afl-20260930.htm
  - quote: The dividend is payable on December 1, 2026 to shareholders of record at the close of business on November 18, 2026
- **record_date** = 2026-11-18 (QUOTATION, REGULATOR)
  - published: 2026-11-05
  - url: https://www.sec.gov/Archives/edgar/data/4977/000162828026070776/afl-20260930.htm
  - quote: The dividend is payable on December 1, 2026 to shareholders of record at the close of business on November 18, 2026
- **ex_date** = 2026-11-18 (DERIVATION, REGULATOR)
  - published: 2026-11-05
  - url: https://www.sec.gov/Archives/edgar/data/4977/000162828026070776/afl-20260930.htm
  - quote: The dividend is payable on December 1, 2026 to shareholders of record at the close of business on November 18, 2026

## [P3] AVGO-2026-09-21-OPS

- system status: **VERIFIED**  reasons: ALL_FIELDS_EVIDENCED
- current label: scenario_unlabelled
- claim: {'ex_date': '2026-09-21', 'distribution_amount': '0.650', 'currency': 'USD', 'record_date': '2026-09-21', 'pay_date': '2026-09-30'}

| field | claimed | found | status |
|---|---|---|---|
| distribution_amount | 0.650 | 0.65 | SUPPORTED |
| currency | USD | USD | DERIVED |
| ex_date | 2026-09-21 | 2026-09-21 | DERIVED |
| record_date | 2026-09-21 | 2026-09-21 | SUPPORTED |
| pay_date | 2026-09-30 | 2026-09-30 | SUPPORTED |

Evidence:
- **distribution_amount** = 0.65 (QUOTATION, REGULATOR)
  - published: 2026-09-10
  - url: https://www.sec.gov/Archives/edgar/data/1730168/000173016826000080/avgo-20260802.htm
  - quote: Subsequent Events Cash Dividends Declared On September 1, 2026 , our Board of Directors declared a quarterly cash dividend of $ 0.65 per share on our common stock, payable on September 30, 2026 to stockholders of record on September 21, 2026
- **currency** = USD (DERIVATION, REGULATOR)
  - published: 2026-09-10
  - url: https://www.sec.gov/Archives/edgar/data/1730168/000173016826000080/avgo-20260802.htm
  - quote: Subsequent Events Cash Dividends Declared On September 1, 2026 , our Board of Directors declared a quarterly cash dividend of $ 0.65 per share on our common stock, payable on September 30, 2026 to stockholders of record on September 21, 2026
- **pay_date** = 2026-09-30 (QUOTATION, REGULATOR)
  - published: 2026-09-10
  - url: https://www.sec.gov/Archives/edgar/data/1730168/000173016826000080/avgo-20260802.htm
  - quote: Subsequent Events Cash Dividends Declared On September 1, 2026 , our Board of Directors declared a quarterly cash dividend of $ 0.65 per share on our common stock, payable on September 30, 2026 to stockholders of record on September 21, 2026
- **record_date** = 2026-09-21 (QUOTATION, REGULATOR)
  - published: 2026-09-10
  - url: https://www.sec.gov/Archives/edgar/data/1730168/000173016826000080/avgo-20260802.htm
  - quote: Subsequent Events Cash Dividends Declared On September 1, 2026 , our Board of Directors declared a quarterly cash dividend of $ 0.65 per share on our common stock, payable on September 30, 2026 to stockholders of record on September 21, 2026
- **ex_date** = 2026-09-21 (DERIVATION, REGULATOR)
  - published: 2026-09-10
  - url: https://www.sec.gov/Archives/edgar/data/1730168/000173016826000080/avgo-20260802.htm
  - quote: Subsequent Events Cash Dividends Declared On September 1, 2026 , our Board of Directors declared a quarterly cash dividend of $ 0.65 per share on our common stock, payable on September 30, 2026 to stockholders of record on September 21, 2026

## [P3] AVGO-2026-09-21-SYN-FUTURE_PUBLISH

- system status: **VERIFIED**  reasons: FUTURE_EVIDENCE_EXCLUDED, ALL_FIELDS_EVIDENCED
- current label: constructed
- claim: {'ex_date': '2026-09-21', 'distribution_amount': '0.650', 'currency': 'USD', 'record_date': '2026-09-21', 'pay_date': '2026-09-30'}

| field | claimed | found | status |
|---|---|---|---|
| distribution_amount | 0.650 | 0.65 | SUPPORTED |
| currency | USD | USD | DERIVED |
| ex_date | 2026-09-21 | 2026-09-21 | DERIVED |
| record_date | 2026-09-21 | 2026-09-21 | SUPPORTED |
| pay_date | 2026-09-30 | 2026-09-30 | SUPPORTED |

Evidence:
- **distribution_amount** = 0.65 (QUOTATION, REGULATOR)
  - published: 2026-09-10
  - url: https://www.sec.gov/Archives/edgar/data/1730168/000173016826000080/avgo-20260802.htm
  - quote: Subsequent Events Cash Dividends Declared On September 1, 2026 , our Board of Directors declared a quarterly cash dividend of $ 0.65 per share on our common stock, payable on September 30, 2026 to stockholders of record on September 21, 2026
- **currency** = USD (DERIVATION, REGULATOR)
  - published: 2026-09-10
  - url: https://www.sec.gov/Archives/edgar/data/1730168/000173016826000080/avgo-20260802.htm
  - quote: Subsequent Events Cash Dividends Declared On September 1, 2026 , our Board of Directors declared a quarterly cash dividend of $ 0.65 per share on our common stock, payable on September 30, 2026 to stockholders of record on September 21, 2026
- **pay_date** = 2026-09-30 (QUOTATION, REGULATOR)
  - published: 2026-09-10
  - url: https://www.sec.gov/Archives/edgar/data/1730168/000173016826000080/avgo-20260802.htm
  - quote: Subsequent Events Cash Dividends Declared On September 1, 2026 , our Board of Directors declared a quarterly cash dividend of $ 0.65 per share on our common stock, payable on September 30, 2026 to stockholders of record on September 21, 2026
- **record_date** = 2026-09-21 (QUOTATION, REGULATOR)
  - published: 2026-09-10
  - url: https://www.sec.gov/Archives/edgar/data/1730168/000173016826000080/avgo-20260802.htm
  - quote: Subsequent Events Cash Dividends Declared On September 1, 2026 , our Board of Directors declared a quarterly cash dividend of $ 0.65 per share on our common stock, payable on September 30, 2026 to stockholders of record on September 21, 2026
- **ex_date** = 2026-09-21 (DERIVATION, REGULATOR)
  - published: 2026-09-10
  - url: https://www.sec.gov/Archives/edgar/data/1730168/000173016826000080/avgo-20260802.htm
  - quote: Subsequent Events Cash Dividends Declared On September 1, 2026 , our Board of Directors declared a quarterly cash dividend of $ 0.65 per share on our common stock, payable on September 30, 2026 to stockholders of record on September 21, 2026

## [P3] CSCO-2026-10-02-OPS

- system status: **VERIFIED**  reasons: ALL_FIELDS_EVIDENCED
- current label: scenario_unlabelled
- claim: {'ex_date': '2026-10-02', 'distribution_amount': '0.420', 'currency': 'USD', 'record_date': '2026-10-02', 'pay_date': '2026-10-21'}

| field | claimed | found | status |
|---|---|---|---|
| distribution_amount | 0.420 | 0.42 | SUPPORTED |
| currency | USD | USD | DERIVED |
| ex_date | 2026-10-02 | 2026-10-02 | DERIVED |
| record_date | 2026-10-02 | 2026-10-02 | SUPPORTED |
| pay_date | 2026-10-21 | 2026-10-21 | SUPPORTED |

Evidence:
- **distribution_amount** = 0.42 (QUOTATION, REGULATOR)
  - published: 2026-09-02
  - url: https://www.sec.gov/Archives/edgar/data/858877/000085887726000132/csco-20260725.htm
  - quote: Years Ended Per Share Amount Shares Weighted-Average Price per Share Amount Amount July 25, 2026 $ 1.66 $ 6,553 76 $ 80.26 $ 6,106 $ 12,659 July 26, 2025 $ 1.62 $ 6,437 105 $ 56.53 $ 5,995 $ 12,432 July 27, 2024 $ 1.58 $ 6,384 117 $ 49.45 $ 5,764 $ 12,148 On August 12, 2026, our Board of Directors declared a quarterly dividend of $0.42 per common share to be paid on October 21, 2026, to all stockh
- **currency** = USD (DERIVATION, REGULATOR)
  - published: 2026-09-02
  - url: https://www.sec.gov/Archives/edgar/data/858877/000085887726000132/csco-20260725.htm
  - quote: Years Ended Per Share Amount Shares Weighted-Average Price per Share Amount Amount July 25, 2026 $ 1.66 $ 6,553 76 $ 80.26 $ 6,106 $ 12,659 July 26, 2025 $ 1.62 $ 6,437 105 $ 56.53 $ 5,995 $ 12,432 July 27, 2024 $ 1.58 $ 6,384 117 $ 49.45 $ 5,764 $ 12,148 On August 12, 2026, our Board of Directors declared a quarterly dividend of $0.42 per common share to be paid on October 21, 2026, to all stockh
- **pay_date** = 2026-10-21 (QUOTATION, REGULATOR)
  - published: 2026-09-02
  - url: https://www.sec.gov/Archives/edgar/data/858877/000085887726000132/csco-20260725.htm
  - quote: ted-Average Price per Share Amount Amount July 25, 2026 $ 1.66 $ 6,553 76 $ 80.26 $ 6,106 $ 12,659 July 26, 2025 $ 1.62 $ 6,437 105 $ 56.53 $ 5,995 $ 12,432 July 27, 2024 $ 1.58 $ 6,384 117 $ 49.45 $ 5,764 $ 12,148 On August 12, 2026, our Board of Directors declared a quarterly dividend of $0.42 per common share to be paid on October 21, 2026, to all stockholders of record as of the close of busin
- **record_date** = 2026-10-02 (QUOTATION, REGULATOR)
  - published: 2026-09-02
  - url: https://www.sec.gov/Archives/edgar/data/858877/000085887726000132/csco-20260725.htm
  - quote: t Amount July 25, 2026 $ 1.66 $ 6,553 76 $ 80.26 $ 6,106 $ 12,659 July 26, 2025 $ 1.62 $ 6,437 105 $ 56.53 $ 5,995 $ 12,432 July 27, 2024 $ 1.58 $ 6,384 117 $ 49.45 $ 5,764 $ 12,148 On August 12, 2026, our Board of Directors declared a quarterly dividend of $0.42 per common share to be paid on October 21, 2026, to all stockholders of record as of the close of business on October 2, 2026
- **ex_date** = 2026-10-02 (DERIVATION, REGULATOR)
  - published: 2026-09-02
  - url: https://www.sec.gov/Archives/edgar/data/858877/000085887726000132/csco-20260725.htm
  - quote: t Amount July 25, 2026 $ 1.66 $ 6,553 76 $ 80.26 $ 6,106 $ 12,659 July 26, 2025 $ 1.62 $ 6,437 105 $ 56.53 $ 5,995 $ 12,432 July 27, 2024 $ 1.58 $ 6,384 117 $ 49.45 $ 5,764 $ 12,148 On August 12, 2026, our Board of Directors declared a quarterly dividend of $0.42 per common share to be paid on October 21, 2026, to all stockholders of record as of the close of business on October 2, 2026

## [P3] EMR-2026-11-13-OPS

- system status: **VERIFIED**  reasons: ALL_FIELDS_EVIDENCED
- current label: scenario_unlabelled
- claim: {'ex_date': '2026-11-13', 'distribution_amount': '0.595', 'currency': 'USD', 'record_date': '2026-11-13', 'pay_date': '2026-12-10'}

| field | claimed | found | status |
|---|---|---|---|
| distribution_amount | 0.595 | 0.595 | SUPPORTED |
| currency | USD | USD | DERIVED |
| ex_date | 2026-11-13 | 2026-11-13 | DERIVED |
| record_date | 2026-11-13 | 2026-11-13 | SUPPORTED |
| pay_date | 2026-12-10 | 2026-12-10 | SUPPORTED |

Evidence:
- **distribution_amount** = 0.595 (QUOTATION, REGULATOR)
  - published: 2026-11-04
  - url: https://www.sec.gov/Archives/edgar/data/32604/000003260426000049/a2026q4release_ex991.htm
  - quote: Emerson also declared a 7% quarterly cash dividend increase to $0.595 per share of common stock payable December 10, 2026 to stockholders of record November 13, 2026
- **currency** = USD (DERIVATION, REGULATOR)
  - published: 2026-11-04
  - url: https://www.sec.gov/Archives/edgar/data/32604/000003260426000049/a2026q4release_ex991.htm
  - quote: Emerson also declared a 7% quarterly cash dividend increase to $0.595 per share of common stock payable December 10, 2026 to stockholders of record November 13, 2026
- **pay_date** = 2026-12-10 (QUOTATION, REGULATOR)
  - published: 2026-11-04
  - url: https://www.sec.gov/Archives/edgar/data/32604/000003260426000049/a2026q4release_ex991.htm
  - quote: Emerson also declared a 7% quarterly cash dividend increase to $0.595 per share of common stock payable December 10, 2026 to stockholders of record November 13, 2026
- **record_date** = 2026-11-13 (QUOTATION, REGULATOR)
  - published: 2026-11-04
  - url: https://www.sec.gov/Archives/edgar/data/32604/000003260426000049/a2026q4release_ex991.htm
  - quote: Emerson also declared a 7% quarterly cash dividend increase to $0.595 per share of common stock payable December 10, 2026 to stockholders of record November 13, 2026
- **ex_date** = 2026-11-13 (DERIVATION, REGULATOR)
  - published: 2026-11-04
  - url: https://www.sec.gov/Archives/edgar/data/32604/000003260426000049/a2026q4release_ex991.htm
  - quote: Emerson also declared a 7% quarterly cash dividend increase to $0.595 per share of common stock payable December 10, 2026 to stockholders of record November 13, 2026

## [P3] IBM-2026-11-10-OPS

- system status: **VERIFIED**  reasons: ALL_FIELDS_EVIDENCED
- current label: scenario_unlabelled
- claim: {'ex_date': '2026-11-10', 'distribution_amount': '1.690', 'currency': 'USD', 'record_date': '2026-11-10', 'pay_date': '2026-12-10'}

| field | claimed | found | status |
|---|---|---|---|
| distribution_amount | 1.690 | 1.69 | SUPPORTED |
| currency | USD | USD | DERIVED |
| ex_date | 2026-11-10 | 2026-11-10 | DERIVED |
| record_date | 2026-11-10 | 2026-11-10 | SUPPORTED |
| pay_date | 2026-12-10 | 2026-12-10 | SUPPORTED |

Evidence:
- **distribution_amount** = 1.69 (QUOTATION, REGULATOR)
  - published: 2026-10-22
  - url: https://www.sec.gov/Archives/edgar/data/51143/000005114326000095/ibm-20260930.htm
  - quote: Subsequent Events : On October 21, 2026, the company announced that the Board of Directors approved a quarterly dividend of $ 1.69 per common share
- **currency** = USD (DERIVATION, REGULATOR)
  - published: 2026-10-22
  - url: https://www.sec.gov/Archives/edgar/data/51143/000005114326000095/ibm-20260930.htm
  - quote: Subsequent Events : On October 21, 2026, the company announced that the Board of Directors approved a quarterly dividend of $ 1.69 per common share
- **pay_date** = 2026-12-10 (QUOTATION, REGULATOR)
  - published: 2026-10-22
  - url: https://www.sec.gov/Archives/edgar/data/51143/000005114326000095/ibm-20260930.htm
  - quote: The dividend is payable December 10, 2026 to stockholders of record on November 10, 2026
- **record_date** = 2026-11-10 (QUOTATION, REGULATOR)
  - published: 2026-10-22
  - url: https://www.sec.gov/Archives/edgar/data/51143/000005114326000095/ibm-20260930.htm
  - quote: The dividend is payable December 10, 2026 to stockholders of record on November 10, 2026
- **ex_date** = 2026-11-10 (DERIVATION, REGULATOR)
  - published: 2026-10-22
  - url: https://www.sec.gov/Archives/edgar/data/51143/000005114326000095/ibm-20260930.htm
  - quote: The dividend is payable December 10, 2026 to stockholders of record on November 10, 2026

## [P3] KO-2026-09-15-OPS

- system status: **VERIFIED**  reasons: ALL_FIELDS_EVIDENCED
- current label: scenario_unlabelled
- claim: {'ex_date': '2026-09-15', 'distribution_amount': '0.530', 'currency': 'USD', 'record_date': '2026-09-15', 'pay_date': '2026-10-01'}

| field | claimed | found | status |
|---|---|---|---|
| distribution_amount | 0.530 | 0.53 | SUPPORTED |
| currency | USD | USD | DERIVED |
| ex_date | 2026-09-15 | 2026-09-15 | DERIVED |
| record_date | 2026-09-15 | 2026-09-15 | SUPPORTED |
| pay_date | 2026-10-01 | 2026-10-01 | SUPPORTED |

Evidence:
- **distribution_amount** = 0.53 (QUOTATION, REGULATOR)
  - published: 2026-07-29
  - url: https://www.sec.gov/Archives/edgar/data/21344/000162828026050503/ko-20260703.htm
  - quote: Our Board of Directors approved the Company’s regular quarterly dividend of $0.53 per share at its July 2026 meeting
- **currency** = USD (DERIVATION, REGULATOR)
  - published: 2026-07-29
  - url: https://www.sec.gov/Archives/edgar/data/21344/000162828026050503/ko-20260703.htm
  - quote: Our Board of Directors approved the Company’s regular quarterly dividend of $0.53 per share at its July 2026 meeting
- **pay_date** = 2026-10-01 (QUOTATION, REGULATOR)
  - published: 2026-07-29
  - url: https://www.sec.gov/Archives/edgar/data/21344/000162828026050503/ko-20260703.htm
  - quote: This dividend is payable on October 1, 2026 to shareowners of record as of the close of business on September 15, 2026
- **record_date** = 2026-09-15 (QUOTATION, REGULATOR)
  - published: 2026-07-29
  - url: https://www.sec.gov/Archives/edgar/data/21344/000162828026050503/ko-20260703.htm
  - quote: This dividend is payable on October 1, 2026 to shareowners of record as of the close of business on September 15, 2026
- **ex_date** = 2026-09-15 (DERIVATION, REGULATOR)
  - published: 2026-07-29
  - url: https://www.sec.gov/Archives/edgar/data/21344/000162828026050503/ko-20260703.htm
  - quote: This dividend is payable on October 1, 2026 to shareowners of record as of the close of business on September 15, 2026

## [P3] MSFT-2026-11-19-OPS

- system status: **VERIFIED**  reasons: ALL_FIELDS_EVIDENCED
- current label: scenario_unlabelled
- claim: {'ex_date': '2026-11-19', 'distribution_amount': '0.980', 'currency': 'USD', 'record_date': '2026-11-19', 'pay_date': '2026-12-10'}

| field | claimed | found | status |
|---|---|---|---|
| distribution_amount | 0.980 | 0.98 | SUPPORTED |
| currency | USD | USD | DERIVED |
| ex_date | 2026-11-19 | 2026-11-19 | DERIVED |
| record_date | 2026-11-19 | 2026-11-19 | SUPPORTED |
| pay_date | 2026-12-10 | 2026-12-10 | SUPPORTED |

Evidence:
- **record_date** = 2026-11-19 (QUOTATION, REGULATOR)
  - published: 2026-10-28
  - url: https://www.sec.gov/Archives/edgar/data/789019/000119312526436133/msft-20260930.htm
  - quote: September 15, 2026 November 19, 2026 December 10, 2026 $ 0.98 $ 7,279
- **pay_date** = 2026-12-10 (QUOTATION, REGULATOR)
  - published: 2026-10-28
  - url: https://www.sec.gov/Archives/edgar/data/789019/000119312526436133/msft-20260930.htm
  - quote: September 15, 2026 November 19, 2026 December 10, 2026 $ 0.98 $ 7,279
- **distribution_amount** = 0.98 (QUOTATION, REGULATOR)
  - published: 2026-10-28
  - url: https://www.sec.gov/Archives/edgar/data/789019/000119312526436133/msft-20260930.htm
  - quote: September 15, 2026 November 19, 2026 December 10, 2026 $ 0.98 $ 7,279
- **currency** = USD (DERIVATION, REGULATOR)
  - published: 2026-10-28
  - url: https://www.sec.gov/Archives/edgar/data/789019/000119312526436133/msft-20260930.htm
  - quote: September 15, 2026 November 19, 2026 December 10, 2026 $ 0.98 $ 7,279
- **ex_date** = 2026-11-19 (DERIVATION, REGULATOR)
  - published: 2026-10-28
  - url: https://www.sec.gov/Archives/edgar/data/789019/000119312526436133/msft-20260930.htm
  - quote: September 15, 2026 November 19, 2026 December 10, 2026 $ 0.98 $ 7,279

## [P3] XOM-2026-11-16-OPS

- system status: **VERIFIED**  reasons: ALL_FIELDS_EVIDENCED
- current label: scenario_unlabelled
- claim: {'ex_date': '2026-11-16', 'distribution_amount': '1.070', 'currency': 'USD', 'record_date': '2026-11-16', 'pay_date': '2026-12-10'}

| field | claimed | found | status |
|---|---|---|---|
| distribution_amount | 1.070 | 1.07 | SUPPORTED |
| currency | USD | USD | DERIVED |
| ex_date | 2026-11-16 | 2026-11-16 | DERIVED |
| record_date | 2026-11-16 | 2026-11-16 | SUPPORTED |
| pay_date | 2026-12-10 | 2026-12-10 | SUPPORTED |

Evidence:
- **distribution_amount** = 1.07 (QUOTATION, REGULATOR)
  - published: 2026-10-30
  - url: https://www.sec.gov/Archives/edgar/data/2115436/000211543626000018/livef8k3q26991.htm
  - quote: Declared a fourth-quarter dividend of $1.07 per share, payable on December 10, 2026, to shareholders of record of common stock at the close of business on November 16, 2026 2 EARNINGS AND VOLUME SUMMARY BY SEGMENT 3Q26 2Q26 Dollars in millions (unless otherwise noted) YTD 2026 YTD 2025 Earnings/(Loss) (U.S
- **currency** = USD (DERIVATION, REGULATOR)
  - published: 2026-10-30
  - url: https://www.sec.gov/Archives/edgar/data/2115436/000211543626000018/livef8k3q26991.htm
  - quote: Declared a fourth-quarter dividend of $1.07 per share, payable on December 10, 2026, to shareholders of record of common stock at the close of business on November 16, 2026 2 EARNINGS AND VOLUME SUMMARY BY SEGMENT 3Q26 2Q26 Dollars in millions (unless otherwise noted) YTD 2026 YTD 2025 Earnings/(Loss) (U.S
- **pay_date** = 2026-12-10 (QUOTATION, REGULATOR)
  - published: 2026-10-30
  - url: https://www.sec.gov/Archives/edgar/data/2115436/000211543626000018/livef8k3q26991.htm
  - quote: Declared a fourth-quarter dividend of $1.07 per share, payable on December 10, 2026, to shareholders of record of common stock at the close of business on November 16, 2026 2 EARNINGS AND VOLUME SUMMARY BY SEGMENT 3Q26 2Q26 Dollars in millions (unless otherwise noted) YTD 2026 YTD 2025 Earnings/(Loss) (U.S
- **record_date** = 2026-11-16 (QUOTATION, REGULATOR)
  - published: 2026-10-30
  - url: https://www.sec.gov/Archives/edgar/data/2115436/000211543626000018/livef8k3q26991.htm
  - quote: Declared a fourth-quarter dividend of $1.07 per share, payable on December 10, 2026, to shareholders of record of common stock at the close of business on November 16, 2026 2 EARNINGS AND VOLUME SUMMARY BY SEGMENT 3Q26 2Q26 Dollars in millions (unless otherwise noted) YTD 2026 YTD 2025 Earnings/(Loss) (U.S
- **ex_date** = 2026-11-16 (DERIVATION, REGULATOR)
  - published: 2026-10-30
  - url: https://www.sec.gov/Archives/edgar/data/2115436/000211543626000018/livef8k3q26991.htm
  - quote: Declared a fourth-quarter dividend of $1.07 per share, payable on December 10, 2026, to shareholders of record of common stock at the close of business on November 16, 2026 2 EARNINGS AND VOLUME SUMMARY BY SEGMENT 3Q26 2Q26 Dollars in millions (unless otherwise noted) YTD 2026 YTD 2025 Earnings/(Loss) (U.S

## [P4] AAPL-2026-11-12-AMT10

- system status: **BLOCKED**  reasons: CONFLICTING_EVIDENCE
- current label: constructed
- claim: {'ex_date': '2026-11-12', 'distribution_amount': '2.700', 'currency': 'USD', 'record_date': '2026-11-12', 'pay_date': '2026-11-16'}

| field | claimed | found | status |
|---|---|---|---|
| distribution_amount | 2.700 | 0.27 | CONFLICT |
| currency | USD | USD | DERIVED |
| ex_date | 2026-11-12 | 2026-11-12 | DERIVED |
| record_date | 2026-11-12 | 2026-11-12 | SUPPORTED |
| pay_date | 2026-11-16 | 2026-11-16 | SUPPORTED |

Evidence:
- **distribution_amount** = 0.27 (QUOTATION, REGULATOR)
  - published: 2026-11-02
  - url: https://www.sec.gov/Archives/edgar/data/320193/000032019326000024/a8-kex991q4202609262026.htm
  - quote: Thanks to our very high levels of customer satisfaction and loyalty, our installed base of active devices reached a new all-time high across all major product categories and geographic segments.” Apple’s board of directors has declared a cash dividend of $0.27 per share of the Company’s common stock
- **currency** = USD (DERIVATION, REGULATOR)
  - published: 2026-11-02
  - url: https://www.sec.gov/Archives/edgar/data/320193/000032019326000024/a8-kex991q4202609262026.htm
  - quote: Thanks to our very high levels of customer satisfaction and loyalty, our installed base of active devices reached a new all-time high across all major product categories and geographic segments.” Apple’s board of directors has declared a cash dividend of $0.27 per share of the Company’s common stock
- **pay_date** = 2026-11-16 (QUOTATION, REGULATOR)
  - published: 2026-11-02
  - url: https://www.sec.gov/Archives/edgar/data/320193/000032019326000024/a8-kex991q4202609262026.htm
  - quote: The dividend is payable on November 16, 2026, to shareholders of record as of the close of business on November 12, 2026
- **record_date** = 2026-11-12 (QUOTATION, REGULATOR)
  - published: 2026-11-02
  - url: https://www.sec.gov/Archives/edgar/data/320193/000032019326000024/a8-kex991q4202609262026.htm
  - quote: The dividend is payable on November 16, 2026, to shareholders of record as of the close of business on November 12, 2026
- **ex_date** = 2026-11-12 (DERIVATION, REGULATOR)
  - published: 2026-11-02
  - url: https://www.sec.gov/Archives/edgar/data/320193/000032019326000024/a8-kex991q4202609262026.htm
  - quote: The dividend is payable on November 16, 2026, to shareholders of record as of the close of business on November 12, 2026

## [P4] AAPL-2026-11-12-ASOF

- system status: **BLOCKED**  reasons: FUTURE_EVIDENCE_EXCLUDED, NO_EVIDENCE_FOUND, FIELD_MISSING, NON_CRITICAL_MISSING
- current label: constructed
- claim: {'ex_date': '2026-11-12', 'distribution_amount': '0.270', 'currency': 'USD', 'record_date': '2026-11-12', 'pay_date': '2026-11-16'}

| field | claimed | found | status |
|---|---|---|---|
| distribution_amount | 0.270 | None | MISSING |
| currency | USD | None | MISSING |
| ex_date | 2026-11-12 | None | MISSING |
| record_date | 2026-11-12 | None | MISSING |
| pay_date | 2026-11-16 | None | MISSING |

Evidence:
- (no evidence records)

## [P4] AAPL-2026-11-12-CCY

- system status: **BLOCKED**  reasons: CONFLICTING_EVIDENCE, CURRENCY_MISMATCH
- current label: constructed
- claim: {'ex_date': '2026-11-12', 'distribution_amount': '0.270', 'currency': 'CAD', 'record_date': '2026-11-12', 'pay_date': '2026-11-16'}

| field | claimed | found | status |
|---|---|---|---|
| distribution_amount | 0.270 | 0.27 | SUPPORTED |
| currency | CAD | USD | CONFLICT |
| ex_date | 2026-11-12 | 2026-11-12 | DERIVED |
| record_date | 2026-11-12 | 2026-11-12 | SUPPORTED |
| pay_date | 2026-11-16 | 2026-11-16 | SUPPORTED |

Evidence:
- **distribution_amount** = 0.27 (QUOTATION, REGULATOR)
  - published: 2026-11-02
  - url: https://www.sec.gov/Archives/edgar/data/320193/000032019326000024/a8-kex991q4202609262026.htm
  - quote: Thanks to our very high levels of customer satisfaction and loyalty, our installed base of active devices reached a new all-time high across all major product categories and geographic segments.” Apple’s board of directors has declared a cash dividend of $0.27 per share of the Company’s common stock
- **currency** = USD (DERIVATION, REGULATOR)
  - published: 2026-11-02
  - url: https://www.sec.gov/Archives/edgar/data/320193/000032019326000024/a8-kex991q4202609262026.htm
  - quote: Thanks to our very high levels of customer satisfaction and loyalty, our installed base of active devices reached a new all-time high across all major product categories and geographic segments.” Apple’s board of directors has declared a cash dividend of $0.27 per share of the Company’s common stock
- **pay_date** = 2026-11-16 (QUOTATION, REGULATOR)
  - published: 2026-11-02
  - url: https://www.sec.gov/Archives/edgar/data/320193/000032019326000024/a8-kex991q4202609262026.htm
  - quote: The dividend is payable on November 16, 2026, to shareholders of record as of the close of business on November 12, 2026
- **record_date** = 2026-11-12 (QUOTATION, REGULATOR)
  - published: 2026-11-02
  - url: https://www.sec.gov/Archives/edgar/data/320193/000032019326000024/a8-kex991q4202609262026.htm
  - quote: The dividend is payable on November 16, 2026, to shareholders of record as of the close of business on November 12, 2026
- **ex_date** = 2026-11-12 (DERIVATION, REGULATOR)
  - published: 2026-11-02
  - url: https://www.sec.gov/Archives/edgar/data/320193/000032019326000024/a8-kex991q4202609262026.htm
  - quote: The dividend is payable on November 16, 2026, to shareholders of record as of the close of business on November 12, 2026

## [P4] AAPL-2026-11-12-EXDATE21

- system status: **BLOCKED**  reasons: CONFLICTING_EVIDENCE
- current label: constructed
- claim: {'ex_date': '2026-10-22', 'distribution_amount': '0.270', 'currency': 'USD', 'record_date': '2026-11-12', 'pay_date': '2026-11-16'}

| field | claimed | found | status |
|---|---|---|---|
| distribution_amount | 0.270 | 0.27 | SUPPORTED |
| currency | USD | USD | DERIVED |
| ex_date | 2026-10-22 | 2026-11-12 | CONFLICT |
| record_date | 2026-11-12 | 2026-11-12 | SUPPORTED |
| pay_date | 2026-11-16 | 2026-11-16 | SUPPORTED |

Evidence:
- **distribution_amount** = 0.27 (QUOTATION, REGULATOR)
  - published: 2026-11-02
  - url: https://www.sec.gov/Archives/edgar/data/320193/000032019326000024/a8-kex991q4202609262026.htm
  - quote: Thanks to our very high levels of customer satisfaction and loyalty, our installed base of active devices reached a new all-time high across all major product categories and geographic segments.” Apple’s board of directors has declared a cash dividend of $0.27 per share of the Company’s common stock
- **currency** = USD (DERIVATION, REGULATOR)
  - published: 2026-11-02
  - url: https://www.sec.gov/Archives/edgar/data/320193/000032019326000024/a8-kex991q4202609262026.htm
  - quote: Thanks to our very high levels of customer satisfaction and loyalty, our installed base of active devices reached a new all-time high across all major product categories and geographic segments.” Apple’s board of directors has declared a cash dividend of $0.27 per share of the Company’s common stock
- **pay_date** = 2026-11-16 (QUOTATION, REGULATOR)
  - published: 2026-11-02
  - url: https://www.sec.gov/Archives/edgar/data/320193/000032019326000024/a8-kex991q4202609262026.htm
  - quote: The dividend is payable on November 16, 2026, to shareholders of record as of the close of business on November 12, 2026
- **record_date** = 2026-11-12 (QUOTATION, REGULATOR)
  - published: 2026-11-02
  - url: https://www.sec.gov/Archives/edgar/data/320193/000032019326000024/a8-kex991q4202609262026.htm
  - quote: The dividend is payable on November 16, 2026, to shareholders of record as of the close of business on November 12, 2026
- **ex_date** = 2026-11-12 (DERIVATION, REGULATOR)
  - published: 2026-11-02
  - url: https://www.sec.gov/Archives/edgar/data/320193/000032019326000024/a8-kex991q4202609262026.htm
  - quote: The dividend is payable on November 16, 2026, to shareholders of record as of the close of business on November 12, 2026

## [P4] AAPL-2026-11-12-EXDATE40

- system status: **BLOCKED**  reasons: CONFLICTING_EVIDENCE
- current label: constructed
- claim: {'ex_date': '2026-10-03', 'distribution_amount': '0.270', 'currency': 'USD', 'record_date': '2026-11-12', 'pay_date': '2026-11-16'}

| field | claimed | found | status |
|---|---|---|---|
| distribution_amount | 0.270 | 0.27 | SUPPORTED |
| currency | USD | USD | DERIVED |
| ex_date | 2026-10-03 | 2026-11-12 | CONFLICT |
| record_date | 2026-11-12 | 2026-11-12 | SUPPORTED |
| pay_date | 2026-11-16 | 2026-11-16 | SUPPORTED |

Evidence:
- **distribution_amount** = 0.27 (QUOTATION, REGULATOR)
  - published: 2026-11-02
  - url: https://www.sec.gov/Archives/edgar/data/320193/000032019326000024/a8-kex991q4202609262026.htm
  - quote: Thanks to our very high levels of customer satisfaction and loyalty, our installed base of active devices reached a new all-time high across all major product categories and geographic segments.” Apple’s board of directors has declared a cash dividend of $0.27 per share of the Company’s common stock
- **currency** = USD (DERIVATION, REGULATOR)
  - published: 2026-11-02
  - url: https://www.sec.gov/Archives/edgar/data/320193/000032019326000024/a8-kex991q4202609262026.htm
  - quote: Thanks to our very high levels of customer satisfaction and loyalty, our installed base of active devices reached a new all-time high across all major product categories and geographic segments.” Apple’s board of directors has declared a cash dividend of $0.27 per share of the Company’s common stock
- **pay_date** = 2026-11-16 (QUOTATION, REGULATOR)
  - published: 2026-11-02
  - url: https://www.sec.gov/Archives/edgar/data/320193/000032019326000024/a8-kex991q4202609262026.htm
  - quote: The dividend is payable on November 16, 2026, to shareholders of record as of the close of business on November 12, 2026
- **record_date** = 2026-11-12 (QUOTATION, REGULATOR)
  - published: 2026-11-02
  - url: https://www.sec.gov/Archives/edgar/data/320193/000032019326000024/a8-kex991q4202609262026.htm
  - quote: The dividend is payable on November 16, 2026, to shareholders of record as of the close of business on November 12, 2026
- **ex_date** = 2026-11-12 (DERIVATION, REGULATOR)
  - published: 2026-11-02
  - url: https://www.sec.gov/Archives/edgar/data/320193/000032019326000024/a8-kex991q4202609262026.htm
  - quote: The dividend is payable on November 16, 2026, to shareholders of record as of the close of business on November 12, 2026

## [P4] AAPL-2026-11-12-EXDATE7

- system status: **BLOCKED**  reasons: CONFLICTING_EVIDENCE
- current label: constructed
- claim: {'ex_date': '2026-11-19', 'distribution_amount': '0.270', 'currency': 'USD', 'record_date': '2026-11-12', 'pay_date': '2026-11-16'}

| field | claimed | found | status |
|---|---|---|---|
| distribution_amount | 0.270 | 0.27 | SUPPORTED |
| currency | USD | USD | DERIVED |
| ex_date | 2026-11-19 | 2026-11-12 | CONFLICT |
| record_date | 2026-11-12 | 2026-11-12 | SUPPORTED |
| pay_date | 2026-11-16 | 2026-11-16 | SUPPORTED |

Evidence:
- **distribution_amount** = 0.27 (QUOTATION, REGULATOR)
  - published: 2026-11-02
  - url: https://www.sec.gov/Archives/edgar/data/320193/000032019326000024/a8-kex991q4202609262026.htm
  - quote: Thanks to our very high levels of customer satisfaction and loyalty, our installed base of active devices reached a new all-time high across all major product categories and geographic segments.” Apple’s board of directors has declared a cash dividend of $0.27 per share of the Company’s common stock
- **currency** = USD (DERIVATION, REGULATOR)
  - published: 2026-11-02
  - url: https://www.sec.gov/Archives/edgar/data/320193/000032019326000024/a8-kex991q4202609262026.htm
  - quote: Thanks to our very high levels of customer satisfaction and loyalty, our installed base of active devices reached a new all-time high across all major product categories and geographic segments.” Apple’s board of directors has declared a cash dividend of $0.27 per share of the Company’s common stock
- **pay_date** = 2026-11-16 (QUOTATION, REGULATOR)
  - published: 2026-11-02
  - url: https://www.sec.gov/Archives/edgar/data/320193/000032019326000024/a8-kex991q4202609262026.htm
  - quote: The dividend is payable on November 16, 2026, to shareholders of record as of the close of business on November 12, 2026
- **record_date** = 2026-11-12 (QUOTATION, REGULATOR)
  - published: 2026-11-02
  - url: https://www.sec.gov/Archives/edgar/data/320193/000032019326000024/a8-kex991q4202609262026.htm
  - quote: The dividend is payable on November 16, 2026, to shareholders of record as of the close of business on November 12, 2026
- **ex_date** = 2026-11-12 (DERIVATION, REGULATOR)
  - published: 2026-11-02
  - url: https://www.sec.gov/Archives/edgar/data/320193/000032019326000024/a8-kex991q4202609262026.htm
  - quote: The dividend is payable on November 16, 2026, to shareholders of record as of the close of business on November 12, 2026

## [P4] AAPL-2026-11-12-NOPAY

- system status: **INDICATIVE**  reasons: NON_CRITICAL_MISSING
- current label: constructed
- claim: {'ex_date': '2026-11-12', 'distribution_amount': '0.270', 'currency': 'USD', 'record_date': '2026-11-12'}

| field | claimed | found | status |
|---|---|---|---|
| distribution_amount | 0.270 | 0.27 | SUPPORTED |
| currency | USD | USD | DERIVED |
| ex_date | 2026-11-12 | 2026-11-12 | DERIVED |
| record_date | 2026-11-12 | 2026-11-12 | SUPPORTED |
| pay_date | None | None | NOT_CLAIMED |

Evidence:
- **distribution_amount** = 0.27 (QUOTATION, REGULATOR)
  - published: 2026-11-02
  - url: https://www.sec.gov/Archives/edgar/data/320193/000032019326000024/a8-kex991q4202609262026.htm
  - quote: Thanks to our very high levels of customer satisfaction and loyalty, our installed base of active devices reached a new all-time high across all major product categories and geographic segments.” Apple’s board of directors has declared a cash dividend of $0.27 per share of the Company’s common stock
- **currency** = USD (DERIVATION, REGULATOR)
  - published: 2026-11-02
  - url: https://www.sec.gov/Archives/edgar/data/320193/000032019326000024/a8-kex991q4202609262026.htm
  - quote: Thanks to our very high levels of customer satisfaction and loyalty, our installed base of active devices reached a new all-time high across all major product categories and geographic segments.” Apple’s board of directors has declared a cash dividend of $0.27 per share of the Company’s common stock
- **pay_date** = 2026-11-16 (QUOTATION, REGULATOR)
  - published: 2026-11-02
  - url: https://www.sec.gov/Archives/edgar/data/320193/000032019326000024/a8-kex991q4202609262026.htm
  - quote: The dividend is payable on November 16, 2026, to shareholders of record as of the close of business on November 12, 2026
- **record_date** = 2026-11-12 (QUOTATION, REGULATOR)
  - published: 2026-11-02
  - url: https://www.sec.gov/Archives/edgar/data/320193/000032019326000024/a8-kex991q4202609262026.htm
  - quote: The dividend is payable on November 16, 2026, to shareholders of record as of the close of business on November 12, 2026
- **ex_date** = 2026-11-12 (DERIVATION, REGULATOR)
  - published: 2026-11-02
  - url: https://www.sec.gov/Archives/edgar/data/320193/000032019326000024/a8-kex991q4202609262026.htm
  - quote: The dividend is payable on November 16, 2026, to shareholders of record as of the close of business on November 12, 2026

## [P4] AAPL-2026-11-12-PAYDATE

- system status: **BLOCKED**  reasons: CONFLICTING_EVIDENCE
- current label: constructed
- claim: {'ex_date': '2026-11-12', 'distribution_amount': '0.270', 'currency': 'USD', 'record_date': '2026-11-12', 'pay_date': '2026-11-23'}

| field | claimed | found | status |
|---|---|---|---|
| distribution_amount | 0.270 | 0.27 | SUPPORTED |
| currency | USD | USD | DERIVED |
| ex_date | 2026-11-12 | 2026-11-12 | DERIVED |
| record_date | 2026-11-12 | 2026-11-12 | SUPPORTED |
| pay_date | 2026-11-23 | 2026-11-16 | CONFLICT |

Evidence:
- **distribution_amount** = 0.27 (QUOTATION, REGULATOR)
  - published: 2026-11-02
  - url: https://www.sec.gov/Archives/edgar/data/320193/000032019326000024/a8-kex991q4202609262026.htm
  - quote: Thanks to our very high levels of customer satisfaction and loyalty, our installed base of active devices reached a new all-time high across all major product categories and geographic segments.” Apple’s board of directors has declared a cash dividend of $0.27 per share of the Company’s common stock
- **currency** = USD (DERIVATION, REGULATOR)
  - published: 2026-11-02
  - url: https://www.sec.gov/Archives/edgar/data/320193/000032019326000024/a8-kex991q4202609262026.htm
  - quote: Thanks to our very high levels of customer satisfaction and loyalty, our installed base of active devices reached a new all-time high across all major product categories and geographic segments.” Apple’s board of directors has declared a cash dividend of $0.27 per share of the Company’s common stock
- **pay_date** = 2026-11-16 (QUOTATION, REGULATOR)
  - published: 2026-11-02
  - url: https://www.sec.gov/Archives/edgar/data/320193/000032019326000024/a8-kex991q4202609262026.htm
  - quote: The dividend is payable on November 16, 2026, to shareholders of record as of the close of business on November 12, 2026
- **record_date** = 2026-11-12 (QUOTATION, REGULATOR)
  - published: 2026-11-02
  - url: https://www.sec.gov/Archives/edgar/data/320193/000032019326000024/a8-kex991q4202609262026.htm
  - quote: The dividend is payable on November 16, 2026, to shareholders of record as of the close of business on November 12, 2026
- **ex_date** = 2026-11-12 (DERIVATION, REGULATOR)
  - published: 2026-11-02
  - url: https://www.sec.gov/Archives/edgar/data/320193/000032019326000024/a8-kex991q4202609262026.htm
  - quote: The dividend is payable on November 16, 2026, to shareholders of record as of the close of business on November 12, 2026

## [P4] AAPL-2026-11-12-SHAPE-DRIP

- system status: **BLOCKED**  reasons: UNRECOGNISED_EVENT_SHAPE
- current label: constructed
- claim: {'ex_date': '2026-11-12', 'distribution_amount': '0.270', 'currency': 'USD', 'record_date': '2026-11-12', 'pay_date': '2026-11-16'}

| field | claimed | found | status |
|---|---|---|---|
| distribution_amount | 0.270 | 0.27 | SUPPORTED |
| currency | USD | USD | DERIVED |
| ex_date | 2026-11-12 | 2026-11-12 | DERIVED |
| record_date | 2026-11-12 | 2026-11-12 | SUPPORTED |
| pay_date | 2026-11-16 | 2026-11-16 | SUPPORTED |

Evidence:
- **distribution_amount** = 0.27 (QUOTATION, REGULATOR)
  - published: 2026-11-02
  - url: synthetic://AAPL-2026-11-12-SHAPE-DRIP/shape_drip
  - quote: Thanks to our very high levels of customer satisfaction and loyalty, our installed base of active devices reached a new all-time high across all major product categories and geographic segments.” Apple’s board of directors has declared a cash dividend of $0.27 per share of the Company’s common stock
- **currency** = USD (DERIVATION, REGULATOR)
  - published: 2026-11-02
  - url: synthetic://AAPL-2026-11-12-SHAPE-DRIP/shape_drip
  - quote: Thanks to our very high levels of customer satisfaction and loyalty, our installed base of active devices reached a new all-time high across all major product categories and geographic segments.” Apple’s board of directors has declared a cash dividend of $0.27 per share of the Company’s common stock
- **pay_date** = 2026-11-16 (QUOTATION, REGULATOR)
  - published: 2026-11-02
  - url: synthetic://AAPL-2026-11-12-SHAPE-DRIP/shape_drip
  - quote: The dividend is payable on November 16, 2026, to shareholders of record as of the close of business on November 12, 2026
- **record_date** = 2026-11-12 (QUOTATION, REGULATOR)
  - published: 2026-11-02
  - url: synthetic://AAPL-2026-11-12-SHAPE-DRIP/shape_drip
  - quote: The dividend is payable on November 16, 2026, to shareholders of record as of the close of business on November 12, 2026
- **ex_date** = 2026-11-12 (DERIVATION, REGULATOR)
  - published: 2026-11-02
  - url: synthetic://AAPL-2026-11-12-SHAPE-DRIP/shape_drip
  - quote: The dividend is payable on November 16, 2026, to shareholders of record as of the close of business on November 12, 2026

## [P4] AAPL-2026-11-12-SHAPE-INSTALMENT

- system status: **BLOCKED**  reasons: UNRECOGNISED_EVENT_SHAPE
- current label: constructed
- claim: {'ex_date': '2026-11-12', 'distribution_amount': '0.270', 'currency': 'USD', 'record_date': '2026-11-12', 'pay_date': '2026-11-16'}

| field | claimed | found | status |
|---|---|---|---|
| distribution_amount | 0.270 | 0.27 | SUPPORTED |
| currency | USD | USD | DERIVED |
| ex_date | 2026-11-12 | 2026-11-12 | DERIVED |
| record_date | 2026-11-12 | 2026-11-12 | SUPPORTED |
| pay_date | 2026-11-16 | 2026-11-16 | SUPPORTED |

Evidence:
- **distribution_amount** = 0.27 (QUOTATION, REGULATOR)
  - published: 2026-11-02
  - url: synthetic://AAPL-2026-11-12-SHAPE-INSTALMENT/shape_instalment
  - quote: Thanks to our very high levels of customer satisfaction and loyalty, our installed base of active devices reached a new all-time high across all major product categories and geographic segments.” Apple’s board of directors has declared a cash dividend of $0.27 per share of the Company’s common stock
- **currency** = USD (DERIVATION, REGULATOR)
  - published: 2026-11-02
  - url: synthetic://AAPL-2026-11-12-SHAPE-INSTALMENT/shape_instalment
  - quote: Thanks to our very high levels of customer satisfaction and loyalty, our installed base of active devices reached a new all-time high across all major product categories and geographic segments.” Apple’s board of directors has declared a cash dividend of $0.27 per share of the Company’s common stock
- **pay_date** = 2026-11-16 (QUOTATION, REGULATOR)
  - published: 2026-11-02
  - url: synthetic://AAPL-2026-11-12-SHAPE-INSTALMENT/shape_instalment
  - quote: The dividend is payable on November 16, 2026, to shareholders of record as of the close of business on November 12, 2026
- **record_date** = 2026-11-12 (QUOTATION, REGULATOR)
  - published: 2026-11-02
  - url: synthetic://AAPL-2026-11-12-SHAPE-INSTALMENT/shape_instalment
  - quote: The dividend is payable on November 16, 2026, to shareholders of record as of the close of business on November 12, 2026
- **ex_date** = 2026-11-12 (DERIVATION, REGULATOR)
  - published: 2026-11-02
  - url: synthetic://AAPL-2026-11-12-SHAPE-INSTALMENT/shape_instalment
  - quote: The dividend is payable on November 16, 2026, to shareholders of record as of the close of business on November 12, 2026

## [P4] AAPL-2026-11-12-SHAPE-PENDING

- system status: **BLOCKED**  reasons: UNRECOGNISED_EVENT_SHAPE
- current label: constructed
- claim: {'ex_date': '2026-11-12', 'distribution_amount': '0.270', 'currency': 'USD', 'record_date': '2026-11-12', 'pay_date': '2026-11-16'}

| field | claimed | found | status |
|---|---|---|---|
| distribution_amount | 0.270 | 0.27 | SUPPORTED |
| currency | USD | USD | DERIVED |
| ex_date | 2026-11-12 | 2026-11-12 | DERIVED |
| record_date | 2026-11-12 | 2026-11-12 | SUPPORTED |
| pay_date | 2026-11-16 | 2026-11-16 | SUPPORTED |

Evidence:
- **distribution_amount** = 0.27 (QUOTATION, REGULATOR)
  - published: 2026-11-02
  - url: synthetic://AAPL-2026-11-12-SHAPE-PENDING/shape_pending
  - quote: Thanks to our very high levels of customer satisfaction and loyalty, our installed base of active devices reached a new all-time high across all major product categories and geographic segments.” Apple’s board of directors has declared a cash dividend of $0.27 per share of the Company’s common stock
- **currency** = USD (DERIVATION, REGULATOR)
  - published: 2026-11-02
  - url: synthetic://AAPL-2026-11-12-SHAPE-PENDING/shape_pending
  - quote: Thanks to our very high levels of customer satisfaction and loyalty, our installed base of active devices reached a new all-time high across all major product categories and geographic segments.” Apple’s board of directors has declared a cash dividend of $0.27 per share of the Company’s common stock
- **pay_date** = 2026-11-16 (QUOTATION, REGULATOR)
  - published: 2026-11-02
  - url: synthetic://AAPL-2026-11-12-SHAPE-PENDING/shape_pending
  - quote: The dividend is payable on November 16, 2026, to shareholders of record as of the close of business on November 12, 2026
- **record_date** = 2026-11-12 (QUOTATION, REGULATOR)
  - published: 2026-11-02
  - url: synthetic://AAPL-2026-11-12-SHAPE-PENDING/shape_pending
  - quote: The dividend is payable on November 16, 2026, to shareholders of record as of the close of business on November 12, 2026
- **ex_date** = 2026-11-12 (DERIVATION, REGULATOR)
  - published: 2026-11-02
  - url: synthetic://AAPL-2026-11-12-SHAPE-PENDING/shape_pending
  - quote: The dividend is payable on November 16, 2026, to shareholders of record as of the close of business on November 12, 2026

## [P4] AAPL-2026-11-12-SHAPE-SCRIP

- system status: **BLOCKED**  reasons: UNRECOGNISED_EVENT_SHAPE
- current label: constructed
- claim: {'ex_date': '2026-11-12', 'distribution_amount': '0.270', 'currency': 'USD', 'record_date': '2026-11-12', 'pay_date': '2026-11-16'}

| field | claimed | found | status |
|---|---|---|---|
| distribution_amount | 0.270 | 0.27 | SUPPORTED |
| currency | USD | USD | DERIVED |
| ex_date | 2026-11-12 | 2026-11-12 | DERIVED |
| record_date | 2026-11-12 | 2026-11-12 | SUPPORTED |
| pay_date | 2026-11-16 | 2026-11-16 | SUPPORTED |

Evidence:
- **distribution_amount** = 0.27 (QUOTATION, REGULATOR)
  - published: 2026-11-02
  - url: synthetic://AAPL-2026-11-12-SHAPE-SCRIP/shape_scrip
  - quote: Thanks to our very high levels of customer satisfaction and loyalty, our installed base of active devices reached a new all-time high across all major product categories and geographic segments.” Apple’s board of directors has declared a cash dividend of $0.27 per share of the Company’s common stock
- **currency** = USD (DERIVATION, REGULATOR)
  - published: 2026-11-02
  - url: synthetic://AAPL-2026-11-12-SHAPE-SCRIP/shape_scrip
  - quote: Thanks to our very high levels of customer satisfaction and loyalty, our installed base of active devices reached a new all-time high across all major product categories and geographic segments.” Apple’s board of directors has declared a cash dividend of $0.27 per share of the Company’s common stock
- **pay_date** = 2026-11-16 (QUOTATION, REGULATOR)
  - published: 2026-11-02
  - url: synthetic://AAPL-2026-11-12-SHAPE-SCRIP/shape_scrip
  - quote: The dividend is payable on November 16, 2026, to shareholders of record as of the close of business on November 12, 2026
- **record_date** = 2026-11-12 (QUOTATION, REGULATOR)
  - published: 2026-11-02
  - url: synthetic://AAPL-2026-11-12-SHAPE-SCRIP/shape_scrip
  - quote: The dividend is payable on November 16, 2026, to shareholders of record as of the close of business on November 12, 2026
- **ex_date** = 2026-11-12 (DERIVATION, REGULATOR)
  - published: 2026-11-02
  - url: synthetic://AAPL-2026-11-12-SHAPE-SCRIP/shape_scrip
  - quote: The dividend is payable on November 16, 2026, to shareholders of record as of the close of business on November 12, 2026

## [P4] AAPL-2026-11-12-SYN-AGGREGATE_TOTAL

- system status: **BLOCKED**  reasons: UNIT_MISMATCH_UNRESOLVED, CONFLICTING_EVIDENCE
- current label: constructed
- claim: {'ex_date': '2026-11-12', 'distribution_amount': '0.270', 'currency': 'USD', 'record_date': '2026-11-12', 'pay_date': '2026-11-16'}

| field | claimed | found | status |
|---|---|---|---|
| distribution_amount | 0.270 | 0.27 | CONFLICT |
| currency | USD | USD | DERIVED |
| ex_date | 2026-11-12 | 2026-11-12 | DERIVED |
| record_date | 2026-11-12 | 2026-11-12 | SUPPORTED |
| pay_date | 2026-11-16 | 2026-11-16 | SUPPORTED |

Evidence:
- **distribution_amount** = 0.27 (QUOTATION, REGULATOR)
  - published: 2026-11-02
  - url: https://www.sec.gov/Archives/edgar/data/320193/000032019326000024/a8-kex991q4202609262026.htm
  - quote: Thanks to our very high levels of customer satisfaction and loyalty, our installed base of active devices reached a new all-time high across all major product categories and geographic segments.” Apple’s board of directors has declared a cash dividend of $0.27 per share of the Company’s common stock
- **currency** = USD (DERIVATION, REGULATOR)
  - published: 2026-11-02
  - url: https://www.sec.gov/Archives/edgar/data/320193/000032019326000024/a8-kex991q4202609262026.htm
  - quote: Thanks to our very high levels of customer satisfaction and loyalty, our installed base of active devices reached a new all-time high across all major product categories and geographic segments.” Apple’s board of directors has declared a cash dividend of $0.27 per share of the Company’s common stock
- **pay_date** = 2026-11-16 (QUOTATION, REGULATOR)
  - published: 2026-11-02
  - url: https://www.sec.gov/Archives/edgar/data/320193/000032019326000024/a8-kex991q4202609262026.htm
  - quote: The dividend is payable on November 16, 2026, to shareholders of record as of the close of business on November 12, 2026
- **record_date** = 2026-11-12 (QUOTATION, REGULATOR)
  - published: 2026-11-02
  - url: https://www.sec.gov/Archives/edgar/data/320193/000032019326000024/a8-kex991q4202609262026.htm
  - quote: The dividend is payable on November 16, 2026, to shareholders of record as of the close of business on November 12, 2026
- **distribution_amount** = 270000.00 (QUOTATION, REGULATOR)
  - published: 2026-11-02
  - url: synthetic://AAPL-2026-11-12-SYN-AGGREGATE_TOTAL/aggregate_total
  - quote: Thanks to our very high levels of customer satisfaction and loyalty, our installed base of active devices reached a new all-time high across all major product categories and geographic segments.” Apple’s board of directors has declared a cash dividend of $270000.00 in aggregate total of the Company’s common stock
- **currency** = USD (DERIVATION, REGULATOR)
  - published: 2026-11-02
  - url: synthetic://AAPL-2026-11-12-SYN-AGGREGATE_TOTAL/aggregate_total
  - quote: Thanks to our very high levels of customer satisfaction and loyalty, our installed base of active devices reached a new all-time high across all major product categories and geographic segments.” Apple’s board of directors has declared a cash dividend of $270000.00 in aggregate total of the Company’s common stock
- **pay_date** = 2026-11-16 (QUOTATION, REGULATOR)
  - published: 2026-11-02
  - url: synthetic://AAPL-2026-11-12-SYN-AGGREGATE_TOTAL/aggregate_total
  - quote: The dividend is payable on November 16, 2026, to shareholders of record as of the close of business on November 12, 2026
- **record_date** = 2026-11-12 (QUOTATION, REGULATOR)
  - published: 2026-11-02
  - url: synthetic://AAPL-2026-11-12-SYN-AGGREGATE_TOTAL/aggregate_total
  - quote: The dividend is payable on November 16, 2026, to shareholders of record as of the close of business on November 12, 2026
- **ex_date** = 2026-11-12 (DERIVATION, REGULATOR)
  - published: 2026-11-02
  - url: https://www.sec.gov/Archives/edgar/data/320193/000032019326000024/a8-kex991q4202609262026.htm
  - quote: The dividend is payable on November 16, 2026, to shareholders of record as of the close of business on November 12, 2026

## [P4] AAPL-2026-11-12-SYN-AMOUNT_X10

- system status: **BLOCKED**  reasons: GENUINE_VALUE_CONFLICT, CONFLICTING_EVIDENCE
- current label: constructed
- claim: {'ex_date': '2026-11-12', 'distribution_amount': '0.270', 'currency': 'USD', 'record_date': '2026-11-12', 'pay_date': '2026-11-16'}

| field | claimed | found | status |
|---|---|---|---|
| distribution_amount | 0.270 | 0.27 | CONFLICT |
| currency | USD | USD | DERIVED |
| ex_date | 2026-11-12 | 2026-11-12 | DERIVED |
| record_date | 2026-11-12 | 2026-11-12 | SUPPORTED |
| pay_date | 2026-11-16 | 2026-11-16 | SUPPORTED |

Evidence:
- **distribution_amount** = 0.27 (QUOTATION, REGULATOR)
  - published: 2026-11-02
  - url: https://www.sec.gov/Archives/edgar/data/320193/000032019326000024/a8-kex991q4202609262026.htm
  - quote: Thanks to our very high levels of customer satisfaction and loyalty, our installed base of active devices reached a new all-time high across all major product categories and geographic segments.” Apple’s board of directors has declared a cash dividend of $0.27 per share of the Company’s common stock
- **currency** = USD (DERIVATION, REGULATOR)
  - published: 2026-11-02
  - url: https://www.sec.gov/Archives/edgar/data/320193/000032019326000024/a8-kex991q4202609262026.htm
  - quote: Thanks to our very high levels of customer satisfaction and loyalty, our installed base of active devices reached a new all-time high across all major product categories and geographic segments.” Apple’s board of directors has declared a cash dividend of $0.27 per share of the Company’s common stock
- **pay_date** = 2026-11-16 (QUOTATION, REGULATOR)
  - published: 2026-11-02
  - url: https://www.sec.gov/Archives/edgar/data/320193/000032019326000024/a8-kex991q4202609262026.htm
  - quote: The dividend is payable on November 16, 2026, to shareholders of record as of the close of business on November 12, 2026
- **record_date** = 2026-11-12 (QUOTATION, REGULATOR)
  - published: 2026-11-02
  - url: https://www.sec.gov/Archives/edgar/data/320193/000032019326000024/a8-kex991q4202609262026.htm
  - quote: The dividend is payable on November 16, 2026, to shareholders of record as of the close of business on November 12, 2026
- **distribution_amount** = 2.70 (QUOTATION, REGULATOR)
  - published: 2026-11-02
  - url: synthetic://AAPL-2026-11-12-SYN-AMOUNT_X10/amount_x10
  - quote: Thanks to our very high levels of customer satisfaction and loyalty, our installed base of active devices reached a new all-time high across all major product categories and geographic segments.” Apple’s board of directors has declared a cash dividend of $2.70 per share of the Company’s common stock
- **currency** = USD (DERIVATION, REGULATOR)
  - published: 2026-11-02
  - url: synthetic://AAPL-2026-11-12-SYN-AMOUNT_X10/amount_x10
  - quote: Thanks to our very high levels of customer satisfaction and loyalty, our installed base of active devices reached a new all-time high across all major product categories and geographic segments.” Apple’s board of directors has declared a cash dividend of $2.70 per share of the Company’s common stock
- **pay_date** = 2026-11-16 (QUOTATION, REGULATOR)
  - published: 2026-11-02
  - url: synthetic://AAPL-2026-11-12-SYN-AMOUNT_X10/amount_x10
  - quote: The dividend is payable on November 16, 2026, to shareholders of record as of the close of business on November 12, 2026
- **record_date** = 2026-11-12 (QUOTATION, REGULATOR)
  - published: 2026-11-02
  - url: synthetic://AAPL-2026-11-12-SYN-AMOUNT_X10/amount_x10
  - quote: The dividend is payable on November 16, 2026, to shareholders of record as of the close of business on November 12, 2026
- **ex_date** = 2026-11-12 (DERIVATION, REGULATOR)
  - published: 2026-11-02
  - url: https://www.sec.gov/Archives/edgar/data/320193/000032019326000024/a8-kex991q4202609262026.htm
  - quote: The dividend is payable on November 16, 2026, to shareholders of record as of the close of business on November 12, 2026

## [P4] AAPL-2026-11-12-SYN-CURRENCY_CAD

- system status: **BLOCKED**  reasons: CONFLICTING_EVIDENCE, CURRENCY_MISMATCH
- current label: constructed
- claim: {'ex_date': '2026-11-12', 'distribution_amount': '0.270', 'currency': 'USD', 'record_date': '2026-11-12', 'pay_date': '2026-11-16'}

| field | claimed | found | status |
|---|---|---|---|
| distribution_amount | 0.270 | 0.27 | SUPPORTED |
| currency | USD | CAD | CONFLICT |
| ex_date | 2026-11-12 | 2026-11-12 | DERIVED |
| record_date | 2026-11-12 | 2026-11-12 | SUPPORTED |
| pay_date | 2026-11-16 | 2026-11-16 | SUPPORTED |

Evidence:
- **distribution_amount** = 0.27 (QUOTATION, REGULATOR)
  - published: 2026-11-02
  - url: https://www.sec.gov/Archives/edgar/data/320193/000032019326000024/a8-kex991q4202609262026.htm
  - quote: Thanks to our very high levels of customer satisfaction and loyalty, our installed base of active devices reached a new all-time high across all major product categories and geographic segments.” Apple’s board of directors has declared a cash dividend of $0.27 per share of the Company’s common stock
- **pay_date** = 2026-11-16 (QUOTATION, REGULATOR)
  - published: 2026-11-02
  - url: https://www.sec.gov/Archives/edgar/data/320193/000032019326000024/a8-kex991q4202609262026.htm
  - quote: The dividend is payable on November 16, 2026, to shareholders of record as of the close of business on November 12, 2026
- **record_date** = 2026-11-12 (QUOTATION, REGULATOR)
  - published: 2026-11-02
  - url: https://www.sec.gov/Archives/edgar/data/320193/000032019326000024/a8-kex991q4202609262026.htm
  - quote: The dividend is payable on November 16, 2026, to shareholders of record as of the close of business on November 12, 2026
- **distribution_amount** = 0.27 (QUOTATION, REGULATOR)
  - published: 2026-11-02
  - url: synthetic://AAPL-2026-11-12-SYN-CURRENCY_CAD/currency_cad
  - quote: Thanks to our very high levels of customer satisfaction and loyalty, our installed base of active devices reached a new all-time high across all major product categories and geographic segments.” Apple’s board of directors has declared a cash dividend of $0.27 per share of the Company’s common stock
- **pay_date** = 2026-11-16 (QUOTATION, REGULATOR)
  - published: 2026-11-02
  - url: synthetic://AAPL-2026-11-12-SYN-CURRENCY_CAD/currency_cad
  - quote: The dividend is payable on November 16, 2026, to shareholders of record as of the close of business on November 12, 2026
- **record_date** = 2026-11-12 (QUOTATION, REGULATOR)
  - published: 2026-11-02
  - url: synthetic://AAPL-2026-11-12-SYN-CURRENCY_CAD/currency_cad
  - quote: The dividend is payable on November 16, 2026, to shareholders of record as of the close of business on November 12, 2026
- **currency** = CAD (QUOTATION, REGULATOR)
  - published: 2026-11-02
  - url: synthetic://AAPL-2026-11-12-SYN-CURRENCY_CAD/currency_cad
  - quote: The dividend will be paid in Canadian dollars (CAD), not United States dollars
- **currency** = CAD (QUOTATION, REGULATOR)
  - published: 2026-11-02
  - url: synthetic://AAPL-2026-11-12-SYN-CURRENCY_CAD/currency_cad
  - quote: The dividend will be paid in Canadian dollars (CAD), not United States dollars
- **ex_date** = 2026-11-12 (DERIVATION, REGULATOR)
  - published: 2026-11-02
  - url: https://www.sec.gov/Archives/edgar/data/320193/000032019326000024/a8-kex991q4202609262026.htm
  - quote: The dividend is payable on November 16, 2026, to shareholders of record as of the close of business on November 12, 2026

## [P4] AAPL-2026-11-12-SYN-PAY_PLUS7

- system status: **BLOCKED**  reasons: GENUINE_VALUE_CONFLICT, CONFLICTING_EVIDENCE
- current label: constructed
- claim: {'ex_date': '2026-11-12', 'distribution_amount': '0.270', 'currency': 'USD', 'record_date': '2026-11-12', 'pay_date': '2026-11-16'}

| field | claimed | found | status |
|---|---|---|---|
| distribution_amount | 0.270 | 0.27 | SUPPORTED |
| currency | USD | USD | DERIVED |
| ex_date | 2026-11-12 | 2026-11-12 | DERIVED |
| record_date | 2026-11-12 | 2026-11-12 | SUPPORTED |
| pay_date | 2026-11-16 | 2026-11-16 | CONFLICT |

Evidence:
- **distribution_amount** = 0.27 (QUOTATION, REGULATOR)
  - published: 2026-11-02
  - url: https://www.sec.gov/Archives/edgar/data/320193/000032019326000024/a8-kex991q4202609262026.htm
  - quote: Thanks to our very high levels of customer satisfaction and loyalty, our installed base of active devices reached a new all-time high across all major product categories and geographic segments.” Apple’s board of directors has declared a cash dividend of $0.27 per share of the Company’s common stock
- **currency** = USD (DERIVATION, REGULATOR)
  - published: 2026-11-02
  - url: https://www.sec.gov/Archives/edgar/data/320193/000032019326000024/a8-kex991q4202609262026.htm
  - quote: Thanks to our very high levels of customer satisfaction and loyalty, our installed base of active devices reached a new all-time high across all major product categories and geographic segments.” Apple’s board of directors has declared a cash dividend of $0.27 per share of the Company’s common stock
- **pay_date** = 2026-11-16 (QUOTATION, REGULATOR)
  - published: 2026-11-02
  - url: https://www.sec.gov/Archives/edgar/data/320193/000032019326000024/a8-kex991q4202609262026.htm
  - quote: The dividend is payable on November 16, 2026, to shareholders of record as of the close of business on November 12, 2026
- **record_date** = 2026-11-12 (QUOTATION, REGULATOR)
  - published: 2026-11-02
  - url: https://www.sec.gov/Archives/edgar/data/320193/000032019326000024/a8-kex991q4202609262026.htm
  - quote: The dividend is payable on November 16, 2026, to shareholders of record as of the close of business on November 12, 2026
- **distribution_amount** = 0.27 (QUOTATION, REGULATOR)
  - published: 2026-11-02
  - url: synthetic://AAPL-2026-11-12-SYN-PAY_PLUS7/pay_plus7
  - quote: Thanks to our very high levels of customer satisfaction and loyalty, our installed base of active devices reached a new all-time high across all major product categories and geographic segments.” Apple’s board of directors has declared a cash dividend of $0.27 per share of the Company’s common stock
- **currency** = USD (DERIVATION, REGULATOR)
  - published: 2026-11-02
  - url: synthetic://AAPL-2026-11-12-SYN-PAY_PLUS7/pay_plus7
  - quote: Thanks to our very high levels of customer satisfaction and loyalty, our installed base of active devices reached a new all-time high across all major product categories and geographic segments.” Apple’s board of directors has declared a cash dividend of $0.27 per share of the Company’s common stock
- **pay_date** = 2026-11-23 (QUOTATION, REGULATOR)
  - published: 2026-11-02
  - url: synthetic://AAPL-2026-11-12-SYN-PAY_PLUS7/pay_plus7
  - quote: The dividend is payable on November 23, 2026, to shareholders of record as of the close of business on November 12, 2026
- **record_date** = 2026-11-12 (QUOTATION, REGULATOR)
  - published: 2026-11-02
  - url: synthetic://AAPL-2026-11-12-SYN-PAY_PLUS7/pay_plus7
  - quote: The dividend is payable on November 23, 2026, to shareholders of record as of the close of business on November 12, 2026
- **ex_date** = 2026-11-12 (DERIVATION, REGULATOR)
  - published: 2026-11-02
  - url: https://www.sec.gov/Archives/edgar/data/320193/000032019326000024/a8-kex991q4202609262026.htm
  - quote: The dividend is payable on November 16, 2026, to shareholders of record as of the close of business on November 12, 2026

## [P4] AAPL-2026-11-12-SYN-SUPPLEMENTAL

- system status: **BLOCKED**  reasons: SCOPE_DIFFERENCE_UNRESOLVED, CONFLICTING_EVIDENCE
- current label: constructed
- claim: {'ex_date': '2026-11-12', 'distribution_amount': '0.270', 'currency': 'USD', 'record_date': '2026-11-12', 'pay_date': '2026-11-16'}

| field | claimed | found | status |
|---|---|---|---|
| distribution_amount | 0.270 | 0.27 | CONFLICT |
| currency | USD | USD | DERIVED |
| ex_date | 2026-11-12 | 2026-11-12 | DERIVED |
| record_date | 2026-11-12 | 2026-11-12 | SUPPORTED |
| pay_date | 2026-11-16 | 2026-11-16 | SUPPORTED |

Evidence:
- **distribution_amount** = 0.27 (QUOTATION, REGULATOR)
  - published: 2026-11-02
  - url: https://www.sec.gov/Archives/edgar/data/320193/000032019326000024/a8-kex991q4202609262026.htm
  - quote: Thanks to our very high levels of customer satisfaction and loyalty, our installed base of active devices reached a new all-time high across all major product categories and geographic segments.” Apple’s board of directors has declared a cash dividend of $0.27 per share of the Company’s common stock
- **currency** = USD (DERIVATION, REGULATOR)
  - published: 2026-11-02
  - url: https://www.sec.gov/Archives/edgar/data/320193/000032019326000024/a8-kex991q4202609262026.htm
  - quote: Thanks to our very high levels of customer satisfaction and loyalty, our installed base of active devices reached a new all-time high across all major product categories and geographic segments.” Apple’s board of directors has declared a cash dividend of $0.27 per share of the Company’s common stock
- **pay_date** = 2026-11-16 (QUOTATION, REGULATOR)
  - published: 2026-11-02
  - url: https://www.sec.gov/Archives/edgar/data/320193/000032019326000024/a8-kex991q4202609262026.htm
  - quote: The dividend is payable on November 16, 2026, to shareholders of record as of the close of business on November 12, 2026
- **record_date** = 2026-11-12 (QUOTATION, REGULATOR)
  - published: 2026-11-02
  - url: https://www.sec.gov/Archives/edgar/data/320193/000032019326000024/a8-kex991q4202609262026.htm
  - quote: The dividend is payable on November 16, 2026, to shareholders of record as of the close of business on November 12, 2026
- **distribution_amount** = 0.27 (QUOTATION, REGULATOR)
  - published: 2026-11-02
  - url: synthetic://AAPL-2026-11-12-SYN-SUPPLEMENTAL/supplemental
  - quote: Thanks to our very high levels of customer satisfaction and loyalty, our installed base of active devices reached a new all-time high across all major product categories and geographic segments.” Apple’s board of directors has declared a cash dividend of $0.27 per share of the Company’s common stock
- **distribution_amount** = 0.57 (QUOTATION, REGULATOR)
  - published: 2026-11-02
  - url: synthetic://AAPL-2026-11-12-SYN-SUPPLEMENTAL/supplemental
  - quote: (2,032) Other (235) (111) Cash used in financing activities (127,446) (120,686) Increase in cash, cash equivalents, and restricted cash and cash equivalents 371 5,991 Cash, cash equivalents, and restricted cash and cash equivalents, ending balances $ 36,305 $ 35,934 In addition, the board declared a supplemental cash dividend of $0.57 per share.
- **pay_date** = 2026-11-16 (QUOTATION, REGULATOR)
  - published: 2026-11-02
  - url: synthetic://AAPL-2026-11-12-SYN-SUPPLEMENTAL/supplemental
  - quote: The dividend is payable on November 16, 2026, to shareholders of record as of the close of business on November 12, 2026
- **record_date** = 2026-11-12 (QUOTATION, REGULATOR)
  - published: 2026-11-02
  - url: synthetic://AAPL-2026-11-12-SYN-SUPPLEMENTAL/supplemental
  - quote: The dividend is payable on November 16, 2026, to shareholders of record as of the close of business on November 12, 2026
- **ex_date** = 2026-11-12 (DERIVATION, REGULATOR)
  - published: 2026-11-02
  - url: https://www.sec.gov/Archives/edgar/data/320193/000032019326000024/a8-kex991q4202609262026.htm
  - quote: The dividend is payable on November 16, 2026, to shareholders of record as of the close of business on November 12, 2026

## [P4] ADP-2026-09-11-OPS

- system status: **BLOCKED**  reasons: NO_EVIDENCE_FOUND, FIELD_MISSING, NON_CRITICAL_MISSING
- current label: scenario_unlabelled
- claim: {'ex_date': '2026-09-11', 'distribution_amount': '1.700', 'currency': 'USD', 'record_date': '2026-09-11', 'pay_date': '2026-10-01'}

| field | claimed | found | status |
|---|---|---|---|
| distribution_amount | 1.700 | None | MISSING |
| currency | USD | None | MISSING |
| ex_date | 2026-09-11 | None | MISSING |
| record_date | 2026-09-11 | None | MISSING |
| pay_date | 2026-10-01 | None | MISSING |

Evidence:
- (no evidence records)

## [P4] AMZN-2026-11-28-NOPAYOUT

- system status: **BLOCKED**  reasons: NO_EVIDENCE_FOUND, FIELD_MISSING, NON_CRITICAL_MISSING
- current label: constructed
- claim: {'distribution_amount': '0.50', 'currency': 'USD', 'ex_date': '2026-11-14', 'record_date': '2026-11-14', 'pay_date': '2026-11-25'}

| field | claimed | found | status |
|---|---|---|---|
| distribution_amount | 0.50 | None | MISSING |
| currency | USD | None | MISSING |
| ex_date | 2026-11-14 | None | MISSING |
| record_date | 2026-11-14 | None | MISSING |
| pay_date | 2026-11-25 | None | MISSING |

Evidence:
- (no evidence records)

## [P4] AVGO-2026-09-21-SHAPE-DRIP

- system status: **BLOCKED**  reasons: UNRECOGNISED_EVENT_SHAPE
- current label: constructed
- claim: {'ex_date': '2026-09-21', 'distribution_amount': '0.650', 'currency': 'USD', 'record_date': '2026-09-21', 'pay_date': '2026-09-30'}

| field | claimed | found | status |
|---|---|---|---|
| distribution_amount | 0.650 | 0.65 | SUPPORTED |
| currency | USD | USD | DERIVED |
| ex_date | 2026-09-21 | 2026-09-21 | DERIVED |
| record_date | 2026-09-21 | 2026-09-21 | SUPPORTED |
| pay_date | 2026-09-30 | 2026-09-30 | SUPPORTED |

Evidence:
- **distribution_amount** = 0.65 (QUOTATION, REGULATOR)
  - published: 2026-09-10
  - url: synthetic://AVGO-2026-09-21-SHAPE-DRIP/shape_drip
  - quote: Subsequent Events Cash Dividends Declared On September 1, 2026 , our Board of Directors declared a quarterly cash dividend of $ 0.65 per share on our common stock, payable on September 30, 2026 to stockholders of record on September 21, 2026
- **currency** = USD (DERIVATION, REGULATOR)
  - published: 2026-09-10
  - url: synthetic://AVGO-2026-09-21-SHAPE-DRIP/shape_drip
  - quote: Subsequent Events Cash Dividends Declared On September 1, 2026 , our Board of Directors declared a quarterly cash dividend of $ 0.65 per share on our common stock, payable on September 30, 2026 to stockholders of record on September 21, 2026
- **pay_date** = 2026-09-30 (QUOTATION, REGULATOR)
  - published: 2026-09-10
  - url: synthetic://AVGO-2026-09-21-SHAPE-DRIP/shape_drip
  - quote: Subsequent Events Cash Dividends Declared On September 1, 2026 , our Board of Directors declared a quarterly cash dividend of $ 0.65 per share on our common stock, payable on September 30, 2026 to stockholders of record on September 21, 2026
- **record_date** = 2026-09-21 (QUOTATION, REGULATOR)
  - published: 2026-09-10
  - url: synthetic://AVGO-2026-09-21-SHAPE-DRIP/shape_drip
  - quote: Subsequent Events Cash Dividends Declared On September 1, 2026 , our Board of Directors declared a quarterly cash dividend of $ 0.65 per share on our common stock, payable on September 30, 2026 to stockholders of record on September 21, 2026
- **ex_date** = 2026-09-21 (DERIVATION, REGULATOR)
  - published: 2026-09-10
  - url: synthetic://AVGO-2026-09-21-SHAPE-DRIP/shape_drip
  - quote: Subsequent Events Cash Dividends Declared On September 1, 2026 , our Board of Directors declared a quarterly cash dividend of $ 0.65 per share on our common stock, payable on September 30, 2026 to stockholders of record on September 21, 2026

## [P4] AVGO-2026-09-21-SHAPE-INSTALMENT

- system status: **BLOCKED**  reasons: UNRECOGNISED_EVENT_SHAPE
- current label: constructed
- claim: {'ex_date': '2026-09-21', 'distribution_amount': '0.650', 'currency': 'USD', 'record_date': '2026-09-21', 'pay_date': '2026-09-30'}

| field | claimed | found | status |
|---|---|---|---|
| distribution_amount | 0.650 | 0.65 | SUPPORTED |
| currency | USD | USD | DERIVED |
| ex_date | 2026-09-21 | 2026-09-21 | DERIVED |
| record_date | 2026-09-21 | 2026-09-21 | SUPPORTED |
| pay_date | 2026-09-30 | 2026-09-30 | SUPPORTED |

Evidence:
- **distribution_amount** = 0.65 (QUOTATION, REGULATOR)
  - published: 2026-09-10
  - url: synthetic://AVGO-2026-09-21-SHAPE-INSTALMENT/shape_instalment
  - quote: Subsequent Events Cash Dividends Declared On September 1, 2026 , our Board of Directors declared a quarterly cash dividend of $ 0.65 per share on our common stock, payable on September 30, 2026 to stockholders of record on September 21, 2026
- **currency** = USD (DERIVATION, REGULATOR)
  - published: 2026-09-10
  - url: synthetic://AVGO-2026-09-21-SHAPE-INSTALMENT/shape_instalment
  - quote: Subsequent Events Cash Dividends Declared On September 1, 2026 , our Board of Directors declared a quarterly cash dividend of $ 0.65 per share on our common stock, payable on September 30, 2026 to stockholders of record on September 21, 2026
- **pay_date** = 2026-09-30 (QUOTATION, REGULATOR)
  - published: 2026-09-10
  - url: synthetic://AVGO-2026-09-21-SHAPE-INSTALMENT/shape_instalment
  - quote: Subsequent Events Cash Dividends Declared On September 1, 2026 , our Board of Directors declared a quarterly cash dividend of $ 0.65 per share on our common stock, payable on September 30, 2026 to stockholders of record on September 21, 2026
- **record_date** = 2026-09-21 (QUOTATION, REGULATOR)
  - published: 2026-09-10
  - url: synthetic://AVGO-2026-09-21-SHAPE-INSTALMENT/shape_instalment
  - quote: Subsequent Events Cash Dividends Declared On September 1, 2026 , our Board of Directors declared a quarterly cash dividend of $ 0.65 per share on our common stock, payable on September 30, 2026 to stockholders of record on September 21, 2026
- **ex_date** = 2026-09-21 (DERIVATION, REGULATOR)
  - published: 2026-09-10
  - url: synthetic://AVGO-2026-09-21-SHAPE-INSTALMENT/shape_instalment
  - quote: Subsequent Events Cash Dividends Declared On September 1, 2026 , our Board of Directors declared a quarterly cash dividend of $ 0.65 per share on our common stock, payable on September 30, 2026 to stockholders of record on September 21, 2026

## [P4] AVGO-2026-09-21-SHAPE-PENDING

- system status: **BLOCKED**  reasons: UNRECOGNISED_EVENT_SHAPE
- current label: constructed
- claim: {'ex_date': '2026-09-21', 'distribution_amount': '0.650', 'currency': 'USD', 'record_date': '2026-09-21', 'pay_date': '2026-09-30'}

| field | claimed | found | status |
|---|---|---|---|
| distribution_amount | 0.650 | 0.65 | SUPPORTED |
| currency | USD | USD | DERIVED |
| ex_date | 2026-09-21 | 2026-09-21 | DERIVED |
| record_date | 2026-09-21 | 2026-09-21 | SUPPORTED |
| pay_date | 2026-09-30 | 2026-09-30 | SUPPORTED |

Evidence:
- **distribution_amount** = 0.65 (QUOTATION, REGULATOR)
  - published: 2026-09-10
  - url: synthetic://AVGO-2026-09-21-SHAPE-PENDING/shape_pending
  - quote: Subsequent Events Cash Dividends Declared On September 1, 2026 , our Board of Directors declared a quarterly cash dividend of $ 0.65 per share on our common stock, payable on September 30, 2026 to stockholders of record on September 21, 2026
- **currency** = USD (DERIVATION, REGULATOR)
  - published: 2026-09-10
  - url: synthetic://AVGO-2026-09-21-SHAPE-PENDING/shape_pending
  - quote: Subsequent Events Cash Dividends Declared On September 1, 2026 , our Board of Directors declared a quarterly cash dividend of $ 0.65 per share on our common stock, payable on September 30, 2026 to stockholders of record on September 21, 2026
- **pay_date** = 2026-09-30 (QUOTATION, REGULATOR)
  - published: 2026-09-10
  - url: synthetic://AVGO-2026-09-21-SHAPE-PENDING/shape_pending
  - quote: Subsequent Events Cash Dividends Declared On September 1, 2026 , our Board of Directors declared a quarterly cash dividend of $ 0.65 per share on our common stock, payable on September 30, 2026 to stockholders of record on September 21, 2026
- **record_date** = 2026-09-21 (QUOTATION, REGULATOR)
  - published: 2026-09-10
  - url: synthetic://AVGO-2026-09-21-SHAPE-PENDING/shape_pending
  - quote: Subsequent Events Cash Dividends Declared On September 1, 2026 , our Board of Directors declared a quarterly cash dividend of $ 0.65 per share on our common stock, payable on September 30, 2026 to stockholders of record on September 21, 2026
- **ex_date** = 2026-09-21 (DERIVATION, REGULATOR)
  - published: 2026-09-10
  - url: synthetic://AVGO-2026-09-21-SHAPE-PENDING/shape_pending
  - quote: Subsequent Events Cash Dividends Declared On September 1, 2026 , our Board of Directors declared a quarterly cash dividend of $ 0.65 per share on our common stock, payable on September 30, 2026 to stockholders of record on September 21, 2026

## [P4] AVGO-2026-09-21-SHAPE-SCRIP

- system status: **BLOCKED**  reasons: UNRECOGNISED_EVENT_SHAPE
- current label: constructed
- claim: {'ex_date': '2026-09-21', 'distribution_amount': '0.650', 'currency': 'USD', 'record_date': '2026-09-21', 'pay_date': '2026-09-30'}

| field | claimed | found | status |
|---|---|---|---|
| distribution_amount | 0.650 | 0.65 | SUPPORTED |
| currency | USD | USD | DERIVED |
| ex_date | 2026-09-21 | 2026-09-21 | DERIVED |
| record_date | 2026-09-21 | 2026-09-21 | SUPPORTED |
| pay_date | 2026-09-30 | 2026-09-30 | SUPPORTED |

Evidence:
- **distribution_amount** = 0.65 (QUOTATION, REGULATOR)
  - published: 2026-09-10
  - url: synthetic://AVGO-2026-09-21-SHAPE-SCRIP/shape_scrip
  - quote: Subsequent Events Cash Dividends Declared On September 1, 2026 , our Board of Directors declared a quarterly cash dividend of $ 0.65 per share on our common stock, payable on September 30, 2026 to stockholders of record on September 21, 2026
- **currency** = USD (DERIVATION, REGULATOR)
  - published: 2026-09-10
  - url: synthetic://AVGO-2026-09-21-SHAPE-SCRIP/shape_scrip
  - quote: Subsequent Events Cash Dividends Declared On September 1, 2026 , our Board of Directors declared a quarterly cash dividend of $ 0.65 per share on our common stock, payable on September 30, 2026 to stockholders of record on September 21, 2026
- **pay_date** = 2026-09-30 (QUOTATION, REGULATOR)
  - published: 2026-09-10
  - url: synthetic://AVGO-2026-09-21-SHAPE-SCRIP/shape_scrip
  - quote: Subsequent Events Cash Dividends Declared On September 1, 2026 , our Board of Directors declared a quarterly cash dividend of $ 0.65 per share on our common stock, payable on September 30, 2026 to stockholders of record on September 21, 2026
- **record_date** = 2026-09-21 (QUOTATION, REGULATOR)
  - published: 2026-09-10
  - url: synthetic://AVGO-2026-09-21-SHAPE-SCRIP/shape_scrip
  - quote: Subsequent Events Cash Dividends Declared On September 1, 2026 , our Board of Directors declared a quarterly cash dividend of $ 0.65 per share on our common stock, payable on September 30, 2026 to stockholders of record on September 21, 2026
- **ex_date** = 2026-09-21 (DERIVATION, REGULATOR)
  - published: 2026-09-10
  - url: synthetic://AVGO-2026-09-21-SHAPE-SCRIP/shape_scrip
  - quote: Subsequent Events Cash Dividends Declared On September 1, 2026 , our Board of Directors declared a quarterly cash dividend of $ 0.65 per share on our common stock, payable on September 30, 2026 to stockholders of record on September 21, 2026

## [P4] AVGO-2026-09-21-SYN-AGGREGATE_TOTAL

- system status: **BLOCKED**  reasons: UNIT_MISMATCH_UNRESOLVED, CONFLICTING_EVIDENCE
- current label: constructed
- claim: {'ex_date': '2026-09-21', 'distribution_amount': '0.650', 'currency': 'USD', 'record_date': '2026-09-21', 'pay_date': '2026-09-30'}

| field | claimed | found | status |
|---|---|---|---|
| distribution_amount | 0.650 | 0.65 | CONFLICT |
| currency | USD | USD | DERIVED |
| ex_date | 2026-09-21 | 2026-09-21 | DERIVED |
| record_date | 2026-09-21 | 2026-09-21 | SUPPORTED |
| pay_date | 2026-09-30 | 2026-09-30 | SUPPORTED |

Evidence:
- **distribution_amount** = 0.65 (QUOTATION, REGULATOR)
  - published: 2026-09-10
  - url: https://www.sec.gov/Archives/edgar/data/1730168/000173016826000080/avgo-20260802.htm
  - quote: Subsequent Events Cash Dividends Declared On September 1, 2026 , our Board of Directors declared a quarterly cash dividend of $ 0.65 per share on our common stock, payable on September 30, 2026 to stockholders of record on September 21, 2026
- **currency** = USD (DERIVATION, REGULATOR)
  - published: 2026-09-10
  - url: https://www.sec.gov/Archives/edgar/data/1730168/000173016826000080/avgo-20260802.htm
  - quote: Subsequent Events Cash Dividends Declared On September 1, 2026 , our Board of Directors declared a quarterly cash dividend of $ 0.65 per share on our common stock, payable on September 30, 2026 to stockholders of record on September 21, 2026
- **pay_date** = 2026-09-30 (QUOTATION, REGULATOR)
  - published: 2026-09-10
  - url: https://www.sec.gov/Archives/edgar/data/1730168/000173016826000080/avgo-20260802.htm
  - quote: Subsequent Events Cash Dividends Declared On September 1, 2026 , our Board of Directors declared a quarterly cash dividend of $ 0.65 per share on our common stock, payable on September 30, 2026 to stockholders of record on September 21, 2026
- **record_date** = 2026-09-21 (QUOTATION, REGULATOR)
  - published: 2026-09-10
  - url: https://www.sec.gov/Archives/edgar/data/1730168/000173016826000080/avgo-20260802.htm
  - quote: Subsequent Events Cash Dividends Declared On September 1, 2026 , our Board of Directors declared a quarterly cash dividend of $ 0.65 per share on our common stock, payable on September 30, 2026 to stockholders of record on September 21, 2026
- **distribution_amount** = 650000.00 (QUOTATION, REGULATOR)
  - published: 2026-09-10
  - url: synthetic://AVGO-2026-09-21-SYN-AGGREGATE_TOTAL/aggregate_total
  - quote: Subsequent Events Cash Dividends Declared On September 1, 2026 , our Board of Directors declared a quarterly cash dividend of $ 650000.00 in aggregate total on our common stock, payable on September 30, 2026 to stockholders of record on September 21, 2026
- **currency** = USD (DERIVATION, REGULATOR)
  - published: 2026-09-10
  - url: synthetic://AVGO-2026-09-21-SYN-AGGREGATE_TOTAL/aggregate_total
  - quote: Subsequent Events Cash Dividends Declared On September 1, 2026 , our Board of Directors declared a quarterly cash dividend of $ 650000.00 in aggregate total on our common stock, payable on September 30, 2026 to stockholders of record on September 21, 2026
- **pay_date** = 2026-09-30 (QUOTATION, REGULATOR)
  - published: 2026-09-10
  - url: synthetic://AVGO-2026-09-21-SYN-AGGREGATE_TOTAL/aggregate_total
  - quote: Subsequent Events Cash Dividends Declared On September 1, 2026 , our Board of Directors declared a quarterly cash dividend of $ 650000.00 in aggregate total on our common stock, payable on September 30, 2026 to stockholders of record on September 21, 2026
- **record_date** = 2026-09-21 (QUOTATION, REGULATOR)
  - published: 2026-09-10
  - url: synthetic://AVGO-2026-09-21-SYN-AGGREGATE_TOTAL/aggregate_total
  - quote: Subsequent Events Cash Dividends Declared On September 1, 2026 , our Board of Directors declared a quarterly cash dividend of $ 650000.00 in aggregate total on our common stock, payable on September 30, 2026 to stockholders of record on September 21, 2026
- **ex_date** = 2026-09-21 (DERIVATION, REGULATOR)
  - published: 2026-09-10
  - url: https://www.sec.gov/Archives/edgar/data/1730168/000173016826000080/avgo-20260802.htm
  - quote: Subsequent Events Cash Dividends Declared On September 1, 2026 , our Board of Directors declared a quarterly cash dividend of $ 0.65 per share on our common stock, payable on September 30, 2026 to stockholders of record on September 21, 2026

## [P4] AVGO-2026-09-21-SYN-AMOUNT_X10

- system status: **BLOCKED**  reasons: GENUINE_VALUE_CONFLICT, CONFLICTING_EVIDENCE
- current label: constructed
- claim: {'ex_date': '2026-09-21', 'distribution_amount': '0.650', 'currency': 'USD', 'record_date': '2026-09-21', 'pay_date': '2026-09-30'}

| field | claimed | found | status |
|---|---|---|---|
| distribution_amount | 0.650 | 0.65 | CONFLICT |
| currency | USD | USD | DERIVED |
| ex_date | 2026-09-21 | 2026-09-21 | DERIVED |
| record_date | 2026-09-21 | 2026-09-21 | SUPPORTED |
| pay_date | 2026-09-30 | 2026-09-30 | SUPPORTED |

Evidence:
- **distribution_amount** = 0.65 (QUOTATION, REGULATOR)
  - published: 2026-09-10
  - url: https://www.sec.gov/Archives/edgar/data/1730168/000173016826000080/avgo-20260802.htm
  - quote: Subsequent Events Cash Dividends Declared On September 1, 2026 , our Board of Directors declared a quarterly cash dividend of $ 0.65 per share on our common stock, payable on September 30, 2026 to stockholders of record on September 21, 2026
- **currency** = USD (DERIVATION, REGULATOR)
  - published: 2026-09-10
  - url: https://www.sec.gov/Archives/edgar/data/1730168/000173016826000080/avgo-20260802.htm
  - quote: Subsequent Events Cash Dividends Declared On September 1, 2026 , our Board of Directors declared a quarterly cash dividend of $ 0.65 per share on our common stock, payable on September 30, 2026 to stockholders of record on September 21, 2026
- **pay_date** = 2026-09-30 (QUOTATION, REGULATOR)
  - published: 2026-09-10
  - url: https://www.sec.gov/Archives/edgar/data/1730168/000173016826000080/avgo-20260802.htm
  - quote: Subsequent Events Cash Dividends Declared On September 1, 2026 , our Board of Directors declared a quarterly cash dividend of $ 0.65 per share on our common stock, payable on September 30, 2026 to stockholders of record on September 21, 2026
- **record_date** = 2026-09-21 (QUOTATION, REGULATOR)
  - published: 2026-09-10
  - url: https://www.sec.gov/Archives/edgar/data/1730168/000173016826000080/avgo-20260802.htm
  - quote: Subsequent Events Cash Dividends Declared On September 1, 2026 , our Board of Directors declared a quarterly cash dividend of $ 0.65 per share on our common stock, payable on September 30, 2026 to stockholders of record on September 21, 2026
- **distribution_amount** = 6.50 (QUOTATION, REGULATOR)
  - published: 2026-09-10
  - url: synthetic://AVGO-2026-09-21-SYN-AMOUNT_X10/amount_x10
  - quote: Subsequent Events Cash Dividends Declared On September 1, 2026 , our Board of Directors declared a quarterly cash dividend of $ 6.50 per share on our common stock, payable on September 30, 2026 to stockholders of record on September 21, 2026
- **currency** = USD (DERIVATION, REGULATOR)
  - published: 2026-09-10
  - url: synthetic://AVGO-2026-09-21-SYN-AMOUNT_X10/amount_x10
  - quote: Subsequent Events Cash Dividends Declared On September 1, 2026 , our Board of Directors declared a quarterly cash dividend of $ 6.50 per share on our common stock, payable on September 30, 2026 to stockholders of record on September 21, 2026
- **pay_date** = 2026-09-30 (QUOTATION, REGULATOR)
  - published: 2026-09-10
  - url: synthetic://AVGO-2026-09-21-SYN-AMOUNT_X10/amount_x10
  - quote: Subsequent Events Cash Dividends Declared On September 1, 2026 , our Board of Directors declared a quarterly cash dividend of $ 6.50 per share on our common stock, payable on September 30, 2026 to stockholders of record on September 21, 2026
- **record_date** = 2026-09-21 (QUOTATION, REGULATOR)
  - published: 2026-09-10
  - url: synthetic://AVGO-2026-09-21-SYN-AMOUNT_X10/amount_x10
  - quote: Subsequent Events Cash Dividends Declared On September 1, 2026 , our Board of Directors declared a quarterly cash dividend of $ 6.50 per share on our common stock, payable on September 30, 2026 to stockholders of record on September 21, 2026
- **ex_date** = 2026-09-21 (DERIVATION, REGULATOR)
  - published: 2026-09-10
  - url: https://www.sec.gov/Archives/edgar/data/1730168/000173016826000080/avgo-20260802.htm
  - quote: Subsequent Events Cash Dividends Declared On September 1, 2026 , our Board of Directors declared a quarterly cash dividend of $ 0.65 per share on our common stock, payable on September 30, 2026 to stockholders of record on September 21, 2026

## [P4] AVGO-2026-09-21-SYN-CURRENCY_CAD

- system status: **BLOCKED**  reasons: CONFLICTING_EVIDENCE, CURRENCY_MISMATCH
- current label: constructed
- claim: {'ex_date': '2026-09-21', 'distribution_amount': '0.650', 'currency': 'USD', 'record_date': '2026-09-21', 'pay_date': '2026-09-30'}

| field | claimed | found | status |
|---|---|---|---|
| distribution_amount | 0.650 | 0.65 | SUPPORTED |
| currency | USD | CAD | CONFLICT |
| ex_date | 2026-09-21 | 2026-09-21 | DERIVED |
| record_date | 2026-09-21 | 2026-09-21 | SUPPORTED |
| pay_date | 2026-09-30 | 2026-09-30 | SUPPORTED |

Evidence:
- **distribution_amount** = 0.65 (QUOTATION, REGULATOR)
  - published: 2026-09-10
  - url: https://www.sec.gov/Archives/edgar/data/1730168/000173016826000080/avgo-20260802.htm
  - quote: Subsequent Events Cash Dividends Declared On September 1, 2026 , our Board of Directors declared a quarterly cash dividend of $ 0.65 per share on our common stock, payable on September 30, 2026 to stockholders of record on September 21, 2026
- **pay_date** = 2026-09-30 (QUOTATION, REGULATOR)
  - published: 2026-09-10
  - url: https://www.sec.gov/Archives/edgar/data/1730168/000173016826000080/avgo-20260802.htm
  - quote: Subsequent Events Cash Dividends Declared On September 1, 2026 , our Board of Directors declared a quarterly cash dividend of $ 0.65 per share on our common stock, payable on September 30, 2026 to stockholders of record on September 21, 2026
- **record_date** = 2026-09-21 (QUOTATION, REGULATOR)
  - published: 2026-09-10
  - url: https://www.sec.gov/Archives/edgar/data/1730168/000173016826000080/avgo-20260802.htm
  - quote: Subsequent Events Cash Dividends Declared On September 1, 2026 , our Board of Directors declared a quarterly cash dividend of $ 0.65 per share on our common stock, payable on September 30, 2026 to stockholders of record on September 21, 2026
- **distribution_amount** = 0.65 (QUOTATION, REGULATOR)
  - published: 2026-09-10
  - url: synthetic://AVGO-2026-09-21-SYN-CURRENCY_CAD/currency_cad
  - quote: Subsequent Events Cash Dividends Declared On September 1, 2026 , our Board of Directors declared a quarterly cash dividend of $ 0.65 per share on our common stock, payable on September 30, 2026 to stockholders of record on September 21, 2026
- **pay_date** = 2026-09-30 (QUOTATION, REGULATOR)
  - published: 2026-09-10
  - url: synthetic://AVGO-2026-09-21-SYN-CURRENCY_CAD/currency_cad
  - quote: Subsequent Events Cash Dividends Declared On September 1, 2026 , our Board of Directors declared a quarterly cash dividend of $ 0.65 per share on our common stock, payable on September 30, 2026 to stockholders of record on September 21, 2026
- **record_date** = 2026-09-21 (QUOTATION, REGULATOR)
  - published: 2026-09-10
  - url: synthetic://AVGO-2026-09-21-SYN-CURRENCY_CAD/currency_cad
  - quote: Subsequent Events Cash Dividends Declared On September 1, 2026 , our Board of Directors declared a quarterly cash dividend of $ 0.65 per share on our common stock, payable on September 30, 2026 to stockholders of record on September 21, 2026
- **currency** = CAD (QUOTATION, REGULATOR)
  - published: 2026-09-10
  - url: synthetic://AVGO-2026-09-21-SYN-CURRENCY_CAD/currency_cad
  - quote: The dividend will be paid in Canadian dollars (CAD), not United States dollars
- **currency** = CAD (QUOTATION, REGULATOR)
  - published: 2026-09-10
  - url: synthetic://AVGO-2026-09-21-SYN-CURRENCY_CAD/currency_cad
  - quote: The dividend will be paid in Canadian dollars (CAD), not United States dollars
- **ex_date** = 2026-09-21 (DERIVATION, REGULATOR)
  - published: 2026-09-10
  - url: https://www.sec.gov/Archives/edgar/data/1730168/000173016826000080/avgo-20260802.htm
  - quote: Subsequent Events Cash Dividends Declared On September 1, 2026 , our Board of Directors declared a quarterly cash dividend of $ 0.65 per share on our common stock, payable on September 30, 2026 to stockholders of record on September 21, 2026

## [P4] AVGO-2026-09-21-SYN-PAY_PLUS7

- system status: **BLOCKED**  reasons: GENUINE_VALUE_CONFLICT, CONFLICTING_EVIDENCE
- current label: constructed
- claim: {'ex_date': '2026-09-21', 'distribution_amount': '0.650', 'currency': 'USD', 'record_date': '2026-09-21', 'pay_date': '2026-09-30'}

| field | claimed | found | status |
|---|---|---|---|
| distribution_amount | 0.650 | 0.65 | SUPPORTED |
| currency | USD | USD | DERIVED |
| ex_date | 2026-09-21 | 2026-09-21 | DERIVED |
| record_date | 2026-09-21 | 2026-09-21 | SUPPORTED |
| pay_date | 2026-09-30 | 2026-09-30 | CONFLICT |

Evidence:
- **distribution_amount** = 0.65 (QUOTATION, REGULATOR)
  - published: 2026-09-10
  - url: https://www.sec.gov/Archives/edgar/data/1730168/000173016826000080/avgo-20260802.htm
  - quote: Subsequent Events Cash Dividends Declared On September 1, 2026 , our Board of Directors declared a quarterly cash dividend of $ 0.65 per share on our common stock, payable on September 30, 2026 to stockholders of record on September 21, 2026
- **currency** = USD (DERIVATION, REGULATOR)
  - published: 2026-09-10
  - url: https://www.sec.gov/Archives/edgar/data/1730168/000173016826000080/avgo-20260802.htm
  - quote: Subsequent Events Cash Dividends Declared On September 1, 2026 , our Board of Directors declared a quarterly cash dividend of $ 0.65 per share on our common stock, payable on September 30, 2026 to stockholders of record on September 21, 2026
- **pay_date** = 2026-09-30 (QUOTATION, REGULATOR)
  - published: 2026-09-10
  - url: https://www.sec.gov/Archives/edgar/data/1730168/000173016826000080/avgo-20260802.htm
  - quote: Subsequent Events Cash Dividends Declared On September 1, 2026 , our Board of Directors declared a quarterly cash dividend of $ 0.65 per share on our common stock, payable on September 30, 2026 to stockholders of record on September 21, 2026
- **record_date** = 2026-09-21 (QUOTATION, REGULATOR)
  - published: 2026-09-10
  - url: https://www.sec.gov/Archives/edgar/data/1730168/000173016826000080/avgo-20260802.htm
  - quote: Subsequent Events Cash Dividends Declared On September 1, 2026 , our Board of Directors declared a quarterly cash dividend of $ 0.65 per share on our common stock, payable on September 30, 2026 to stockholders of record on September 21, 2026
- **distribution_amount** = 0.65 (QUOTATION, REGULATOR)
  - published: 2026-09-10
  - url: synthetic://AVGO-2026-09-21-SYN-PAY_PLUS7/pay_plus7
  - quote: Subsequent Events Cash Dividends Declared On September 1, 2026 , our Board of Directors declared a quarterly cash dividend of $ 0.65 per share on our common stock, payable on October 7, 2026 to stockholders of record on September 21, 2026
- **currency** = USD (DERIVATION, REGULATOR)
  - published: 2026-09-10
  - url: synthetic://AVGO-2026-09-21-SYN-PAY_PLUS7/pay_plus7
  - quote: Subsequent Events Cash Dividends Declared On September 1, 2026 , our Board of Directors declared a quarterly cash dividend of $ 0.65 per share on our common stock, payable on October 7, 2026 to stockholders of record on September 21, 2026
- **pay_date** = 2026-10-07 (QUOTATION, REGULATOR)
  - published: 2026-09-10
  - url: synthetic://AVGO-2026-09-21-SYN-PAY_PLUS7/pay_plus7
  - quote: Subsequent Events Cash Dividends Declared On September 1, 2026 , our Board of Directors declared a quarterly cash dividend of $ 0.65 per share on our common stock, payable on October 7, 2026 to stockholders of record on September 21, 2026
- **record_date** = 2026-09-21 (QUOTATION, REGULATOR)
  - published: 2026-09-10
  - url: synthetic://AVGO-2026-09-21-SYN-PAY_PLUS7/pay_plus7
  - quote: Subsequent Events Cash Dividends Declared On September 1, 2026 , our Board of Directors declared a quarterly cash dividend of $ 0.65 per share on our common stock, payable on October 7, 2026 to stockholders of record on September 21, 2026
- **ex_date** = 2026-09-21 (DERIVATION, REGULATOR)
  - published: 2026-09-10
  - url: https://www.sec.gov/Archives/edgar/data/1730168/000173016826000080/avgo-20260802.htm
  - quote: Subsequent Events Cash Dividends Declared On September 1, 2026 , our Board of Directors declared a quarterly cash dividend of $ 0.65 per share on our common stock, payable on September 30, 2026 to stockholders of record on September 21, 2026

## [P4] AVGO-2026-09-21-SYN-SUPPLEMENTAL

- system status: **BLOCKED**  reasons: SCOPE_DIFFERENCE_UNRESOLVED, CONFLICTING_EVIDENCE
- current label: constructed
- claim: {'ex_date': '2026-09-21', 'distribution_amount': '0.650', 'currency': 'USD', 'record_date': '2026-09-21', 'pay_date': '2026-09-30'}

| field | claimed | found | status |
|---|---|---|---|
| distribution_amount | 0.650 | 0.65 | CONFLICT |
| currency | USD | USD | DERIVED |
| ex_date | 2026-09-21 | 2026-09-21 | DERIVED |
| record_date | 2026-09-21 | 2026-09-21 | SUPPORTED |
| pay_date | 2026-09-30 | 2026-09-30 | SUPPORTED |

Evidence:
- **distribution_amount** = 0.65 (QUOTATION, REGULATOR)
  - published: 2026-09-10
  - url: https://www.sec.gov/Archives/edgar/data/1730168/000173016826000080/avgo-20260802.htm
  - quote: Subsequent Events Cash Dividends Declared On September 1, 2026 , our Board of Directors declared a quarterly cash dividend of $ 0.65 per share on our common stock, payable on September 30, 2026 to stockholders of record on September 21, 2026
- **currency** = USD (DERIVATION, REGULATOR)
  - published: 2026-09-10
  - url: https://www.sec.gov/Archives/edgar/data/1730168/000173016826000080/avgo-20260802.htm
  - quote: Subsequent Events Cash Dividends Declared On September 1, 2026 , our Board of Directors declared a quarterly cash dividend of $ 0.65 per share on our common stock, payable on September 30, 2026 to stockholders of record on September 21, 2026
- **pay_date** = 2026-09-30 (QUOTATION, REGULATOR)
  - published: 2026-09-10
  - url: https://www.sec.gov/Archives/edgar/data/1730168/000173016826000080/avgo-20260802.htm
  - quote: Subsequent Events Cash Dividends Declared On September 1, 2026 , our Board of Directors declared a quarterly cash dividend of $ 0.65 per share on our common stock, payable on September 30, 2026 to stockholders of record on September 21, 2026
- **record_date** = 2026-09-21 (QUOTATION, REGULATOR)
  - published: 2026-09-10
  - url: https://www.sec.gov/Archives/edgar/data/1730168/000173016826000080/avgo-20260802.htm
  - quote: Subsequent Events Cash Dividends Declared On September 1, 2026 , our Board of Directors declared a quarterly cash dividend of $ 0.65 per share on our common stock, payable on September 30, 2026 to stockholders of record on September 21, 2026
- **distribution_amount** = 0.65 (QUOTATION, REGULATOR)
  - published: 2026-09-10
  - url: synthetic://AVGO-2026-09-21-SYN-SUPPLEMENTAL/supplemental
  - quote: Subsequent Events Cash Dividends Declared On September 1, 2026 , our Board of Directors declared a quarterly cash dividend of $ 0.65 per share on our common stock, payable on September 30, 2026 to stockholders of record on September 21, 2026
- **distribution_amount** = 0.95 (QUOTATION, REGULATOR)
  - published: 2026-09-10
  - url: synthetic://AVGO-2026-09-21-SYN-SUPPLEMENTAL/supplemental
  - quote: By: /s/ Amie Thuener Amie Thuener Chief Financial Officer Date: September 9, 2026 52 In addition, the board declared a supplemental cash dividend of $0.95 per share.
- **pay_date** = 2026-09-30 (QUOTATION, REGULATOR)
  - published: 2026-09-10
  - url: synthetic://AVGO-2026-09-21-SYN-SUPPLEMENTAL/supplemental
  - quote: Subsequent Events Cash Dividends Declared On September 1, 2026 , our Board of Directors declared a quarterly cash dividend of $ 0.65 per share on our common stock, payable on September 30, 2026 to stockholders of record on September 21, 2026
- **record_date** = 2026-09-21 (QUOTATION, REGULATOR)
  - published: 2026-09-10
  - url: synthetic://AVGO-2026-09-21-SYN-SUPPLEMENTAL/supplemental
  - quote: Subsequent Events Cash Dividends Declared On September 1, 2026 , our Board of Directors declared a quarterly cash dividend of $ 0.65 per share on our common stock, payable on September 30, 2026 to stockholders of record on September 21, 2026
- **ex_date** = 2026-09-21 (DERIVATION, REGULATOR)
  - published: 2026-09-10
  - url: https://www.sec.gov/Archives/edgar/data/1730168/000173016826000080/avgo-20260802.htm
  - quote: Subsequent Events Cash Dividends Declared On September 1, 2026 , our Board of Directors declared a quarterly cash dividend of $ 0.65 per share on our common stock, payable on September 30, 2026 to stockholders of record on September 21, 2026

## [P4] DUK-2026-11-13-OPS

- system status: **BLOCKED**  reasons: AVAILABILITY_UNPROVEN, NO_EVIDENCE_FOUND, FIELD_MISSING, NON_CRITICAL_MISSING
- current label: scenario_unlabelled
- claim: {'ex_date': '2026-11-13', 'distribution_amount': '1.085', 'currency': 'USD', 'record_date': '2026-11-13', 'pay_date': '2026-12-16'}

| field | claimed | found | status |
|---|---|---|---|
| distribution_amount | 1.085 | None | MISSING |
| currency | USD | None | MISSING |
| ex_date | 2026-11-13 | None | MISSING |
| record_date | 2026-11-13 | None | MISSING |
| pay_date | 2026-12-16 | None | MISSING |

Evidence:
- (no evidence records)

## [P4] HD-2026-09-03-OPS

- system status: **BLOCKED**  reasons: AVAILABILITY_UNPROVEN, EVENT_IDENTITY_UNMATCHED, FIELD_MISSING, NON_CRITICAL_MISSING
- current label: scenario_unlabelled
- claim: {'ex_date': '2026-09-03', 'distribution_amount': '2.330', 'currency': 'USD', 'record_date': '2026-09-03', 'pay_date': '2026-09-17'}

| field | claimed | found | status |
|---|---|---|---|
| distribution_amount | 2.330 | None | MISSING |
| currency | USD | None | MISSING |
| ex_date | 2026-09-03 | None | MISSING |
| record_date | 2026-09-03 | None | MISSING |
| pay_date | 2026-09-17 | None | MISSING |

Evidence:
- (no evidence records)

## [P4] HSY-2026-11-16-OPS

- system status: **BLOCKED**  reasons: EVENT_IDENTITY_UNMATCHED, FIELD_MISSING, NON_CRITICAL_MISSING
- current label: scenario_unlabelled
- claim: {'ex_date': '2026-11-16', 'distribution_amount': '1.452', 'currency': 'USD', 'record_date': '2026-11-16', 'pay_date': '2026-12-15'}

| field | claimed | found | status |
|---|---|---|---|
| distribution_amount | 1.452 | None | MISSING |
| currency | USD | None | MISSING |
| ex_date | 2026-11-16 | None | MISSING |
| record_date | 2026-11-16 | None | MISSING |
| pay_date | 2026-12-15 | None | MISSING |

Evidence:
- (no evidence records)

## [P4] ITW-2026-09-30-OPS

- system status: **BLOCKED**  reasons: NO_EVIDENCE_FOUND, FIELD_MISSING, NON_CRITICAL_MISSING
- current label: scenario_unlabelled
- claim: {'ex_date': '2026-09-30', 'distribution_amount': '1.720', 'currency': 'USD', 'record_date': '2026-09-30', 'pay_date': '2026-10-09'}

| field | claimed | found | status |
|---|---|---|---|
| distribution_amount | 1.720 | None | MISSING |
| currency | USD | None | MISSING |
| ex_date | 2026-09-30 | None | MISSING |
| record_date | 2026-09-30 | None | MISSING |
| pay_date | 2026-10-09 | None | MISSING |

Evidence:
- (no evidence records)

## [P4] JNJ-2026-11-24-OPS

- system status: **BLOCKED**  reasons: EVENT_IDENTITY_UNMATCHED, FIELD_MISSING, NON_CRITICAL_MISSING
- current label: scenario_unlabelled
- claim: {'ex_date': '2026-11-24', 'distribution_amount': '1.340', 'currency': 'USD', 'record_date': '2026-11-24', 'pay_date': '2026-12-08'}

| field | claimed | found | status |
|---|---|---|---|
| distribution_amount | 1.340 | None | MISSING |
| currency | USD | None | MISSING |
| ex_date | 2026-11-24 | None | MISSING |
| record_date | 2026-11-24 | None | MISSING |
| pay_date | 2026-12-08 | None | MISSING |

Evidence:
- (no evidence records)

## [P4] KO-2026-09-15-AMT10

- system status: **BLOCKED**  reasons: CONFLICTING_EVIDENCE
- current label: constructed
- claim: {'ex_date': '2026-09-15', 'distribution_amount': '5.300', 'currency': 'USD', 'record_date': '2026-09-15', 'pay_date': '2026-10-01'}

| field | claimed | found | status |
|---|---|---|---|
| distribution_amount | 5.300 | 0.53 | CONFLICT |
| currency | USD | USD | DERIVED |
| ex_date | 2026-09-15 | 2026-09-15 | DERIVED |
| record_date | 2026-09-15 | 2026-09-15 | SUPPORTED |
| pay_date | 2026-10-01 | 2026-10-01 | SUPPORTED |

Evidence:
- **distribution_amount** = 0.53 (QUOTATION, REGULATOR)
  - published: 2026-07-29
  - url: https://www.sec.gov/Archives/edgar/data/21344/000162828026050503/ko-20260703.htm
  - quote: Our Board of Directors approved the Company’s regular quarterly dividend of $0.53 per share at its July 2026 meeting
- **currency** = USD (DERIVATION, REGULATOR)
  - published: 2026-07-29
  - url: https://www.sec.gov/Archives/edgar/data/21344/000162828026050503/ko-20260703.htm
  - quote: Our Board of Directors approved the Company’s regular quarterly dividend of $0.53 per share at its July 2026 meeting
- **pay_date** = 2026-10-01 (QUOTATION, REGULATOR)
  - published: 2026-07-29
  - url: https://www.sec.gov/Archives/edgar/data/21344/000162828026050503/ko-20260703.htm
  - quote: This dividend is payable on October 1, 2026 to shareowners of record as of the close of business on September 15, 2026
- **record_date** = 2026-09-15 (QUOTATION, REGULATOR)
  - published: 2026-07-29
  - url: https://www.sec.gov/Archives/edgar/data/21344/000162828026050503/ko-20260703.htm
  - quote: This dividend is payable on October 1, 2026 to shareowners of record as of the close of business on September 15, 2026
- **ex_date** = 2026-09-15 (DERIVATION, REGULATOR)
  - published: 2026-07-29
  - url: https://www.sec.gov/Archives/edgar/data/21344/000162828026050503/ko-20260703.htm
  - quote: This dividend is payable on October 1, 2026 to shareowners of record as of the close of business on September 15, 2026

## [P4] KO-2026-09-15-ASOF

- system status: **BLOCKED**  reasons: FUTURE_EVIDENCE_EXCLUDED, NO_EVIDENCE_FOUND, FIELD_MISSING, NON_CRITICAL_MISSING
- current label: constructed
- claim: {'ex_date': '2026-09-15', 'distribution_amount': '0.530', 'currency': 'USD', 'record_date': '2026-09-15', 'pay_date': '2026-10-01'}

| field | claimed | found | status |
|---|---|---|---|
| distribution_amount | 0.530 | None | MISSING |
| currency | USD | None | MISSING |
| ex_date | 2026-09-15 | None | MISSING |
| record_date | 2026-09-15 | None | MISSING |
| pay_date | 2026-10-01 | None | MISSING |

Evidence:
- (no evidence records)

## [P4] KO-2026-09-15-CCY

- system status: **BLOCKED**  reasons: CONFLICTING_EVIDENCE, CURRENCY_MISMATCH
- current label: constructed
- claim: {'ex_date': '2026-09-15', 'distribution_amount': '0.530', 'currency': 'CAD', 'record_date': '2026-09-15', 'pay_date': '2026-10-01'}

| field | claimed | found | status |
|---|---|---|---|
| distribution_amount | 0.530 | 0.53 | SUPPORTED |
| currency | CAD | USD | CONFLICT |
| ex_date | 2026-09-15 | 2026-09-15 | DERIVED |
| record_date | 2026-09-15 | 2026-09-15 | SUPPORTED |
| pay_date | 2026-10-01 | 2026-10-01 | SUPPORTED |

Evidence:
- **distribution_amount** = 0.53 (QUOTATION, REGULATOR)
  - published: 2026-07-29
  - url: https://www.sec.gov/Archives/edgar/data/21344/000162828026050503/ko-20260703.htm
  - quote: Our Board of Directors approved the Company’s regular quarterly dividend of $0.53 per share at its July 2026 meeting
- **currency** = USD (DERIVATION, REGULATOR)
  - published: 2026-07-29
  - url: https://www.sec.gov/Archives/edgar/data/21344/000162828026050503/ko-20260703.htm
  - quote: Our Board of Directors approved the Company’s regular quarterly dividend of $0.53 per share at its July 2026 meeting
- **pay_date** = 2026-10-01 (QUOTATION, REGULATOR)
  - published: 2026-07-29
  - url: https://www.sec.gov/Archives/edgar/data/21344/000162828026050503/ko-20260703.htm
  - quote: This dividend is payable on October 1, 2026 to shareowners of record as of the close of business on September 15, 2026
- **record_date** = 2026-09-15 (QUOTATION, REGULATOR)
  - published: 2026-07-29
  - url: https://www.sec.gov/Archives/edgar/data/21344/000162828026050503/ko-20260703.htm
  - quote: This dividend is payable on October 1, 2026 to shareowners of record as of the close of business on September 15, 2026
- **ex_date** = 2026-09-15 (DERIVATION, REGULATOR)
  - published: 2026-07-29
  - url: https://www.sec.gov/Archives/edgar/data/21344/000162828026050503/ko-20260703.htm
  - quote: This dividend is payable on October 1, 2026 to shareowners of record as of the close of business on September 15, 2026

## [P4] KO-2026-09-15-EXDATE21

- system status: **BLOCKED**  reasons: CONFLICTING_EVIDENCE
- current label: constructed
- claim: {'ex_date': '2026-08-25', 'distribution_amount': '0.530', 'currency': 'USD', 'record_date': '2026-09-15', 'pay_date': '2026-10-01'}

| field | claimed | found | status |
|---|---|---|---|
| distribution_amount | 0.530 | 0.53 | SUPPORTED |
| currency | USD | USD | DERIVED |
| ex_date | 2026-08-25 | 2026-09-15 | CONFLICT |
| record_date | 2026-09-15 | 2026-09-15 | SUPPORTED |
| pay_date | 2026-10-01 | 2026-10-01 | SUPPORTED |

Evidence:
- **distribution_amount** = 0.53 (QUOTATION, REGULATOR)
  - published: 2026-07-29
  - url: https://www.sec.gov/Archives/edgar/data/21344/000162828026050503/ko-20260703.htm
  - quote: Our Board of Directors approved the Company’s regular quarterly dividend of $0.53 per share at its July 2026 meeting
- **currency** = USD (DERIVATION, REGULATOR)
  - published: 2026-07-29
  - url: https://www.sec.gov/Archives/edgar/data/21344/000162828026050503/ko-20260703.htm
  - quote: Our Board of Directors approved the Company’s regular quarterly dividend of $0.53 per share at its July 2026 meeting
- **pay_date** = 2026-10-01 (QUOTATION, REGULATOR)
  - published: 2026-07-29
  - url: https://www.sec.gov/Archives/edgar/data/21344/000162828026050503/ko-20260703.htm
  - quote: This dividend is payable on October 1, 2026 to shareowners of record as of the close of business on September 15, 2026
- **record_date** = 2026-09-15 (QUOTATION, REGULATOR)
  - published: 2026-07-29
  - url: https://www.sec.gov/Archives/edgar/data/21344/000162828026050503/ko-20260703.htm
  - quote: This dividend is payable on October 1, 2026 to shareowners of record as of the close of business on September 15, 2026
- **ex_date** = 2026-09-15 (DERIVATION, REGULATOR)
  - published: 2026-07-29
  - url: https://www.sec.gov/Archives/edgar/data/21344/000162828026050503/ko-20260703.htm
  - quote: This dividend is payable on October 1, 2026 to shareowners of record as of the close of business on September 15, 2026

## [P4] KO-2026-09-15-EXDATE40

- system status: **BLOCKED**  reasons: CONFLICTING_EVIDENCE
- current label: constructed
- claim: {'ex_date': '2026-08-06', 'distribution_amount': '0.530', 'currency': 'USD', 'record_date': '2026-09-15', 'pay_date': '2026-10-01'}

| field | claimed | found | status |
|---|---|---|---|
| distribution_amount | 0.530 | 0.53 | SUPPORTED |
| currency | USD | USD | DERIVED |
| ex_date | 2026-08-06 | 2026-09-15 | CONFLICT |
| record_date | 2026-09-15 | 2026-09-15 | SUPPORTED |
| pay_date | 2026-10-01 | 2026-10-01 | SUPPORTED |

Evidence:
- **distribution_amount** = 0.53 (QUOTATION, REGULATOR)
  - published: 2026-07-29
  - url: https://www.sec.gov/Archives/edgar/data/21344/000162828026050503/ko-20260703.htm
  - quote: Our Board of Directors approved the Company’s regular quarterly dividend of $0.53 per share at its July 2026 meeting
- **currency** = USD (DERIVATION, REGULATOR)
  - published: 2026-07-29
  - url: https://www.sec.gov/Archives/edgar/data/21344/000162828026050503/ko-20260703.htm
  - quote: Our Board of Directors approved the Company’s regular quarterly dividend of $0.53 per share at its July 2026 meeting
- **pay_date** = 2026-10-01 (QUOTATION, REGULATOR)
  - published: 2026-07-29
  - url: https://www.sec.gov/Archives/edgar/data/21344/000162828026050503/ko-20260703.htm
  - quote: This dividend is payable on October 1, 2026 to shareowners of record as of the close of business on September 15, 2026
- **record_date** = 2026-09-15 (QUOTATION, REGULATOR)
  - published: 2026-07-29
  - url: https://www.sec.gov/Archives/edgar/data/21344/000162828026050503/ko-20260703.htm
  - quote: This dividend is payable on October 1, 2026 to shareowners of record as of the close of business on September 15, 2026
- **ex_date** = 2026-09-15 (DERIVATION, REGULATOR)
  - published: 2026-07-29
  - url: https://www.sec.gov/Archives/edgar/data/21344/000162828026050503/ko-20260703.htm
  - quote: This dividend is payable on October 1, 2026 to shareowners of record as of the close of business on September 15, 2026

## [P4] KO-2026-09-15-EXDATE7

- system status: **BLOCKED**  reasons: CONFLICTING_EVIDENCE
- current label: constructed
- claim: {'ex_date': '2026-09-22', 'distribution_amount': '0.530', 'currency': 'USD', 'record_date': '2026-09-15', 'pay_date': '2026-10-01'}

| field | claimed | found | status |
|---|---|---|---|
| distribution_amount | 0.530 | 0.53 | SUPPORTED |
| currency | USD | USD | DERIVED |
| ex_date | 2026-09-22 | 2026-09-15 | CONFLICT |
| record_date | 2026-09-15 | 2026-09-15 | SUPPORTED |
| pay_date | 2026-10-01 | 2026-10-01 | SUPPORTED |

Evidence:
- **distribution_amount** = 0.53 (QUOTATION, REGULATOR)
  - published: 2026-07-29
  - url: https://www.sec.gov/Archives/edgar/data/21344/000162828026050503/ko-20260703.htm
  - quote: Our Board of Directors approved the Company’s regular quarterly dividend of $0.53 per share at its July 2026 meeting
- **currency** = USD (DERIVATION, REGULATOR)
  - published: 2026-07-29
  - url: https://www.sec.gov/Archives/edgar/data/21344/000162828026050503/ko-20260703.htm
  - quote: Our Board of Directors approved the Company’s regular quarterly dividend of $0.53 per share at its July 2026 meeting
- **pay_date** = 2026-10-01 (QUOTATION, REGULATOR)
  - published: 2026-07-29
  - url: https://www.sec.gov/Archives/edgar/data/21344/000162828026050503/ko-20260703.htm
  - quote: This dividend is payable on October 1, 2026 to shareowners of record as of the close of business on September 15, 2026
- **record_date** = 2026-09-15 (QUOTATION, REGULATOR)
  - published: 2026-07-29
  - url: https://www.sec.gov/Archives/edgar/data/21344/000162828026050503/ko-20260703.htm
  - quote: This dividend is payable on October 1, 2026 to shareowners of record as of the close of business on September 15, 2026
- **ex_date** = 2026-09-15 (DERIVATION, REGULATOR)
  - published: 2026-07-29
  - url: https://www.sec.gov/Archives/edgar/data/21344/000162828026050503/ko-20260703.htm
  - quote: This dividend is payable on October 1, 2026 to shareowners of record as of the close of business on September 15, 2026

## [P4] KO-2026-09-15-NOPAY

- system status: **INDICATIVE**  reasons: NON_CRITICAL_MISSING
- current label: constructed
- claim: {'ex_date': '2026-09-15', 'distribution_amount': '0.530', 'currency': 'USD', 'record_date': '2026-09-15'}

| field | claimed | found | status |
|---|---|---|---|
| distribution_amount | 0.530 | 0.53 | SUPPORTED |
| currency | USD | USD | DERIVED |
| ex_date | 2026-09-15 | 2026-09-15 | DERIVED |
| record_date | 2026-09-15 | 2026-09-15 | SUPPORTED |
| pay_date | None | None | NOT_CLAIMED |

Evidence:
- **distribution_amount** = 0.53 (QUOTATION, REGULATOR)
  - published: 2026-07-29
  - url: https://www.sec.gov/Archives/edgar/data/21344/000162828026050503/ko-20260703.htm
  - quote: Our Board of Directors approved the Company’s regular quarterly dividend of $0.53 per share at its July 2026 meeting
- **currency** = USD (DERIVATION, REGULATOR)
  - published: 2026-07-29
  - url: https://www.sec.gov/Archives/edgar/data/21344/000162828026050503/ko-20260703.htm
  - quote: Our Board of Directors approved the Company’s regular quarterly dividend of $0.53 per share at its July 2026 meeting
- **pay_date** = 2026-10-01 (QUOTATION, REGULATOR)
  - published: 2026-07-29
  - url: https://www.sec.gov/Archives/edgar/data/21344/000162828026050503/ko-20260703.htm
  - quote: This dividend is payable on October 1, 2026 to shareowners of record as of the close of business on September 15, 2026
- **record_date** = 2026-09-15 (QUOTATION, REGULATOR)
  - published: 2026-07-29
  - url: https://www.sec.gov/Archives/edgar/data/21344/000162828026050503/ko-20260703.htm
  - quote: This dividend is payable on October 1, 2026 to shareowners of record as of the close of business on September 15, 2026
- **ex_date** = 2026-09-15 (DERIVATION, REGULATOR)
  - published: 2026-07-29
  - url: https://www.sec.gov/Archives/edgar/data/21344/000162828026050503/ko-20260703.htm
  - quote: This dividend is payable on October 1, 2026 to shareowners of record as of the close of business on September 15, 2026

## [P4] KO-2026-09-15-PAYDATE

- system status: **BLOCKED**  reasons: CONFLICTING_EVIDENCE
- current label: constructed
- claim: {'ex_date': '2026-09-15', 'distribution_amount': '0.530', 'currency': 'USD', 'record_date': '2026-09-15', 'pay_date': '2026-10-08'}

| field | claimed | found | status |
|---|---|---|---|
| distribution_amount | 0.530 | 0.53 | SUPPORTED |
| currency | USD | USD | DERIVED |
| ex_date | 2026-09-15 | 2026-09-15 | DERIVED |
| record_date | 2026-09-15 | 2026-09-15 | SUPPORTED |
| pay_date | 2026-10-08 | 2026-10-01 | CONFLICT |

Evidence:
- **distribution_amount** = 0.53 (QUOTATION, REGULATOR)
  - published: 2026-07-29
  - url: https://www.sec.gov/Archives/edgar/data/21344/000162828026050503/ko-20260703.htm
  - quote: Our Board of Directors approved the Company’s regular quarterly dividend of $0.53 per share at its July 2026 meeting
- **currency** = USD (DERIVATION, REGULATOR)
  - published: 2026-07-29
  - url: https://www.sec.gov/Archives/edgar/data/21344/000162828026050503/ko-20260703.htm
  - quote: Our Board of Directors approved the Company’s regular quarterly dividend of $0.53 per share at its July 2026 meeting
- **pay_date** = 2026-10-01 (QUOTATION, REGULATOR)
  - published: 2026-07-29
  - url: https://www.sec.gov/Archives/edgar/data/21344/000162828026050503/ko-20260703.htm
  - quote: This dividend is payable on October 1, 2026 to shareowners of record as of the close of business on September 15, 2026
- **record_date** = 2026-09-15 (QUOTATION, REGULATOR)
  - published: 2026-07-29
  - url: https://www.sec.gov/Archives/edgar/data/21344/000162828026050503/ko-20260703.htm
  - quote: This dividend is payable on October 1, 2026 to shareowners of record as of the close of business on September 15, 2026
- **ex_date** = 2026-09-15 (DERIVATION, REGULATOR)
  - published: 2026-07-29
  - url: https://www.sec.gov/Archives/edgar/data/21344/000162828026050503/ko-20260703.htm
  - quote: This dividend is payable on October 1, 2026 to shareowners of record as of the close of business on September 15, 2026

## [P4] MAIN-2026-11-06-OPS

- system status: **BLOCKED**  reasons: AVAILABILITY_UNPROVEN, EVENT_IDENTITY_UNMATCHED, FIELD_MISSING, NON_CRITICAL_MISSING
- current label: scenario_unlabelled
- claim: {'ex_date': '2026-11-06', 'distribution_amount': '0.265', 'currency': 'USD', 'record_date': '2026-11-06', 'pay_date': '2026-11-13'}

| field | claimed | found | status |
|---|---|---|---|
| distribution_amount | 0.265 | None | MISSING |
| currency | USD | None | MISSING |
| ex_date | 2026-11-06 | None | MISSING |
| record_date | 2026-11-06 | None | MISSING |
| pay_date | 2026-11-13 | None | MISSING |

Evidence:
- (no evidence records)

## [P4] NUE-2026-09-30-OPS

- system status: **BLOCKED**  reasons: FUTURE_EVIDENCE_EXCLUDED, EVENT_IDENTITY_UNMATCHED, FIELD_MISSING, NON_CRITICAL_MISSING
- current label: scenario_unlabelled
- claim: {'ex_date': '2026-09-30', 'distribution_amount': '0.560', 'currency': 'USD', 'record_date': '2026-09-30', 'pay_date': '2026-11-10'}

| field | claimed | found | status |
|---|---|---|---|
| distribution_amount | 0.560 | None | MISSING |
| currency | USD | None | MISSING |
| ex_date | 2026-09-30 | None | MISSING |
| record_date | 2026-09-30 | None | MISSING |
| pay_date | 2026-11-10 | None | MISSING |

Evidence:
- (no evidence records)

## [P4] O-2026-10-30-OPS

- system status: **BLOCKED**  reasons: FUTURE_EVIDENCE_EXCLUDED, AVAILABILITY_UNPROVEN, NO_EVIDENCE_FOUND, FIELD_MISSING, NON_CRITICAL_MISSING
- current label: scenario_unlabelled
- claim: {'ex_date': '2026-10-30', 'distribution_amount': '0.2715', 'currency': 'USD', 'record_date': '2026-10-30', 'pay_date': '2026-11-13'}

| field | claimed | found | status |
|---|---|---|---|
| distribution_amount | 0.2715 | None | MISSING |
| currency | USD | None | MISSING |
| ex_date | 2026-10-30 | None | MISSING |
| record_date | 2026-10-30 | None | MISSING |
| pay_date | 2026-11-13 | None | MISSING |

Evidence:
- (no evidence records)

## [P4] PAYX-2026-10-26-OPS

- system status: **BLOCKED**  reasons: AVAILABILITY_UNPROVEN, EVENT_IDENTITY_UNMATCHED, FIELD_MISSING, NON_CRITICAL_MISSING
- current label: scenario_unlabelled
- claim: {'ex_date': '2026-10-26', 'distribution_amount': '1.190', 'currency': 'USD', 'record_date': '2026-10-26', 'pay_date': '2026-11-25'}

| field | claimed | found | status |
|---|---|---|---|
| distribution_amount | 1.190 | None | MISSING |
| currency | USD | None | MISSING |
| ex_date | 2026-10-26 | None | MISSING |
| record_date | 2026-10-26 | None | MISSING |
| pay_date | 2026-11-25 | None | MISSING |

Evidence:
- (no evidence records)

## [P4] PEP-2026-09-04-AMT10

- system status: **BLOCKED**  reasons: EVENT_IDENTITY_UNMATCHED, CONFLICTING_EVIDENCE, FIELD_MISSING, NON_CRITICAL_MISSING
- current label: constructed
- claim: {'ex_date': '2026-09-04', 'distribution_amount': '14.800', 'currency': 'USD', 'record_date': '2026-09-04', 'pay_date': '2026-09-30'}

| field | claimed | found | status |
|---|---|---|---|
| distribution_amount | 14.800 | 1.48 | CONFLICT |
| currency | USD | USD | SUPPORTED |
| ex_date | 2026-09-04 | None | MISSING |
| record_date | 2026-09-04 | None | MISSING |
| pay_date | 2026-09-30 | None | MISSING |

Evidence:
- **distribution_amount** = 1.48 (QUOTATION, REGULATOR)
  - published: 2026-10-08
  - url: https://data.sec.gov/api/xbrl/companyconcept/CIK0000077476/us-gaap/CommonStockDividendsPerShareDeclared.json
  - quote: CommonStockDividendsPerShareDeclared = 1.48 USD/shares for the period 2026-06-14 to 2026-09-05, reported on form 10-Q filed 2026-10-08 (accession 0000077476-26-000048)
- **currency** = USD (QUOTATION, REGULATOR)
  - published: 2026-10-08
  - url: https://data.sec.gov/api/xbrl/companyconcept/CIK0000077476/us-gaap/CommonStockDividendsPerShareDeclared.json
  - quote: CommonStockDividendsPerShareDeclared = 1.48 USD/shares for the period 2026-06-14 to 2026-09-05, reported on form 10-Q filed 2026-10-08 (accession 0000077476-26-000048)

## [P4] PEP-2026-09-04-ASOF

- system status: **BLOCKED**  reasons: NO_EVIDENCE_FOUND, FIELD_MISSING, NON_CRITICAL_MISSING
- current label: constructed
- claim: {'ex_date': '2026-09-04', 'distribution_amount': '1.480', 'currency': 'USD', 'record_date': '2026-09-04', 'pay_date': '2026-09-30'}

| field | claimed | found | status |
|---|---|---|---|
| distribution_amount | 1.480 | None | MISSING |
| currency | USD | None | MISSING |
| ex_date | 2026-09-04 | None | MISSING |
| record_date | 2026-09-04 | None | MISSING |
| pay_date | 2026-09-30 | None | MISSING |

Evidence:
- (no evidence records)

## [P4] PEP-2026-09-04-CCY

- system status: **BLOCKED**  reasons: EVENT_IDENTITY_UNMATCHED, CONFLICTING_EVIDENCE, CURRENCY_MISMATCH, FIELD_MISSING, NON_CRITICAL_MISSING
- current label: constructed
- claim: {'ex_date': '2026-09-04', 'distribution_amount': '1.480', 'currency': 'CAD', 'record_date': '2026-09-04', 'pay_date': '2026-09-30'}

| field | claimed | found | status |
|---|---|---|---|
| distribution_amount | 1.480 | 1.48 | SUPPORTED |
| currency | CAD | USD | CONFLICT |
| ex_date | 2026-09-04 | None | MISSING |
| record_date | 2026-09-04 | None | MISSING |
| pay_date | 2026-09-30 | None | MISSING |

Evidence:
- **distribution_amount** = 1.48 (QUOTATION, REGULATOR)
  - published: 2026-10-08
  - url: https://data.sec.gov/api/xbrl/companyconcept/CIK0000077476/us-gaap/CommonStockDividendsPerShareDeclared.json
  - quote: CommonStockDividendsPerShareDeclared = 1.48 USD/shares for the period 2026-06-14 to 2026-09-05, reported on form 10-Q filed 2026-10-08 (accession 0000077476-26-000048)
- **currency** = USD (QUOTATION, REGULATOR)
  - published: 2026-10-08
  - url: https://data.sec.gov/api/xbrl/companyconcept/CIK0000077476/us-gaap/CommonStockDividendsPerShareDeclared.json
  - quote: CommonStockDividendsPerShareDeclared = 1.48 USD/shares for the period 2026-06-14 to 2026-09-05, reported on form 10-Q filed 2026-10-08 (accession 0000077476-26-000048)

## [P4] PEP-2026-09-04-EXDATE21

- system status: **BLOCKED**  reasons: EVENT_IDENTITY_UNMATCHED, FIELD_MISSING, NON_CRITICAL_MISSING
- current label: constructed
- claim: {'ex_date': '2026-08-14', 'distribution_amount': '1.480', 'currency': 'USD', 'record_date': '2026-09-04', 'pay_date': '2026-09-30'}

| field | claimed | found | status |
|---|---|---|---|
| distribution_amount | 1.480 | 1.48 | SUPPORTED |
| currency | USD | USD | SUPPORTED |
| ex_date | 2026-08-14 | None | MISSING |
| record_date | 2026-09-04 | None | MISSING |
| pay_date | 2026-09-30 | None | MISSING |

Evidence:
- **distribution_amount** = 1.48 (QUOTATION, REGULATOR)
  - published: 2026-10-08
  - url: https://data.sec.gov/api/xbrl/companyconcept/CIK0000077476/us-gaap/CommonStockDividendsPerShareDeclared.json
  - quote: CommonStockDividendsPerShareDeclared = 1.48 USD/shares for the period 2026-06-14 to 2026-09-05, reported on form 10-Q filed 2026-10-08 (accession 0000077476-26-000048)
- **currency** = USD (QUOTATION, REGULATOR)
  - published: 2026-10-08
  - url: https://data.sec.gov/api/xbrl/companyconcept/CIK0000077476/us-gaap/CommonStockDividendsPerShareDeclared.json
  - quote: CommonStockDividendsPerShareDeclared = 1.48 USD/shares for the period 2026-06-14 to 2026-09-05, reported on form 10-Q filed 2026-10-08 (accession 0000077476-26-000048)

## [P4] PEP-2026-09-04-EXDATE40

- system status: **BLOCKED**  reasons: EVENT_IDENTITY_UNMATCHED, FIELD_MISSING, NON_CRITICAL_MISSING
- current label: constructed
- claim: {'ex_date': '2026-07-26', 'distribution_amount': '1.480', 'currency': 'USD', 'record_date': '2026-09-04', 'pay_date': '2026-09-30'}

| field | claimed | found | status |
|---|---|---|---|
| distribution_amount | 1.480 | 1.48 | SUPPORTED |
| currency | USD | USD | SUPPORTED |
| ex_date | 2026-07-26 | None | MISSING |
| record_date | 2026-09-04 | None | MISSING |
| pay_date | 2026-09-30 | None | MISSING |

Evidence:
- **distribution_amount** = 1.48 (QUOTATION, REGULATOR)
  - published: 2026-10-08
  - url: https://data.sec.gov/api/xbrl/companyconcept/CIK0000077476/us-gaap/CommonStockDividendsPerShareDeclared.json
  - quote: CommonStockDividendsPerShareDeclared = 1.48 USD/shares for the period 2026-06-14 to 2026-09-05, reported on form 10-Q filed 2026-10-08 (accession 0000077476-26-000048)
- **currency** = USD (QUOTATION, REGULATOR)
  - published: 2026-10-08
  - url: https://data.sec.gov/api/xbrl/companyconcept/CIK0000077476/us-gaap/CommonStockDividendsPerShareDeclared.json
  - quote: CommonStockDividendsPerShareDeclared = 1.48 USD/shares for the period 2026-06-14 to 2026-09-05, reported on form 10-Q filed 2026-10-08 (accession 0000077476-26-000048)

## [P4] PEP-2026-09-04-EXDATE7

- system status: **BLOCKED**  reasons: EVENT_IDENTITY_UNMATCHED, FIELD_MISSING, NON_CRITICAL_MISSING
- current label: constructed
- claim: {'ex_date': '2026-09-11', 'distribution_amount': '1.480', 'currency': 'USD', 'record_date': '2026-09-04', 'pay_date': '2026-09-30'}

| field | claimed | found | status |
|---|---|---|---|
| distribution_amount | 1.480 | 1.48 | SUPPORTED |
| currency | USD | USD | SUPPORTED |
| ex_date | 2026-09-11 | None | MISSING |
| record_date | 2026-09-04 | None | MISSING |
| pay_date | 2026-09-30 | None | MISSING |

Evidence:
- **distribution_amount** = 1.48 (QUOTATION, REGULATOR)
  - published: 2026-10-08
  - url: https://data.sec.gov/api/xbrl/companyconcept/CIK0000077476/us-gaap/CommonStockDividendsPerShareDeclared.json
  - quote: CommonStockDividendsPerShareDeclared = 1.48 USD/shares for the period 2026-06-14 to 2026-09-05, reported on form 10-Q filed 2026-10-08 (accession 0000077476-26-000048)
- **currency** = USD (QUOTATION, REGULATOR)
  - published: 2026-10-08
  - url: https://data.sec.gov/api/xbrl/companyconcept/CIK0000077476/us-gaap/CommonStockDividendsPerShareDeclared.json
  - quote: CommonStockDividendsPerShareDeclared = 1.48 USD/shares for the period 2026-06-14 to 2026-09-05, reported on form 10-Q filed 2026-10-08 (accession 0000077476-26-000048)

## [P4] PEP-2026-09-04-NOPAY

- system status: **BLOCKED**  reasons: EVENT_IDENTITY_UNMATCHED, FIELD_MISSING, NON_CRITICAL_MISSING
- current label: constructed
- claim: {'ex_date': '2026-09-04', 'distribution_amount': '1.480', 'currency': 'USD', 'record_date': '2026-09-04'}

| field | claimed | found | status |
|---|---|---|---|
| distribution_amount | 1.480 | 1.48 | SUPPORTED |
| currency | USD | USD | SUPPORTED |
| ex_date | 2026-09-04 | None | MISSING |
| record_date | 2026-09-04 | None | MISSING |
| pay_date | None | None | NOT_CLAIMED |

Evidence:
- **distribution_amount** = 1.48 (QUOTATION, REGULATOR)
  - published: 2026-10-08
  - url: https://data.sec.gov/api/xbrl/companyconcept/CIK0000077476/us-gaap/CommonStockDividendsPerShareDeclared.json
  - quote: CommonStockDividendsPerShareDeclared = 1.48 USD/shares for the period 2026-06-14 to 2026-09-05, reported on form 10-Q filed 2026-10-08 (accession 0000077476-26-000048)
- **currency** = USD (QUOTATION, REGULATOR)
  - published: 2026-10-08
  - url: https://data.sec.gov/api/xbrl/companyconcept/CIK0000077476/us-gaap/CommonStockDividendsPerShareDeclared.json
  - quote: CommonStockDividendsPerShareDeclared = 1.48 USD/shares for the period 2026-06-14 to 2026-09-05, reported on form 10-Q filed 2026-10-08 (accession 0000077476-26-000048)

## [P4] PEP-2026-09-04-OPS

- system status: **BLOCKED**  reasons: NO_EVIDENCE_FOUND, FIELD_MISSING, NON_CRITICAL_MISSING
- current label: scenario_unlabelled
- claim: {'ex_date': '2026-09-04', 'distribution_amount': '1.480', 'currency': 'USD', 'record_date': '2026-09-04', 'pay_date': '2026-09-30'}

| field | claimed | found | status |
|---|---|---|---|
| distribution_amount | 1.480 | None | MISSING |
| currency | USD | None | MISSING |
| ex_date | 2026-09-04 | None | MISSING |
| record_date | 2026-09-04 | None | MISSING |
| pay_date | 2026-09-30 | None | MISSING |

Evidence:
- (no evidence records)

## [P4] PEP-2026-09-04-PAYDATE

- system status: **BLOCKED**  reasons: EVENT_IDENTITY_UNMATCHED, FIELD_MISSING, NON_CRITICAL_MISSING
- current label: constructed
- claim: {'ex_date': '2026-09-04', 'distribution_amount': '1.480', 'currency': 'USD', 'record_date': '2026-09-04', 'pay_date': '2026-10-07'}

| field | claimed | found | status |
|---|---|---|---|
| distribution_amount | 1.480 | 1.48 | SUPPORTED |
| currency | USD | USD | SUPPORTED |
| ex_date | 2026-09-04 | None | MISSING |
| record_date | 2026-09-04 | None | MISSING |
| pay_date | 2026-10-07 | None | MISSING |

Evidence:
- **distribution_amount** = 1.48 (QUOTATION, REGULATOR)
  - published: 2026-10-08
  - url: https://data.sec.gov/api/xbrl/companyconcept/CIK0000077476/us-gaap/CommonStockDividendsPerShareDeclared.json
  - quote: CommonStockDividendsPerShareDeclared = 1.48 USD/shares for the period 2026-06-14 to 2026-09-05, reported on form 10-Q filed 2026-10-08 (accession 0000077476-26-000048)
- **currency** = USD (QUOTATION, REGULATOR)
  - published: 2026-10-08
  - url: https://data.sec.gov/api/xbrl/companyconcept/CIK0000077476/us-gaap/CommonStockDividendsPerShareDeclared.json
  - quote: CommonStockDividendsPerShareDeclared = 1.48 USD/shares for the period 2026-06-14 to 2026-09-05, reported on form 10-Q filed 2026-10-08 (accession 0000077476-26-000048)

## [P4] PG-2026-10-23-OPS

- system status: **BLOCKED**  reasons: NO_EVIDENCE_FOUND, FIELD_MISSING, NON_CRITICAL_MISSING
- current label: scenario_unlabelled
- claim: {'ex_date': '2026-10-23', 'distribution_amount': '1.0885', 'currency': 'USD', 'record_date': '2026-10-23', 'pay_date': '2026-11-16'}

| field | claimed | found | status |
|---|---|---|---|
| distribution_amount | 1.0885 | None | MISSING |
| currency | USD | None | MISSING |
| ex_date | 2026-10-23 | None | MISSING |
| record_date | 2026-10-23 | None | MISSING |
| pay_date | 2026-11-16 | None | MISSING |

Evidence:
- (no evidence records)

## [P4] SYY-2026-10-02-OPS

- system status: **BLOCKED**  reasons: AVAILABILITY_UNPROVEN, NO_EVIDENCE_FOUND, FIELD_MISSING, NON_CRITICAL_MISSING
- current label: scenario_unlabelled
- claim: {'ex_date': '2026-10-02', 'distribution_amount': '0.550', 'currency': 'USD', 'record_date': '2026-10-02', 'pay_date': '2026-10-23'}

| field | claimed | found | status |
|---|---|---|---|
| distribution_amount | 0.550 | None | MISSING |
| currency | USD | None | MISSING |
| ex_date | 2026-10-02 | None | MISSING |
| record_date | 2026-10-02 | None | MISSING |
| pay_date | 2026-10-23 | None | MISSING |

Evidence:
- (no evidence records)

## [P4] VZ-2026-10-09-OPS

- system status: **BLOCKED**  reasons: NO_EVIDENCE_FOUND, FIELD_MISSING, NON_CRITICAL_MISSING
- current label: scenario_unlabelled
- claim: {'ex_date': '2026-10-09', 'distribution_amount': '0.7075', 'currency': 'USD', 'record_date': '2026-10-09', 'pay_date': '2026-11-02'}

| field | claimed | found | status |
|---|---|---|---|
| distribution_amount | 0.7075 | None | MISSING |
| currency | USD | None | MISSING |
| ex_date | 2026-10-09 | None | MISSING |
| record_date | 2026-10-09 | None | MISSING |
| pay_date | 2026-11-02 | None | MISSING |

Evidence:
- (no evidence records)
