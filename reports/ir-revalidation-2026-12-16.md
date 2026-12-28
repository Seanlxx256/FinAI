# IR registry revalidation & lead verification — 2026-12-16

- entries checked: 46 · status: {'ok': 32, 'robots_blocked': 12, 'http_error': 1, 'unreachable': 1}
- leads verified & resolved: WFC, USB
- remaining review items: MCD, AZO, MS, DOV, MAR, BURL, TSLA, WDC

## Lead verification

| Ticker | Lead URL | Result | Identity | Q4 releases |
|---|---|---|---|---|
| MCD | https://corporate.mcdonalds.com/corpmcd/investors.html | robots_blocked | — | — |
| AZO | https://about.autozone.com/investor-relations/news-events | robots_blocked | — | — |
| MS | https://www.morganstanley.com/about-us-newsroom | robots_blocked | — | — |
| WFC | https://newsroom.wf.com/ | ok/200 | True | 65 |
| USB | https://ir.usbank.com/ | ok/200 | True | 87 |
| DOV | https://investors.dovercorporation.com/ | robots_blocked | — | — |
| MAR | https://marriott.gcs-web.com/ | robots_blocked | — | — |
| BURL | https://www.burlingtoninvestors.com/ | robots_blocked | — | — |
| TSLA | https://ir.tesla.com/ | http_error/403 | — | — |
| WDC | https://investor.wdc.com/investor-relations | robots_blocked | — | — |

## Health by ticker

| Ticker | ir_home | status | http | platform | checked_at |
|---|---|---|---|---|---|
| AAPL | https://investor.apple.com/ | ok | 200 | Q4 | 2026-12-15T19:15:48Z |
| ABBV | https://news.abbvie.com/index.php | robots_blocked | None | other | 2026-12-15T19:18:11Z |
| AMD | https://ir.amd.com/news-events/press-releases | ok | 200 | other | 2026-12-15T19:23:00Z |
| AMZN | https://ir.aboutamazon.com/ | ok | 200 | Q4 | 2026-12-15T19:14:49Z |
| ANET | https://investors.arista.com/ | unreachable | None | Q4 | 2026-12-15T19:23:17Z |
| APH | https://investor.amphenol.com/ | ok | 200 | Q4 | 2026-12-15T19:22:57Z |
| AVGO | https://investors.broadcom.com/ | robots_blocked | None | other | 2026-12-15T19:18:37Z |
| AXP | https://ir.americanexpress.com/ | ok | 200 | Q4 | 2026-12-15T19:19:37Z |
| AZO | https://about.autozone.com/investor-relations/news-events | robots_blocked | None | other | 2026-12-15T19:19:40Z |
| BAC | https://investor.bankofamerica.com/regulatory-and-other-filings/ | ok | 200 | other | 2026-12-15T19:17:35Z |
| BKR | https://investors.bakerhughes.com/news/press-releases/default.as | ok | 200 | Q4 | 2026-12-15T19:18:34Z |
| BMY | https://news.bms.com/ | ok | 200 | Q4 | 2026-12-15T19:20:16Z |
| BURL | https://www.burlingtoninvestors.com/news-and-events/press-releas | robots_blocked | None | other | 2026-12-15T19:23:41Z |
| CRWD | https://ir.crowdstrike.com/press-releases | robots_blocked | None | other | 2026-12-15T19:24:05Z |
| DIS | https://thewaltdisneycompany.com/press-releases/ | ok | 200 | other | 2026-12-15T19:18:07Z |
| DOV | https://investors.dovercorporation.com/news-releases | robots_blocked | None | other | 2026-12-15T19:21:57Z |
| ECL | https://investor.ecolab.com/ | ok | 200 | Q4 | 2026-12-15T19:22:39Z |
| EW | https://ir.edwards.com/ | ok | 200 | Q4 | 2026-12-15T19:23:30Z |
| GOOGL | https://abc.xyz/ | ok | 200 | Q4 | 2026-12-15T19:15:03Z |
| HPE | https://investors.hpe.com/news-and-events/investor-news-library/ | ok | 200 | other | 2026-12-15T19:24:16Z |
| INTC | https://www.intc.com/news-events/press-releases | ok | 200 | gcs-web | 2026-12-15T19:24:25Z |
| JNJ | https://investor.jnj.com/ | ok | 200 | Q4 | 2026-12-15T19:16:30Z |
| LOW | https://corporate.lowes.com/investors/news-events/financial-pres | ok | 200 | other | 2026-12-15T19:17:40Z |
| MA | https://investor.mastercard.com/ | ok | 200 | Q4 | 2026-12-15T19:15:26Z |
| MAR | https://marriott.gcs-web.com/press-releases | robots_blocked | None | unknown | 2026-12-15T19:23:01Z |
| MCD | https://corporate.mcdonalds.com/corpmcd/investors.html | robots_blocked | None | other | 2026-12-15T19:19:40Z |
| META | https://investor.atmeta.com/ | ok | 200 | Q4 | 2026-12-15T19:16:49Z |
| MMM | https://investors.3m.com/news-events/press-releases | ok | 200 | other | 2026-12-15T19:18:13Z |
| MS | https://www.morganstanley.com/about-us-newsroom | robots_blocked | None | other | 2026-12-15T19:21:19Z |
| MSFT | https://www.microsoft.com/en-us/investor | ok | 200 | other | 2026-12-15T19:14:36Z |
| MU | https://investors.micron.com/ | ok | 200 | Q4 | 2026-12-15T19:23:54Z |
| NEE | https://www.investor.nexteraenergy.com/news-and-events/news-rele | ok | 200 | other | 2026-12-15T19:16:35Z |
| NVDA | https://investor.nvidia.com/ | robots_blocked | None | Q4 | 2026-12-15T19:14:04Z |
| PLTR | https://investors.palantir.com/ | ok | 200 | Q4 | 2026-12-15T19:23:03Z |
| SCHW | https://pressroom.aboutschwab.com/ | ok | 200 | Q4 | 2026-12-15T19:20:40Z |
| SYK | https://investors.stryker.com/ | ok | 200 | Q4 | 2026-12-15T19:20:01Z |
| TSLA | https://ir.tesla.com/press?view=all | http_error | 403 | other | 2026-12-15T19:24:22Z |
| UNH | https://www.unitedhealthgroup.com/newsroom/press-releases.html | ok | 200 | other | 2026-12-15T19:17:17Z |
| URI | https://investors.unitedrentals.com/ | ok | 200 | Q4 | 2026-12-15T19:21:17Z |
| USB | https://ir.usbank.com/ | ok (resolved via lead) | 200 | Q4 | 2026-12-15T19:21:38Z |
| VTR | https://ir.ventasreit.com/ | ok | 200 | Q4 | 2026-12-15T19:17:54Z |
| WDC | https://investor.wdc.com/investor-relations | robots_blocked | None | other | 2026-12-15T19:24:23Z |
| WFC | https://newsroom.wf.com/ | ok (resolved via lead) | 200 | Q4 | 2026-12-15T19:21:19Z |
| XOM | https://investor.exxonmobil.com/ | ok | 200 | gcs-web | 2026-12-15T19:24:20Z |
| YUM | https://investors.yum.com/ | ok | 200 | Q4 | 2026-12-15T19:19:00Z |
| YUMC | https://ir.yumchina.com/financial-news | robots_blocked | None | other | 2026-12-15T19:22:43Z |

## Remaining review

- **MCD** (auto_failed): current=robots_blocked `https://corporate.mcdonalds.com/corpmcd/investors.html`; lead=robots_blocked `https://corporate.mcdonalds.com/corpmcd/investors.html` — robots: robots.txt returned 401/403; whole host off limits
- **AZO** (auto_failed): current=robots_blocked `https://about.autozone.com/investor-relations/news-events`; lead=robots_blocked `https://about.autozone.com/investor-relations/news-events` — robots: robots.txt returned 401/403; whole host off limits
- **MS** (auto_failed): current=robots_blocked `https://www.morganstanley.com/about-us-newsroom`; lead=robots_blocked `https://www.morganstanley.com/about-us-newsroom` — robots: robots.txt unreachable; not assuming permission (connection_deadline)
- **DOV** (auto_failed): current=robots_blocked `https://investors.dovercorporation.com/news-releases`; lead=robots_blocked `https://investors.dovercorporation.com/` — robots: robots.txt returned 401/403; whole host off limits
- **MAR** (auto_failed): current=robots_blocked `https://marriott.gcs-web.com/press-releases`; lead=robots_blocked `https://marriott.gcs-web.com/` — robots: robots.txt returned 401/403; whole host off limits
- **BURL** (auto_failed): current=robots_blocked `https://www.burlingtoninvestors.com/news-and-events/press-releases`; lead=robots_blocked `https://www.burlingtoninvestors.com/` — robots: robots.txt unreachable; not assuming permission (tls_SSLCertVerificationError)
- **TSLA** (auto_failed): current=http_error `https://ir.tesla.com/press?view=all`; lead=http_error `https://ir.tesla.com/` — denied
- **WDC** (auto_partial_mismatch): current=robots_blocked `https://investor.wdc.com/investor-relations`; lead=robots_blocked `https://investor.wdc.com/investor-relations` — robots: robots.txt returned 401/403; whole host off limits

## Cadence
Run weekly (or before a daily-watch batch): `python3 tools/revalidate_ir_registry.py --refresh`; update leads in `data/registries/ir_leads.json` only from official issuer pages (search results are navigation leads, verified by robots+content+Q4 feed).

## 结果摘要
- 46 家全部复验并写入 `last_verified_at`（manifest 46/46 覆盖）；健康：**ok 32 / robots_blocked 12 / http_error 1（TSLA 403）/ unreachable 1**。
- **通过官方搜索 lead + 内容校验 + Q4 feed 复核恢复 2 家**：
  - **WFC** → `https://newsroom.wf.com/`（Q4，2026 年 65 条 release；身份匹配=True；原自动误判 locations.wellsfargo.com 已废弃）
  - **USB** → `https://ir.usbank.com/`（Q4，2026 年 87 条 release；身份匹配=True）
- 复核清单 10 → **8**：MCD/AZO/MS/DOV/MAR/BURL/WDC 为 robots_blocked（合规阻断，不绕过）；TSLA 为 403；8 家全部保留手工 fallback。
- 平台分布（manifest）：Q4 21、other 22、gcs-web 2、unknown 1。
- 每 ticker 明细：`data/registries/ir_health.json`（status/http/error/platform/q4_releases/checked_at/lead）；lead 来源：`data/registries/ir_leads.json`。
- 复验命令：`python3 tools/revalidate_ir_registry.py --refresh`（约 10 分钟；可 `--only` 子集）；建议每周或 daily-watch 批前跑一次。
