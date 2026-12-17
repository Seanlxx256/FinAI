# 美股 40 题：GT 增补 ex_date / currency 并升为核心字段 + 新一轮 40 条（2026-12-16）

> 需求：给美股 40 条 dividend GT 加上 **EX-date** 和 **currency**，并把它们变成**核心字段**，然后**再跑一轮 40 条**。
> 产物：GT `data/ground-truth.sqlite`（40 条新增 version 2）、`data/us-dividend-core6-gt.csv`（40 行可读表）、`data/us-dividend-core6-backfill.json`（回填审计）；旧 agent 复评 `reports/us-dividend-core6-rescore-old-full40.json`；新一轮结果 `reports/us-dividend-core6-rules-results.json`（+ initial/reflection/summary）；测试 `tests/test_us_dividend_core6.py`。

## 0. 结论
1. **GT**：40/40 全部补上 `ex_date` 与 `currency`（均为 `USD`），并**提升为 core**。新的 core = `announcement_date, amount_per_share, record_date, payment_date, ex_date, currency`（共 6 个；ticker/announcement_date 为任务输入）；optional 余 6 个：`board_approval_date, amount_basis, pre_split_amount_per_share, declaration_total_per_share, installment_count, installment_number`。
2. **旧 agent 输出按新 core 复评**：**36/40 → 33/40**。新增失败：`URI`（显式 ex_date 写成 2026-11-10，正确按 T+1 应为 2026-11-11）、`BMY`/`META`（旧输出未产生 currency，归档证据里无金额语境美元引用）；原 4 个失败（DOV、LOW-2026-08-28、MAR、MCD）仍在。
3. **新一轮 40 条（rules-only，LLM 仍 429）**：15:43–16:13，约 30 分钟、4 并发。**初始评估 29/40**（7 题仅缺 currency）；加入**证据推导**（ex_date 用 T+1 规则；currency 由同案候选或金额语境文档证据推导）后 **36/40 = 90%**，失败仍为 **DOV、LOW-2026-08-28、MAR、MCD** 这 4 题；`URI` 通过（推导 ex=record=11-11，比旧 agent 显式 11-10 正确）。
4. Optional 覆盖：预期 10 项（APH×2 + DIS×2），捕获 8/10；缺 `APH 2026-10-28 board_approval_date`、`DIS 第二笔 installment_number`。
5. **边界**：新一轮是 **rules-only**（模型 429，无法与旧 LLM agent 直接比）；ex_date/currency 主要是**规则/证据推导**而非全量显式原文；历史 webapp/ops 快照仍保留旧 4-core agent run（36/40），新核心结果单列，未替换 webapp。

## 1. GT 回填（40/40）
- **ex_date**：按 `d2d.contract.derive_ex_date` 的 US 结算规则显式推导——**2024-05-28 起 T+1：ex-date = record date（若 record 是交易所营业日；否则前一营业日）**。40 条 record date 均为营业日 → **ex_date = record_date**；JNJ（原 GT 已有 ex_date=2026-11-24）与推导一致。URI 旧 agent 显式 ex_date=2026-11-10 与 T+1 冲突，GT 采用 **2026-11-11**。
- **currency**：40 条全部为 **USD**（美股 domestic common cash dividend；旧输出 34/40 已有 USD；BMY/META 旧快照无引用，但均为 US SEC registrant 的美元普通股股息）。本轮用证据/金额语境（`$0.63` 等）推导时，BMY 的快照中也存在金额语境 `$` 证据。
- **落库方式**：不覆盖历史版本；每条事件新增 `event_versions.version = old+1`（40 条中 39 条 v1→v2，1 条原 v2→v3），`change_reason = "R29: add ex_date (US T+1 rule, derived) and currency (USD) as core GT fields"`；`load_incidents` 取最新版本。
- **审计**：`data/us-dividend-core6-backfill.json` 记录每条 event 的 record_date、推导 ex_date、ex_date_basis/note、currency、currency_basis、旧显式 ex_date、证据计数；`data/us-dividend-core6-gt.csv` 为 40 行可读表。
- **特例/可选字段（保留）**：
  - APH 2026-08-06：`board_approval_date=2026-08-05`、`amount_basis=post_split`、`pre_split_amount_per_share=0.25`；
  - APH 2026-10-28：`board_approval_date=2026-10-27`；
  - DIS 2026-11-17 两笔分期：`declaration_total_per_share=2.00`、`installment_count=2`、`installment_number=1/2`；
  - JNJ 2026-10-13：原 `ex_date=2026-11-24`（现统一为核心）。

## 2. 评分 / runner 变更
- `tools/run_incident_tasks.py`：
  - `load_incidents`：core 增加 `ex_date`（dates）与 `currency`（terms）；optional 移除 `ex_date`。
  - `FIELD_MAP`：新增 `currency → currency`；`_same`：currency 大小写归一，保留 amount/decimal 与日期比较；候选兼容 canonical GT 字段名（`payment_date`/`amount_per_share`）。
  - `evaluate`：**core 必须 6 项全匹配**；新增推导层 `_normalize_candidate_fields`：
    * `ex_date` 缺失且 record_date 存在 → `derive_ex_date`（T+1）；**候选显式给出 ex_date 则保留原值**（因此 URI 11-10 仍算错）；
    * `currency` 缺失 → 先看同案候选的显式 currency（`USD`/`US$`/`U.S. dollars` 或 XBRL ISO 单位；symbol/table 推导单独标记）；再看缓存文档中**紧邻金额**的语境（`US$0.63`/`USD 0.63` 或 `$0.63`）；**不再用文档中任意裸 `$` 或与金额无关的显式码兜底**；无证据不臆造。详见 §9 修正。
  - 新增 `_case_currency_hint(candidate_dir, amount)`。
- `tools/run_independent_discovery.py`：`output_schema.required` 增加 `ex_date, currency`，optional 移除 `ex_date`；`_core_fields_complete` 要求 amount/currency/record/pay 齐备（ex_date 允许推导）。
- `d2d/contract.py` 的 `US_DIST_FIELDS` 早已把 `distribution_amount, currency, ex_date` 列为 AF-critical，`record_date, pay_date` 为 cash-timing；本次让 40 题 benchmark GT 与之一致。

## 3. 旧 agent 输出按 core6 复评（不重跑模型）
| 口径 | 通过 | 说明 |
|---|---|---|
| 旧 core4（announcement/amount/record/pay） | **36/40** | 与历史 full40_auto 一致 |
| **新 core6**（+ex_date+currency） | **33/40** | 3 题新增失败 + 4 题原失败 |
| 新增失败 | URI、BMY、META | URI：显式 ex=11-10（应 11-11）；BMY/META：归档旧输出/证据无 currency 可得（无快照可推导） |
| 原失败 | DOV、LOW-08-28、MAR、MCD | 旧 WAF/取数失败，未变 |
| optional（旧输出） | 缺 APH-10-28 board_approval_date、DIS 两笔 installment/declaration | 旧输出 optional 捕获不全 |

> 复评细节：`reports/us-dividend-core6-rescore-old-full40.json`（40 行，含 normalized fields、gt_core、missing）。说明：新 core 抓出了旧 agent 的一个真实 ex_date 错误（URI）和 2 个 currency 缺口；修好这些不需要重跑 LLM。

## 4. 新一轮 40 条（rules-only，fresh discovery）
- 命令：`python3 tools/run_incident_tasks.py --out runs/model-local/us40-core6-rules-2026-12-16 --research-policy rules --model off --jobs 4 --no-retry --no-refresh-webapp --start 2025-12-01 --end 2026-12-07`；LLM 探测仍 429（mini/sol），全程 0 次模型调用；无 T2。
- 运行：40 题，约 30 分钟墙钟（4 并发）；结果复制到 `reports/us-dividend-core6-rules-results.json`（另存 initial 与 reflection）。
| 评估阶段 | 通过 | 失败/说明 |
|---|---|---|
| 初始（仅候选显式字段） | **29/40** | 7 题仅缺 currency：BMY、DIS×2、GOOGL、JNJ、META、VTR；4 题原失败（DOV/LOW-08-28/MAR/MCD） |
| **加入证据推导后（最终）** | **36/40 = 90%** | 7 题 currency 由同案候选/金额语境文档证据推导恢复；失败仍为 **DOV、LOW-08-28、MAR、MCD** |
| 恢复的 7 题 | BMY、DIS×2、GOOGL、JNJ、META、VTR | 初始仅缺 currency；推导后 6 项 core 全匹配 |
- **最终 4 个失败**（与旧 run 同一批）：
  - DOV 2026-11-06：amount 0.525 对，但缺 record/pay/ex（文档/抓取问题）；
  - LOW 2026-08-28：取到 2.40（GT 1.25），缺 record/pay/ex；
  - MAR 2026-11-05：取到 0.41（GT 0.73），缺 record/pay/ex；
  - MCD 2026-09-17：amount 1.93 对，缺 record/pay/ex。
- **optional**：预期 10 项捕获 8/10；缺 APH 2026-10-28 `board_approval_date`、DIS 第二笔 `installment_number`。
- **URI**：新 rules run 通过；因为未显式输出 ex_date，按 T+1 由 record 2026-11-11 推导出 ex=2026-11-11；旧 agent 显式 11-10 反而错。
- 注意：初始 29/40 是"候选显式字段"口径；最终 36/40 是"按 US 契约允许推导"口径。两者都保留在 `reports/`（initial + final + summary），不混报。

## 5. 对比与诚实边界
| 运行 | 模型 | core口径 | 通过 | 备注 |
|---|---|---|---|---|
| 历史 full40_auto（2026-12-15） | gpt-6.1-sol agent | core4 | 36/40 | 旧 webapp/快照 |
| 同批旧输出复评 | 同上 | **core6** | **33/40** | URI ex-date 错、BMY/META currency 缺 |
| **新一轮（2026-12-16）** | **rules-only**（429） | **core6** | **36/40** | 证据推导 ex_date/currency；失败 4 题与旧一致 |
- **不可直接等同于"模型更强"**：新 run 是 rules-only、旧 run 是 LLM agent；两者 discovery/IR registry 相同但模型不同；新 run 的 ex_date/currency 含推导成分。
- **ex_date 推导**：39/40 并非原文显式 quote（JNJ 原 GT 有显式 ex_date，且与推导一致）；US 交易所规则允许显式推导（`d2d/contract.py` 已如此设计）。若要求"ex_date 必须原文 quote"，需单列更严口径（当前仅 JNJ 等显式）。
- **currency 推导（R33 更新）**：先同案候选显式 currency（文本/XBRL），再看紧邻金额的证据（`US$0.63`/`$0.63`）；无依据不臆造。审计显示 40 题中大量 currency 实际来自裸 `$` 的 symbol 推导，已单独标记并降低 confidence（见 §9）。
- **历史产物**：`full40-auto-2026-12-15.md`、`reports/full40-auto-results.json` 仍为历史 LLM agent core4 36/40（保存在 git 历史）；**webapp 快照 `reports/run-snapshot-2026-12-16/` 已切到本轮 core6 rules-only run（36/40）**；新 run 在 `runs/model-local/us40-core6-rules-2026-12-16/`（gitignore）与 `reports/` 副本。
- **未做**：LLM agent 新跑（429）；T2（美股无）。

## 6. 复现/检查
```bash
# GT 校验（core6 40 条）
python3 -m unittest tests.test_us_dividend_core6 -q
# 旧 agent 输出 core6 复评
python3 tools/run_incident_tasks.py --out runs/model-local/us40-core6-rules-2026-12-16 \
  --research-policy rules --model off --skip-run --no-refresh-webapp --start 2025-12-01 --end 2026-12-07
# 新跑（rules-only；约 30 分钟，4 并发）
python3 tools/run_incident_tasks.py --out runs/model-local/us40-core6-rules-2026-12-16 \
  --research-policy rules --model off --jobs 4 --no-retry --no-refresh-webapp --start 2025-12-01 --end 2026-12-07
```
- 输出：`data/us-dividend-core6-gt.csv`、`data/us-dividend-core6-backfill.json`、`reports/us-dividend-core6-rescore-old-full40.json`、`reports/us-dividend-core6-rules-results.json`（+ initial/reflection）、`data/us-dividend-core6-rules-summary.json`。
- 下一步：LLM 配额恢复后跑一轮 **agent + core6**（与 rules-only 同口径对照）；再决定是否把 webapp/快照切到 core6 并展示 ex_date/currency 列。

## 7. Webapp 更新与表格 UX（2026-12-16 16:55）
- **数据已更新**：快照 `reports/run-snapshot-2026-12-16/` 的 `dividend-webapp-rows.json` / `dividend-results.json` / `dividend-summary.json` / `manifest.json` 已切到 core6 rules-only 40 条 run（36/40；ex_date、currency 进入 GT 与 agent 字段；4 个失败仍 DOV/LOW-08-28/MAR/MCD）；webapp 80 行 / 67 通过、Canada 19/19+ATD、PIT 不变；`data/webapp-run.json` 指向快照；`check_webapp_fresh` 通过。
- **主表核心字段直接可见**：`Ticker · Market/Type · Announcement · Ex-date/Event · Record · Pay · Amount · Currency · Status(+GT ✓/✗) · Conf. · Details`；模型、Sources、Evidence URL、GT 字段对比、review note、run metrics 全部移入**展开行**（点击行或 +；详情里含 6 个 core 字段 GT vs Agent、证据原文/URL、Derived/T1 rule 推导项、confidence breakdown、模型与 metrics）。
- **无触控板优化**：核心列默认一屏可见（1440/1024 实测均无需横向滚动即可看到 6 个 core 字段；长金额/长 URL 自动换行，避免把右侧列顶出屏幕）；Ticker 列 sticky；表格上方有 **← / →** 按钮、**Shift+滚轮**横向滚动、聚焦表格后 ←/→ 键；滚动条加粗；窄屏才滚动，并有文字提示；点击整行也可展开。
- **导出同步**：CSV/HTML email/XLSX 增加 `Ex-date / Record Date / Currency` 与 `Derived/T1 rule URL(s)` 列；`fieldCheck` 纳入 currency，AAPL 等通过行显示 "all 6 fields match"；export tests 更新通过。
- **实现文件**：`webapp/build_data.py`（core6 字段、推导证据、confidence total=7、rules-only timing note）、`webapp/app.js`、`webapp/index.html`、`webapp/styles.css`、`webapp/export.js`、`webapp/export.test.cjs`、`webapp/README.md`；快照见 `reports/run-snapshot-2026-12-16/`；预览图 `webapp/preview-core6-table.png`、`webapp/preview-core6-detail.png`。
- **final_regression** 新增 webapp core6 检查 → **26/26 passed**；全套测试通过。

## 8. 后续：20 只未见发行人 / 无注册表 holdout（R31，2026-12-16 18:00）
- 为检验 36/40（90%）是否可外推到“没见过、无注册表”的发行人，新建并冻结 20 只 JGLO-46/既有 watchlist/开发文件外的美股股息发行人（无 IR home/Q4/lead，仅通用 EDGAR CIK 主数据，SEC-only 路径），rules-only 同窗口跑 core6：**5/20 = 25%**；announcement/amount/currency 20/20，record/payment/ex_date 5/20；15 个失败全缺日期三元组。
- 40 题通过中 13 带 IR/T3 证据、23 仅 SEC；holdout ~2 min（SEC-only）vs 40 题 ~30 min（含 IR/Q4/CDX）；详见 `reports/us-dividend-holdout-20-2026-12-16.md`。**结论：90% 依赖 JGLO-46 注册表/IR 路由与开发集，不保证未见发行人的泛化；下一步做 registry-on 消融与自动 IR 注册表引导。**

### R32 更正（18:45）：holdout 5/20 是 registry-off 下限；auto-IR/Q4 复跑 12/20
- 用户指出 IR/Q4 应属于 agent 调研；5/20 是无 IR 路由且 discovery 不自动探索 IR 的结果（仅 SEC）。用 `build_issuer_registry.py` 为同一 20 只自动发现 IR/Q4（无手工 lead；18 verified/9 Q4/1 failed；经通用清洗 19 路由/8 Q4 origin）后复跑 rules-only：**12/20=60%**（+7：BLK、GIS、MO、PCAR、QCOM、SO、UPS；6 Q4 + 1 IR）；仍 8 题失败（全缺 record/pay/ex；自动路由错页/403/Q4 feed 未直连）。详见 `reports/us-dividend-holdout-20-2026-12-16.md` §8。

## 9. Currency 严格口径与 confidence 修正（R33，2026-12-17）
用户指出：**currency 找不到显式写法时应该如何严谨处理？若是推断的，confidence 必须降低。** 这是对的；审计后确认此前 webapp 把 symbol/context 推导的 currency 与 T+1 推导的 ex_date 也按 5/5 计，属于过度自信；同时此前“40 题通过中 31 题有显式 currency suggestion”的说法不准确（把 symbol 推导也算进了“显式”）。已按以下口径修正：

### 9.1 证据分级与处理规则
| 级别 | 情形 | 处理 |
|---|---|---|
| **E1 显式** | 源文写 `USD`/`US$`/`U.S. dollars`/`United States dollars`（`currency_explicit_v1/v2`、`currency_clause_v1`），或 XBRL ISO 单位（`xbrl_companyconcept_v1`） | 计为 direct；可支撑 5/5 的 authority |
| **E2 语境推导** | 仅裸 `$`，但**紧邻股息金额**且本 benchmark 为美国发行人/美国普通股（`$0.63`；`symbol_derived_amount_context`）；或 table/symbol 建议 | 仅作为 contract-allowed 推导；**不计 direct authority**；confidence 最高 4/5；标记 `symbol_derived` / `table_derived` / `evidence_derived` |
| **E3 证据不足** | 文档任意位置出现 `$` 但不在金额语境；只有显式币种码但无金额/无归属；外国私人发行人/多币种/冲突；无候选 currency 也无金额语境 | **不推断 USD**；currency 记为 missing（core6 失败，或 indicative/blocked）；绝不默认 USD |
| **ex_date** | 显式/table 日期（`ex_explicit_v1`/`table_date_v2`）vs T+1 规则推导（`t_plus_1_derived_ex_date_v1`） | T+1 是确定性合约规则，但同样**不是原文 quote**：标记 derived，不计 direct authority；只有显式/table ex-date 才可支撑 5/5 |

### 9.2 审计结果（40 题基准，新严格 evaluator）
- **通过仍为 36/40**（contract-allowed core6）；pass 数不变。
- 40 题 currency 证据：**explicit 14、symbol_derived 20、evidence_derived 6**（共 40；失败题含 DOV 等）。
- 36 个通过中：**currency explicit 11、symbol_derived 20、evidence_derived 5**；**ex_date explicit 5、T+1 derived 31**。
- **同时 currency 与 ex_date 都显式/直接证据的只有 2 题：BAC、NEE**。
- 因此：
  - **contract-allowed core6：36/40**；
  - **strict explicit-only core6：2/40**（BAC、NEE；只算显式/结构化 currency + 显式/table ex-date）——这个严格口径必须单列，不能拿 36/40 说“全部字段都有原文显式证据”。
- 失败题中，严格口径会把无法支撑的 currency 也列入 missing：DOV（原缺 record/pay/ex → 再缺 currency）；holdout registry-off 的 BLK/MO/UPS 同样补列 currency；**通过数不变**。
- Holdout：registry-off 5/20（pass 中 currency explicit 2、symbol 3；ex 全 T+1；explicit-only 0/20）；auto-IR 12/20（currency explicit 3、symbol 8、amount-context 1；ex explicit 1；explicit-only 0/20）。

### 9.3 实现变更
- `tools/run_incident_tasks.py`：
  - 新增 `_currency_hint_detail()`：返回 `(currency, basis)`；候选 currency 按 extractor 分级（explicit > symbol/table/derived）；缺失时**只接受紧邻金额的 `US$`/`USD`（explicit_amount_context）或 `$`（symbol_derived_amount_context）**；删除“文档任意裸 `$` → USD”和与金额无关的码兜底；无依据返回 None。
  - `_normalize_candidate_fields()` 输出 `_basis`（ex_date: explicit / t_plus_1_derived；currency: explicit / symbol_derived / table_derived / evidence_derived）；优先显式证据。
  - 结果文件 `got[*]._basis` 带 provenance；通过数保持 36/40、5/20、12/20；已在 `data/us-dividend-core6-rules-summary.json`、`data/us-dividend-holdout-20-summary.json` 追加 strictness/evidence 统计。
- `webapp/build_data.py`：
  - 依据**匹配最终值**的 evidence 分类 `ex_date_basis`/`currency_basis`；`authority` 只计 direct 字段（amount/record/pay official + 显式 ex_date + 显式 currency）；推导字段不计 authority → 满通过但含推导时 confidence 封顶 4。
  - summary 新增 `explicit_core6_pass`（=2）与 `contract_core6_pass`（=36）、basis 计数；confidence rubric 更新为“5 必须全部直接证据；推导封顶 4；无法支撑的 currency 不推断”。
- `webapp/app.js` / `index.html`：confidence 说明、`Ex-date · T+1 derived`/`derived` 标记、详情增加 Ex-date basis / Currency basis、推导提示；`webapp 40 题 avg confidence 4.6 → 3.75`；5/5 仅 BAC、NEE；34 题为 4/5；失败 4 题为 1/5。
- 快照 `reports/run-snapshot-2026-12-16/` 的 dividend rows/summary/manifest 已重建；`tests/test_us_dividend_core6.py` 增加 CurrencyRigorTests；final regression 新增 confidence rigor 检查 → **29/29**。

### 9.4 仍需改进
- 部分 `currency_explicit_v1`/`xbrl_companyconcept_v1` 的 evidence quote 为空或未包含货币 token；严格说“显式”应有可定位 quote/unit 绑定。当前 confidence 将它们计为 explicit（XBRL 单位是结构化明示），但证据链展示需补强。
- `table_date_v2` 在 table currency 提取路径中未区分 explicit/derived；本轮按保守口径计为 derived，后续应把表格原始币种 token 带入 basis。
- 若业务要求“所有 core 字段必须原文 quote”，应直接使用 strict explicit-only 口径（本批 2/40），而不是 contract-allowed 36/40。
