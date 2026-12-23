# 证据索引（7h 任务，2026-12-16）

> 每个对外数字对应的产物、校验方式与限制。最终回归：`reports/final-regression-2026-12-16.md`（20/20 PASS）。

## 1. 核心指标
| 指标 | 数值 | 产物 / 证据 | 校验 |
|---|---|---|---|
| Webapp 总行数 / 通过 | **80 行（US 60 + CA 20）/ overall 67** | `webapp/data.json`、`data.js`、`index.html` | `final_regression.py` 检查 rows/overall；`node webapp/export.test.cjs` |
| US 股息 | **36/40**（DOV、LOW-08-28、MAR、MCD WAF/不可达） | `/tmp/full40_auto/results.json` → `reports/run-snapshot-2026-12-16/dividend-results.json`；`reports/full40-auto-2026-12-15.md` | final regression 校验 40 题/36 通过/4 预期失败；**LLM 429 未重跑**，R0 基线 |
| US 非股息 PIT（20 题） | **family 20/20 · PIT 18/18 · full 12/20**（2 na） | `reports/non-dividend-pit-results.jsonl`、`reports/non-dividend-pit-composed-manifest.json` | final regression 校验计数；`tests/test_pit_roles.py`；**组合 provenance**（R11 全量 19 + R12 EW + NVDA alias） |
| 加拿大 GT | **19/20 verified**（ATD blocked） | `data/canada-gt-draft.json`、`data/canada-dividend-evidence.jsonl`、`reports/canada-dividends-2026-12-16.md` | R15 全量重跑与之前逐字节一致；final regression 校验 |
| 加拿大扩展验证（20→40 家） | 新增 20 家：**GT 18 verified / 2 blocked；runner 18/18**；合计 **37 GT / 37 runner**；关 TMX hint 25/37（67.6%）；盲公告日 37/37；**11/18 新公司 USD，WCN 修正为 USD** | `data/canada-expanded-gt.json`、`data/canada-expanded-evidence.jsonl`、`reports/canada-expanded-validation-2026-12-16.md`、`reports/canada-expanded-2026-12-16/ablation-summary.json` | 新样本开发验证（非未调参 holdout）；`tests/test_canada_expansion.py` |
| 加拿大 runner | **19/19 core + all-fields PASS** | `reports/canada-runner-results.jsonl`、`reports/canada-runner-2026-12-16.md` | final regression 校验 19 行全 pass；`tests/test_canada_runner.py` |
| 每日 watcher | BMY/CRWD 两日演示 + 同日 rerun events=0 | `reports/daily-watch-demo-2026-12-16/`、`data/daily_watch/`、`docs/daily-watch-runbook.md` | demo ledger；R15 规则模式复跑（4 events → 0 events, skipped_sec=9/skipped_q4=20）；`tests/test_daily_watch.py` |
| IR registry | **46/46 last_verified**；review **10→8**；WFC/USB lead-verified Q4 | `data/registries/ir_health.json`、`ir_merge_manifest.json`、`ir_review.json`、`ir_leads.json`、`reports/ir-revalidation-2026-12-16.md` | final regression 校验；`tests/test_ir_revalidation.py` |
| LLM 429 事故 | 04:35–05:50+ mini/sol 429；组合结果替代干净重跑 | `reports/llm-429-incident-2026-12-16.md`、`reports/non-dividend-pit-composed-manifest.json` | 每行 composition provenance；ops 告警；未把降级跑数当成绩 |
| Ops / 成本 | 242 calls · 453,966 tokens · **$0.7284**（$0.0091/case） | `data/ops/latest.json`、`reports/ops-2026-12-16.md` | final regression + `tests/test_ops_report.py` |
| 快照 | ~587 KB (<2MB) | `reports/run-snapshot-2026-12-16/`（含 manifest/sha256） | final regression 校验 sha256 与大小 |
| 英语市场试点（AU+HK） | 6 GT v2 事件；full **6/6**；**纯 T1-F 4/6、T1-F+T1-D 6/6、T1-F+T3 6/6、T3-only 2/6**；**26/26 引用精确子串**；无 T2/LLM；HK book-close ex 例外、SHK AGM 生命周期、BHP 99c=USD 陷阱、HSBC 双上市/多币种 | `data/markets/english-pilot-gt.json`、`data/markets/english-pilot-evidence.jsonl`、`reports/english-markets-pilot-2026-12-16.md`、`reports/english-pilot-runner-2026-12-16.md`、`reports/english-pilot-2026-12-16/`、`data/markets/english-pilot-source-health.json` | `tools/english_market_evidence.py`、`tools/run_english_dividends.py`、`tools/verify_english_gt.py`、`tests/test_english_markets.py`；final regression 22/22 |
| CA11 follow-up evidence recovery（2026-12-18） | BGSF/FF/ABIO exchange-set ex_date + LARK co-declared cash payable date + SITC 2024-07-30 spin-off event；**177/180 = 98.3%**，A/B/C/D **108/69/3/20**；Value 627/633 99.1%、Strict 576/633 91.0%、Status 803/816 98.4%、Fab 5；Event Recall 199/200；CA11 verified 192；All Suites 297/324 | `data/ca11-followup-evidence-2026-12-18.json`、`d2d/ca_followup_reextract.py`、`tools/recover_ca11_followups.py`、`tests/test_ca_followup_reextract.py`、`reports/ca-11-blind-snapshot/{manifest,evaluation,records-200.csv}` | 938 tests OK；final regression 31/31 |
| CA11 M&A source re-extraction（2026-12-18） | 8 条 C→A/B（SPR/IR/COLB/WAFD/CSGP/UNP/BHRB/AFBI）；M&A **22/22 = 100%**（133/133 value）；A/B/C/D **104/68/8/20**、**172/180 = 95.6%**；Value 621/633 98.1%、Strict 570/633 90.0%、Status 798/816 97.8%、Fab 5；CA11 verified 187；All Suites 292/324 | `d2d/ca_merger_reextract.py`、`tools/reextract_ca11_mergers.py`、`tests/test_ca_merger_reextract.py`、`reports/ca-11-blind-snapshot/{manifest,evaluation,records-200.csv}` | 935 tests OK；final regression 31/31 |
| CA11 Regular Cash evidence recovery（2026-12-18） | 5 missed events（AXP/BAC/DOV/MAR/MCD）+ INTC/NEE + DIS second installment；Regular Cash **41/41 = 100%**；Event Recall **198/200 = 99.0%**；A/B/C/D **98/66/16/20**、**164/180 = 91.1%**；Value 603/633 95.3%、Strict 554/633 87.5%、Status 789/816 96.7%、Fab 5；CA11 verified 179；All Suites 284/324 | `data/ca11-regular-cash-evidence-2026-12-18.json`、`d2d/ca_regular_cash_reextract.py`、`tools/recover_ca11_regular_cash.py`、`tests/test_ca_regular_cash_reextract.py`、`reports/ca-11-blind-snapshot/{manifest,evaluation,records-200.csv}` | 927 tests OK；final regression 31/31 |
| CA11 Stock Split source re-extraction（2026-12-18） | 11 条 C→A/B（YOSH/LMED/COKE/LRCX/CSPI/TNFA/SGN/AEMD/DFLI/OGEN/HBIA）；Split **19/20 = 95.0%**；A/B/C/D **90/66/24/20**、**156/180 = 86.7%**；Value 578/633 91.3%、Strict 543/633 85.8%、Status 766/816 93.9%、Fab 5；CA11 verified 171；All Suites 276/324 | `d2d/ca_split_reextract.py`、`tools/reextract_ca11_splits.py`、`tests/test_ca_split_reextract.py`、`reports/ca-11-blind-snapshot/{manifest,evaluation,records-200.csv}` | 922 tests OK；final regression 31/31 |
| CA11 non-Rights source re-extraction（2026-12-18） | 9 条 C→A/B（OPY/ZYME/VGAS/UUU/CLRO/GREH/ILMN/SITC-u1/APH）；A/B/C/D **79/66/35/20**、**145/180 = 80.6%**；Value 564/633 89.1%、Strict 529/633 83.6%、Status 762/816 93.4%、Fab 5；CA11 verified 160；All Suites 265/324 | `d2d/ca_source_reextract.py`、`tools/reextract_ca11_sources.py`、`tests/test_ca_source_reextract.py`、`reports/ca-11-blind-snapshot/{manifest,evaluation,records-200.csv}` | 914 tests OK；final regression 31/31 |
| CA11 Rights source re-extraction（2026-12-18） | Rights 10/11 C→A/B（`CA-rights-01/01-later/02/03/04/06/07/08/09/10`；05 仍 C）；A/B/C/D **73/63/44/20**、**136/180 = 75.6%**；Value 551/633 87.0%、Strict 517/633 81.7%、Status 751/816 92.0%、Fab 6；CA11 verified 151；All Suites 256/324 | `d2d/ca_rights_reextract.py`、`tools/reextract_ca11_rights.py`、`tests/test_ca_rights_reextract.py`、`reports/ca-11-blind-snapshot/{manifest,evaluation,records-200.csv}` | 908 tests OK；final regression 31/31 |
| CA11 post-normalization baseline（2026-12-18） | 无新模型调用：3 条 M&A 证据补全 + ratio/approx 归一 → 5 条 C→A/B；A/B/C/D **72/54/54/20**、**126/180 = 70.0%**；Value 536/633 84.7%、Strict 504/633 79.6%、Status 745/816 91.3%、Fab 7；CA11 verified 141；All Suites 246/324 | `d2d/ca_prediction_repair.py`、`tools/normalize_ca11_snapshot.py`、`tools/sync_ca11_records.py`、`reports/ca-11-blind-snapshot/{manifest,evaluation,records-200.csv}`、`docs/ca-required-completeness-scoring-20261218.md` | 900 tests OK；final regression 31/31 |
| CA11 completeness + holdout auto-IR（2026-12-18） | CA11 主正确率 A/B/C/D = 69/52/59/20 → **121/180 = 67.2%**（D 排除）；holdout auto-IR **14/20**（+CAT/LMT/MDT/UNP；BLK/SO transient robots 403；离线缓存验证可恢复）；All Suites verified 241/324 | `docs/ca-required-completeness-scoring-20261218.md`、`reports/us-dividend-holdout-20-2026-12-16.md` §10、`reports/us-dividend-holdout-20-auto-results.json`、`tools/sanitize_auto_ir_registry.py`、`webapp/preview-holdout.png` | 892 tests OK；final regression 31/31 |
| Webapp All Suites（324 cases） | 新增 Canada Expanded 18（18/18）、English Pilot 6（6/6 + tier ablation）、US Holdout-20（auto 12/20 vs registry-off 5/20）；All Suites 324 行默认视图；AU/HK；导出/ops/回归同步 | `data/webapp.json`/`webapp/data.json`、`data/us-dividend-holdout-20-basis.json`、`webapp/build_data.py`、`app.js`、`tests/test_webapp_all_suites.py`、`webapp/preview-all-suites.png` | 875 tests OK；final regression 30/30 |
| Agent 默认自动 web search（R34） | agent + 未指定 `--web-search` → auto：OpenAI（模型支持）> Brave（key）> 明确报错；`--web-search off` 可关；rules/baseline auto=off；batch runner 传参不再硬编码 off；OpenAI 预算自动预留 | `tools/run_independent_discovery.py`、`tools/run_incident_tasks.py` | `tests/test_web_search_defaults.py`；final regression 29/29 |
| Currency 严格口径 + confidence 修正（R33） | 40题通过36：currency explicit 11 / symbol 20 / evidence 5；ex explicit 5 / T+1 31；仅 BAC/NEE 双显式；strict explicit-only core6 **2/40** vs contract 36/40；webapp confidence 推导封顶 4/5（avg 4.6→3.75）；无依据不推断 currency | `tools/run_incident_tasks.py`、`webapp/build_data.py`、`app.js`、`index.html`、`webapp/data.json`、`reports/run-snapshot-2026-12-16/`、`reports/us-dividend-core6-2026-12-16.md` §9 | `tests/test_us_dividend_core6.py` CurrencyRigorTests；final regression 29/29 |
| US holdout-20（未见发行人；registry-off + auto-IR/Q4） | registry-off（仅SEC）**5/20=25%**；auto-IR/Q4（SEC年报→自动IR/Q4，无手工lead）**12/20=60%**（恢复7题：BLK/GIS/MO/PCAR/QCOM/SO/UPS）；announcement/amount/currency 20/20，record/pay/ex 12/20；剩余8题全缺日期三元组（自动IR错页/403/Q4未直连）；~2min vs ~16.2min vs 40题~30min；队列冻结、GT官方SEC/IR | `data/us-dividend-holdout-20-*`、`auto_sources.json`、`auto_registry/ir_merged.json`、`reports/us-dividend-holdout-20-2026-12-16.md` §8、`reports/us-dividend-holdout-20-auto-results.json`、`tools/build_us_dividend_holdout_20.py` | `tests/test_us_dividend_holdout20.py`；final regression 28/28 |
| Webapp core6 更新 + 表格 UX | 快照切到 core6 rules-only 36/40；核心字段（Announcement/Ex-date/Record/Pay/Amount/Currency）主表可见；展开行含证据/GT/模型/notes；无触控板优化（顶部←→、Shift+滚轮、方向键、sticky Ticker、1024 一屏）；CSV/HTML/XLSX 加 Ex-date/Record/Currency；80 行/67 通过 | `webapp/data.json`、`reports/run-snapshot-2026-12-16/`、`webapp/app.js`、`index.html`、`styles.css`、`export.js`、`build_data.py`、`webapp/preview-core6-*.png` | export tests；final regression 26/26 |
| 美股 40 题 core6（ex_date+currency） | GT 40/40 补 ex_date（T+1 推导）/USD 并升 core；旧 agent core4 36→core6 **33/40**；新一轮 rules-only **36/40**（初始 29/40 + 证据推导；失败仍 DOV/LOW-08-28/MAR/MCD）；optional 8/10 | `data/ground-truth.sqlite`、`data/us-dividend-core6-gt.csv`、`data/us-dividend-core6-backfill.json`、`reports/us-dividend-core6-2026-12-16.md`、`reports/us-dividend-core6-rules-results.json`、`reports/us-dividend-core6-rescore-old-full40.json` | `tests/test_us_dividend_core6.py`；final regression 25/25 |
| T1–T3 逐市场可行性（25 市场） | T1 拆 T1-F/T1-D/T2/T3；路径 A=5、A-key=1、B=11、C=8；IE OAM API、FR AMF API、IT/NZ/TW 交易所结构化表、KR OpenDART、JP TDnet 阻断、GB TLS 修正等 | `docs/t1-t3-market-feasibility.md`、`data/markets/t1-t3-playbook.csv`、`data/markets/t1-t3-source-health.json` | `tests/test_t1_t3_playbook.py`；final regression 23/23 |
| 多市场深度研究/playbook | 25 市场 ex/record 偏移、审批制度、频率、币种/单位、双上市/ADR、语言、来源/T2 差异与复用方案 | `docs/market-reuse-deep-research.md`、`data/markets/market-playbooks.csv`、`data/markets/markets.json` | `tests/test_markets.py`；final regression 多市场检查 |
| 多市场扩展基础 | 25 市场/28 RIC suffix；75 种子；T1 可达 21/25（DK/FI/GB/TW 0）；GT schema + RIC 工具 + 来源探测 | `data/markets/*`、`tools/market_registry.py`、`tools/probe_market_sources.py`、`docs/market-expansion-plan.md`、`reports/market-expansion-foundation-2026-12-16.md` | `tests/test_markets.py`；final regression 新增 1 项 |
| 回归门 | **20/20**（+ 多市场检查 → 21/21） | `reports/final-regression-2026-12-16.md`、`tools/final_regression.py` | 一键复跑 `python3 tools/final_regression.py` |

## 2. 关键实现文件
- PIT：`tools/run_ca_pit.py`、`d2d/sources/ca_extract.py`、`data/non-dividend-ir-leads.json`、`data/pit-field-roles.json`、`data/gt-announcement-overlay.json`、`tools/compose_pit_results.py`、`docs/ca-pit-gt-contract.md`。
- 加拿大：`tools/canada_dividend_evidence.py`、`tools/run_canada_dividends.py`、`data/canada-ir-leads.json`、`data/canada-dividend-evidence.jsonl`、`data/canada-gt-draft.json`。
- watcher：`tools/ca_daily_watch.py`、`tools/run_daily_watch.sh`、`docs/daily-watch-runbook.md`。
- IR：`tools/revalidate_ir_registry.py`、`data/registries/*`、`reports/ir-revalidation-2026-12-16.md`。
- Ops/回归：`tools/ca_ops_report.py`、`tools/run_ops_report.sh`、`docs/ops-runbook.md`、`tools/final_regression.py`。
- Webapp：`webapp/build_data.py`、`webapp/app.js`、`webapp/export.js`、`webapp/data.{json,js}`、`reports/ca-evidence-readable-sample.{csv,xlsx}`、`reports/ca-evidence-email-sample.html`。

## 3. 复现命令
```bash
cd /Users/slxx256/Desktop/QIS/runs/model-local/combined-ca
python3 -m unittest discover -s tests && node webapp/export.test.cjs
python3 tools/ca_ops_report.py
python3 tools/final_regression.py
# LLM 配额恢复后（替换组合 PIT 并刷新）：
# set -a; . ./.env.ca-evidence; set +a
# python3 tools/run_ca_pit.py --forward-days 60 --out reports/non-dividend-pit-results.jsonl
# python3 tools/refresh_webapp.py && python3 tools/ca_ops_report.py && python3 tools/final_regression.py
# 推送（用户执行）：
bash tools/push_webapp.sh
```

## 4. 已知限制
- LLM 429 导致 PIT 20 题为可审计组合；股息 36/40 为 R0 基线未重跑；EW 公告日/11+1 个 overlay 为人工公告日。
- ATD blocked（无 SEC CIK；corporate robots 401/403；SEDAR+ TLS/robots 不可达）；8 家 IR robots/WAF blocked 不绕过。
- 无未调参 holdout（dev 已冻结；新增 GT 才作 holdout）；加拿大 TMX ex=record 口径；PIT 的 IR/Q4 仅 Q4 平台 + 官方 lead。
