# US Corporate Actions 盲测工作流改动说明（2026-12-17）

> **日期**：2026-12-17  
> **范围**：11 类美股 Corporate Actions（严格盲测入口：仅输入 `ticker + announcement_date`）  
> **配套文档**：[ca-engine-end-to-end-design-20261217.md](ca-engine-end-to-end-design-20261217.md)、[ca-replication-progress.md](ca-replication-progress.md)  
> **回归测试状态**：`test_ca_*.py` **113/113 PASS** + `test_research_*.py` **49/49 PASS**（合计 **162/162 PASS**）

---

## 0. 今日核心提升总览

以 2026-12-17 首轮全量盲测基线（`runs/ca-blind-full-v2.1`，198 任务 / 200 条 GT v2.1）为对照，今日针对全部 Top 瓶颈完成了 6 大块修复并通过 3 轮定向盲测抽检验证：

| 优化模块 | 修复前基线表现 | 修复后实测表现（盲测抽检） | 关键提升 |
|---|---|---|---|
| **运行时门禁 & 评测 Schema** | 停止/深挖/复核看旧 `core_fields`，评分看 `ENGINE_REQUIRED_FIELDS` | 6 处运行时门禁 + 评测器全部统一到 `ENGINE_REQUIRED_FIELDS` | 消除“提前停手漏字段”；GT 200/200 `strict_schema=True` 0 告警 |
| **`REGULAR_CASH_DIVIDEND`** | Recall `19/41 (46.3%)`，Value Acc `37.2%` | 16 条抽检恢复 `8/11`、对照 `5/5` 零回退（推算 `38/41 = 92.7%`）；检出值准确率 `49/52 (94.2%)`，Fab `0` | 预计召回 **+46.4pp**，彻底修复“common stock dividend”误判与长财报漏读 |
| **`MERGER_AND_ACQUISITION`** | 抽检同集 Value Acc `30/61 (49.2%)`，Status `63.1%`，Fab `8`（全量 Fab `15`） | 10 条抽检 Recall `10/10`，Value Acc **`55/61 (90.2%)`**，Status **`80/84 (95.2%)`**，Fab **`0`** | 值准确率 **+41.0pp**，状态准确率 **+32.1pp**，编造归零 |
| **`BUYBACK_OR_TENDER`** | 抽检同集 Value Acc `0/13 (0.0%)`，Status `52.0%`（全量 Value `2/27 = 7.4%`） | 11 条抽检 Recall `11/11`，Value Acc **`11/13 (84.6%)`**，Status **`22/25 (88.0%)`**；`ZYME` 3 条复验 Fab **`0`** | 值准确率 **+84.6pp**，状态准确率 **+36.0pp**，消除股权计划比例误提 |
| **`RETURN_OF_CAPITAL`** | 全部 10 条 Recall `6/10 (60%)`，Value `18/31 (58.1%)`，Status `72.0%`，Fab `1` | 全部 10 条 Recall **`10/10 (100%)`**，Value **`31/31 (100.0%)`**，Status **`50/50 (100.0%)`**，Fab **`0`** | **全指标 100% 满分**，编造归零 |
| **`TRADING_SUSPENSION`** | 全部 10 条 Recall `5/10 (50%)` | 全部 10 条 Recall **`10/10 (100%)`**（全部 `deterministic` 命中，单条 ~4.3s） | 召回 **+50.0pp**，零 LLM 路由损耗 |
| **严格当日口径 + 盘前/盘后设计** | 默认向未来多看 6 天（`lookahead=6`），18 条 GT 存在延迟归档 | 默认收紧为 **`lookback=0, lookahead=0`** + 生成 `GT v2.2-sameday`；31 条严格当日抽检 **Recall `31/31 (100%)`、Value `91.2%`、Status `95.7%`、Fab `0`** | 消除前视偏差，离线评测与美股实盘盘前/盘后调度口径完全一致 |

---

## 1. 改动一：运行时门禁与引擎 `required` 字段统一 + 评测 Schema 守卫

### 1.1 为什么要改（问题与实例）
此前系统存在严重的**“运行判断口径”与“最终评分口径”脱节**：
- **最终评分**（`d2d/ca_engine_benchmark.py`）：按引擎价格调整所需的 `ENGINE_REQUIRED_FIELDS` 计算值准确率、状态准确率和编造数；
- **流程运行中**（是否跳过 Stage 2b 深挖、是否触发 LLM 语义复核、是否标为 `terms_incomplete` 进人工复核）：却在看旧的 `core_fields`。

**典型反例**：
1. **`BUYBACK_OR_TENDER`**：旧 `core_fields_complete()` 只要抽到 `event_stage + authorization_amount` 就判定“字段已齐全”，立刻跳过后续文档搜索和深挖，也不标 `terms_incomplete`。但引擎评分要看的是 `buyback_price`、`buyback_ratio`、`event_date`——程序以为做完了提前停手，评分时直接被扣成 `2/27 (7.4%)`。
2. **`MERGER_AND_ACQUISITION`**：旧逻辑只要抽到单方名字 + 任意一项对价就判定完备，导致 `receiving_security`、`receiving_currency`、`option_election` 还没找齐程序就停手。
3. **评测侧隐患**：旧 `evaluate_engine_dataset()` 直接读取 GT JSON 里写好的 `engine_fields` 键，没有在运行时对照 `ENGINE_REQUIRED_FIELDS` 校验；若未来 GT 漏写字段，评测会静默少评。

### 1.2 改了什么
- **`d2d/ca_profiles.py`**：
  - 新增 `CAProfile.runtime_required_fields()`、`applicable_required_fields()`、`missing_required_fields()`、`required_fields_complete()`，并将旧 `core_fields_complete()` 委托到 `required_fields_complete()`；
  - 支持条件适用性：纯现金并购自动豁免 `stock_term`/`receiving_*`；纯换股并购豁免 `cash_term`/`cash_ccy`；US T+1 常规现金分红（`record_date >= 2024-05-28`）支持由 `record_date` 推导 `ex_date`；经 grounded 语义复核明确标记 `not_disclosed` 的字段视为已结案；无调价字段的 `DELISTING`/`TRADING_SUSPENSION` 回退到操作级 `core_fields`；
  - 更新 `step_critic_system()`，让 Step Critic 围绕引擎 `required` 缺失字段指导下一步搜索。
- **同步对齐 6 处运行时门禁**：
  1. `tools/run_ca_blind_agent.py`（Stage 2b 提前跳过判定）
  2. `d2d/research_agent.py`（`followup_need()` 追踪缺失 required 字段与 `not_disclosed`）
  3. `d2d/research_tools.py`（`reread_option` 重读门禁）
  4. `d2d/ca_resolution.py`（段落锚点、`ca_semantic_check` 触发条件、`terms_incomplete` 人工复核门禁）
- **`d2d/ca_engine_benchmark.py`**：新增 `validate_reference_required_fields()` 与 `_resolved_expected_fields()`，运行时严格以 `ENGINE_REQUIRED_FIELDS` 推导被评字段，输出 `schema_validation` 摘要并支持 `strict_schema=True`。

### 1.3 改完后的提升
- 运行中的“什么时候算做完”与最终评分字段 **100% 对齐**，不再因旧字段快捷判断而提前停止搜索；
- 全量校验 `GT v2.1` 与 `GT v2.2-sameday` 均达到 `200/200 valid=True, issue_rows=0`；
- 直接配合改动三把 `BUYBACK_OR_TENDER` 值准确率从 `0%` 拉到 `84.6%`、`MERGER_AND_ACQUISITION` 从 `49.2%` 拉到 `90.2%`。

---

## 2. 改动二：`REGULAR_CASH_DIVIDEND` 召回修复与通用盲测路由升级

### 2.1 为什么要改（问题与实例）
全量基线中 `REGULAR_CASH_DIVIDEND` 漏检高达 **22/41（占全量 33 条漏检的 67%）**，根因集中在 4 处：
1. **Stage 2b 深挖全部静默跳过**：`tools/run_ca_blind_agent.py` 调用 `research_agent.investigate()` 时误传 `budget=`（应为 `limits=`）与 `mode="model"`（应为 `mode="agent"`），导致 143 次深挖全部抛 `TypeError` 被 `except` 吞掉；同时 Stage 1 未接通非 Q4 官方 IR 站点抓取。
2. **常规现金分红被误分类为股票股息（`STOCK_OR_BONUS_DIVIDEND`）**：
   - 实例：**`SCHW`、`WFC`、`MS`、`GOOGL`、`BAC`** 的公告正文中出现 `"common stock dividend"`、`"preferred stock dividend"`，或 HTML 表格解析后表头拼接成 `"Dividend Per Share Dividend Per Depositary Share"`。旧正则把 `"stock dividend"` / `"share dividend"` 一刀切判定为股票股息，导致这批常规现金分红全部被路由偏掉。
3. **长财报/10-Q 截断与历史并购干扰路由**：
   - 实例：**`ABBV`、`BKR`、`MSFT`** 在季度财报新闻稿或 10-Q 前半段回顾了本季度已完成的历史收购，把季度现金分红声明放在文中后段。旧路由器只送 `docs[:4]` 且每篇仅截取前段，导致 LLM 路由器只看到历史收购（误报 `MERGER_AND_ACQUISITION`）、根本没看到文末的分红公告。
4. **抓窗过宽（`±7d`）+ 瞬时网络错误未重试**：
   - `-7d..-1d` 实证在 GT v2.1 中有效命中为 0，反而频繁抓入前一周无关历史公告；单次 `tls_error` 直接导致路由失败。

### 2.2 改了什么
- **`tools/run_ca_blind_agent.py` & `d2d/ca_blind_router.py`**：
  - 修复 `investigate()` 传参（`limits=`、`mode="agent"`），恢复 Stage 2b Observe/Plan/Act 深挖（0 报错）；
  - 复用 `d2d/us_discovery.py` 的 `_links()` 补齐非 Q4 官方 IR 站点抓取，并接入分红历史表解析 `_table_candidate()`。
- **`d2d/extract.py` & `d2d/sources/ca_all_extract.py`**：
  - 修正 `has_stock_distribution_phrase()` 与 `_has_stock_dividend_phrase()`，明确排除 `"common/preferred/capital stock dividend"` 以及表头拼接 `"Dividend Per Share ..."`，只命中真正的股票股息/红股/以股代息。
- **`d2d/ca_blind_router.py`**：
  - 新增 `_router_doc_rank()`：当日 `ISSUER_Q4` / `ISSUER_IR` / `8-K` 绝对优先于 `10-Q` / `10-K` 与模板附件（`ex22`/`ex31`/`ex32`/`press-kits`），送入路由的文档从 `docs[:4]` 扩至 `ranked[:6]`；
  - 升级 `_compact_router_snippet()`：扫描前 60KB，按检测到的不同 CA 家族各提取最多 3 段不重叠核心摘要（`<=480` 字符），确保长财报同时露出“并购回顾”与“分红声明”；
  - 降低周期性财报（`10-Q`/`10-K`）路由权重（`0.55 → 0.25`），提高当日官方 IR/Q4 有效命中权重（`+1.5`）；
  - 强化 `ROUTER_SYSTEM` 提示词：明确排除财报/10-Q 中对历史/已完成交易的回顾，且财报内宣布的常规季度分红必报；
  - 路由 LLM 遇到瞬时 `tls_error`/超时自动重试 1 次。

### 2.3 改完后的提升
- **第一轮全量 41 条复验**（`runs/ca-blind-div41-fix`）：Recall `19/41 (46.3%)` → **`30/41 (73.2%)`**，Value Acc `37.2%` → **`60.4%`**，Stage 2b 深挖 `32/32` 正常执行；
- **第二轮 16 条定向抽检**（`runs/ca-blind-div-spotcheck`，11 条剩余漏检 + 5 条已通过回退对照）：
  - **恢复 8/11**：`ABBV 10-30`、`BKR`、`GOOGL`、`MS`、`MSFT`、`SCHW`、`WFC` 全部 **4/4 字段全对**，`BAC` 恢复召回（仅剩 `AXP`/`DOV`/`MCD` 3 条因官方 IR 403/拦截未抓到）；
  - **回退对照 5/5 零回退**：`AAPL`、`ABBV 09-10`、`AVGO`、`MA`、`MU` 全部 4/4（其中 `MA` 从 3/4 升至 4/4 并同日双检出 `BUYBACK_OR_TENDER`；`ABBV`、`BKR` 的历史 `MERGER` 误报全部消除）；
  - 推算 41 条分红总召回达 **`38/41 (92.7%)`**，检出值准确率 **`49/52 (94.2%)`**，**0 编造**。

---

## 3. 改动三：`MERGER_AND_ACQUISITION` 与 `BUYBACK_OR_TENDER` 抽取与防编造重构

### 3.1 为什么要改（问题与实例）
全量基线中，这两类虽然召回已 100%，但字段准确率极低且编造高度集中：
1. **纯换股并购把“每股隐含估值”编造成 `cash_term` / `cash_ccy`**（贡献了全量 18 个编造字段中的 **15 个**）：
   - 实例：**`FULT`、`CBSH`、`NBBK`、`BHRB`** 等全股票并购新闻稿常写：`"each share will be converted into 0.6500 shares of common stock, representing an implied value of $11.67 per share based on closing price"`。旧抽取器与 LLM 一看到 `$11.67 per share` 就填进 `cash_term = 11.67, cash_ccy = USD`，而 GT 明确规定纯换股交易 `cash_term` 和 `cash_ccy` 必须为 `NOT_APPLICABLE`。
2. **并购多项核心字段解析失真**：
   - `stock_term` 偶尔填入 `"all-stock transaction"` 散文而非数字换股比例；
   - `target_identity` 在 `"acquire 100% of the shares of ..."` 句式下误抽成 `"100"`；
   - `receiving_security` / `receiving_currency` / `option_election` 规则缺失，导致大量漏提。
3. **回购字段漏提与股权计划比例编造**：
   - `BUYBACK_OR_TENDER` 此前未映射 `event_date`、缺少 `buyback_price`（平均回购价/要约价）与 `buyback_ratio`（占流通股比例）抽取，导致全量值准确率仅 `2/27 (7.4%)`；
   - 第一轮修完回购比例后，**`ZYME 2024-08-01`** 的 10-Q 中股权激励计划写了一句 `"a maximum fixed amount equal to 20% of the Shares reserved for issuance under the Plan"`，因旧正则未限定回购语境与 `outstanding` 流通股，误把 `"20%"` 编造为 `buyback_ratio`。

### 3.2 改了什么
- **`d2d/sources/ca_all_extract.py`**：重写 `extract_merger()`：
  - 新增 `_is_non_cash_per_share_ctx()`，明确屏蔽 `implied value`、`valued at`、`closing price`、`liquidation preference`、`par value`、`in stock`、`vwap`、`collar`、`termination fee` 等非现金金额上下文；
  - 新增数字换股比例 `exchange_ratio`（`0.0001..100.0`）、显式现金对价 `cash_per_share`、规范化选择权 `option_election = {"election_type": "stock_or_cash"}` 与结构化 `consideration_type`。
- **`d2d/sources/ca_extract.py`**：`_valid_target()` 拒绝纯数字目标（如 `"100"`）。
- **`d2d/ca_pilot.py`**：在 `extract_buyback()` 新增 `buyback_price` 与 `buyback_ratio` 抽取，同时对 `buyback_ratio` 强制要求回购/要约语境 + `outstanding/issued` 流通股限定，屏蔽 `reserved for issuance` / `under the plan` / `equity plan` / `voting power` / `beneficial owner` 上下文，并允许句内金额小数点（如 `$11.79`）不打断扫描。
- **`d2d/ca_resolution.py` & `d2d/ca_profiles.py`**：
  - `ca_verify_terms()` 确定性否决非现金估值进入 `cash_term`、否决非数字散文进入 `stock_term`；
  - `_normalize_engine_prediction()` 在纯换股/纯现金并购中反向清理不适用项、自动补全发行人收购方法定名称与 `receiving_security`/`receiving_currency`/`cash_ccy = USD`；对回购默认将非要约 `event_date` 规范到公告披露日；
  - 加强两类 `context_guidance`，同步约束 Stage 3 LLM 语义复核。

### 3.3 改完后的提升
- **21 条并购+回购定向抽检**（`runs/ca-blind-ma-bb-spotcheck`）：
  - **`MERGER_AND_ACQUISITION`（10 条）**：Recall `10/10`，Value Acc **`30/61 (49.2%) → 55/61 (90.2%)`**（**+41.0pp**），Status Acc **`53/84 (63.1%) → 80/84 (95.2%)`**（**+32.1pp**），Fabricated **`8 → 0`**（`FULT`/`CBSH`/`WBA`/`EBC`/`NBBK`/`BY-u1` 6 条全部满分）；
  - **`BUYBACK_OR_TENDER`（11 条）**：Recall `11/11`，Value Acc **`0/13 (0.0%) → 11/13 (84.6%)`**（**+84.6pp**），Status Acc **`13/25 (52.0%) → 22/25 (88.0%)`**（**+36.0pp**）；
- **`ZYME` 3 条复验**（`runs/ca-blind-sameday-spotcheck`）：Recall `3/3`，`20%` 股权激励计划误提彻底消除，Fabricated **`1 → 0`**。

---

## 4. 改动四：`RETURN_OF_CAPITAL` 路由纠偏与年度税务表防编造

### 4.1 为什么要改（问题与实例）
全量基线中 `RETURN_OF_CAPITAL` 漏检 4/10 且有 1 个编造：
1. **REIT 年度税务属性通知被错分进 `REGULAR_CASH_DIVIDEND`**：
   - 实例：**`AHT 2026-01-27`、`BHR 2024-01-25`、`BHR 2025-01-27`、`BHR 2026-01-27`**。四份 8-K 的 Exhibit 99.1 都已经成功抓取，且规则给 `RETURN_OF_CAPITAL` 打了 `5.5` 分；但 8-K 封面只写了 `"announced certain tax reporting information related to its 202x dividend distributions"`（未出现 `"return of capital"`），导致封面被算成 `REGULAR_CASH_DIVIDEND (5.75)`。两者竞争触发 Stage 2a LLM 路由时，因摘要先展示了普通分红行且提示词未说明 1099-DIV 规则，LLM 把 4 条全部判成了 `REGULAR_CASH_DIVIDEND`。
2. **年度多季度/优先股税务表导致 `amount_per_share` 编造**：
   - 实例：**`RWT 2024-01-30`** 发布 2023 年度分红税务说明，文中列出 Q1 普通股 `$0.23`、Q2–Q4 `$0.16` 及 Series A 优先股 `$0.625`。旧规则复用通用分红抽取，顺手把优先股 `$0.625` 抽成了单次新分红的 `amount_per_share`（GT 为 `NOT_DISCLOSED_AT_ANNOUNCEMENT`）；
   - 与之对照，**`BHR 2026-01-27`** 的 1099-DIV 表格中普通股汇总行明确为 `Common Stock 10482B101 BHR $0.2000000 $0.0000000 $0.0000000 $0.0000000 $0.2000000`（100% Return of Capital），此场景应准确提取 `$0.2000000`。

### 4.2 改了什么
- **`d2d/sources/ca_all_extract.py`**：
  - `_STRONG_KEYWORDS["RETURN_OF_CAPITAL"]` 与 `_distribution_fields()` 增加 `form 1099-div`、`nondividend distributions`、`tax reporting/treatment/character information` 识别，无新现金分红声明时直接归类 `RETURN_OF_CAPITAL`（不再误归为 `REGULAR_CASH_DIVIDEND`）；
  - 对 `return_of_capital_tax_character` 年度税务通知，清除通用分红抽取器带入的历史/优先股 `amount_per_share`/`ex_date`/`record_date`/`payment_date`；仅在普通股 1099-DIV 汇总行明确满足 `总分配 == Return of Capital > 0` 且普通/199A/资本利得列全为 `$0` 时提取 `amount_per_share`。
- **`d2d/ca_blind_router.py` & `d2d/ca_profiles.py`**：
  - 扩充 `RETURN_OF_CAPITAL` 摘要正则并在 `ROUTER_SYSTEM` 加入 1099-DIV 税务通知必须归入 `RETURN_OF_CAPITAL` 的明确规则；
  - 加强 `RETURN_OF_CAPITAL` 的 `context_guidance`，防止 Stage 3 LLM 从年度税务表里误抓历史季度或优先股金额。

### 4.3 改完后的提升
- **全部 10 条 `RETURN_OF_CAPITAL` 严格当日盲测**（`runs/ca-blind-sameday-spotcheck`）：
  - Event Recall：**`6/10 (60%) → 10/10 (100%)`**；
  - Value Accuracy：**`18/31 (58.1%) → 31/31 (100.0%)`**（`BHR 2026-01-27` 精准命中 `$0.2000000`，其余 9 条全部精准 `NOT_DISCLOSED`）；
  - Status Accuracy：**`36/50 (72.0%) → 50/50 (100.0%)`**；
  - Fabricated Fields：**`1 → 0`**（`RWT 2024-01-30` 编造彻底消除）。

---

## 5. 改动五：`TRADING_SUSPENSION` SEC 12(k) 停牌令全量召回修复

### 5.1 为什么要改（问题与实例）
全量基线中 `TRADING_SUSPENSION` 漏检了一半（`5/10`：`HCHL`、`TCGL`、`JMG`、`MAMK`、`MCTA`），拆解后发现 3 个叠加 Bug：
1. **当日存在无关 SEC 申报就跳过 12(k) 查询**：
   - 实例：**`HCHL 2026-06-11`、`MCTA 2025-11-11`** 当天恰好有一份常规 6-K。旧代码 `if include_12k and (not captured_docs or coverage.get("status") != "examined"):` 看到已有 SEC 文档就直接跳过 SEC 12(k) 停牌令抓取。
2. **全称月份正则 Bug 导致日期解析为空**：
   - 实例：**`HCHL 2026-06-11`** 在 SEC 官网停牌列表页显示的日期是 `June 11, 2026`。旧正则 `r"([A-Z][a-z]{2}\.?)\s+(\d{1,2}),\s+(20\d\d)"` 只匹配 3 字母缩写（`Jan.`/`Feb.`/`Nov.`），遇到 `June`/`July`/`March`/`April`/`Sept.` 全部解析成空字符串，导致整条记录无法按日期匹配。
3. **停牌/退市外资发行人不在实时 `company_tickers.json` 中**：
   - 实例：**`TCGL`、`JMG`、`MAMK`** 停牌后已不在 SEC 实时 `company_tickers.json` 映射表里，系统拿不到公司名（如 `TechCreate Group Ltd.`），只能拿 ticker `"TCGL"` 去跟公司名比对，必然失败。而实查这几份 SEC 12(k) 停牌令 PDF（仅 ~1500 字符），正文第一段就明确写了 `TechCreate Group Ltd. (“TCGL”) (CIK No. 0002047190)`、`JM Group Limited (“JMG”)`、`MaxsMaking Inc. (“MAMK”)`。

### 5.2 改了什么
- **`d2d/sources/sec_trading_suspensions.py`**：
  - 将月份正则修正为 `[A-Z][a-z]{2,9}\.?`（兼容全称与缩写，并增加 `datetime[:10]` 兜底）；
  - 新增按年份内存缓存 `_INDEX_CACHE`、自动分页抓取（`?year=YYYY&page=N`）与 PDF 文本缓存 `_PDF_TEXT_CACHE`，200 个任务每年只拉 1 次索引页，无匹配日期零网络开销；
  - `find_order()` 新增 `company_name` 与 `max_day_diff` 参数，并新增两阶段匹配：Pass 1 先做公司名快速匹配；Pass 2 对当日命中的极少数（通常 1–2 份）12(k) PDF 正文检查精确 ticker 引用（`(“TCGL”)` / `securities of TCGL`）。
- **`d2d/ca_blind_router.py`**：移除 `not captured_docs` 跳过守卫，无条件执行 `_sec_12k_capture()`，并传入 `company_name` 与 `max_day_diff=max(lookback_days, lookahead_days)`。

### 5.3 改完后的提升
- **全部 10 条 `TRADING_SUSPENSION` 严格当日盲测**（`runs/ca-blind-sameday-spotcheck`）：
  - Event Recall：**`5/10 (50%) → 10/10 (100%)`**（`HCHL`、`TCGL`、`JMG`、`MAMK`、`MCTA` 全部找回，原通过的 5 条零回退）；
  - 10 条全部命中 `disc=SEC_12K_ORDER`、`mode=deterministic`，零 LLM 路由损耗，单条平均仅 ~4.3 秒。

---

## 6. 改动六：实盘盘前/盘后防漏调度设计、严格当日模式与 GT v2.2-sameday

### 6.1 为什么要改（问题与实例）
1. **实盘与离线口径不对齐**：
   - 美股 SEC EDGAR 每日截点为 **美东 17:30 ET**：17:30 之后提交的盘后公告当晚可查，但 SEC 官方会统一打上**次一交易日 `filingDate = T+1`**；
   - 核查 GT v2.1 的 200 条样本发现，其中 **18 条** 的 `announcement_date` 记录的是新闻稿/前一日日期，当天 SEC 实际并无该公告，真正官方 SEC `filingDate` 落在次日或数日后（例如：`BY 2024-09-30 → 10-01`、`WAFD 2026-09-07 → 09-08`、`FIZZ 2024-06-12 → 06-13`、`LQR 2024-02-01 → 02-02`、`FNRN` 3 条均 `+1d`、`UNP 2025-07-28 → 07-29` 正式并购 8-K/425、`HBIA 2026-04-20 → 04-24`、`WDC 2026-10-21 → 10-22` 8-K）。
   - 过去评测靠 `lookahead_days=6` 向未来多看 6 天才抓到这些公告，既存在前视偏差，又容易把未来几天的其他公告串进当天任务（例如 `BHR 2026-01-27` 在 `+6d` 内串入了后续优先股派息 8-K）。
2. **实盘每日盘前检索如何避免漏掉盘后或前日盘中公告**：
   - 如果只在每天 `08:30 ET` 查 `filingDate == T`，会漏掉前一日 `08:30–17:30`（前日盘中+收盘后 1.5 小时）发出的 `filingDate == T-1` 公告。

### 6.2 改了什么
- **端到端架构文档更新**（[ca-engine-end-to-end-design-20261217.md](ca-engine-end-to-end-design-20261217.md) 第 0、4.4、5.2.1 节）：
  - 写入 **美股盘前/盘后防漏检索节奏（SEC 17:30 ET 截点对齐）**：
    - **单次盘前模式（08:00–08:30 ET）**：按持久水位线 `[上次成功时间, 本次运行时间]`（覆及 `{T-1, T}`）扫描，以 SEC `accessionNumber` 与 IR `URL + content_sha256` 幂等去重，一次兜住“前日盘中 + 前晚盘后 + 当日盘前”且零重复；
    - **盘前 + 盘后双批次（18:00 ET + 次日 08:30 ET，推荐）**：18:00 ET 刚过 17:30 截点一次扫完当日全部 `filingDate == T`，次日 08:30 ET 兜住前晚盘后与当日盘前；
  - 明确发现层产出候选 `(ticker, 实际发布日)` 后，下游抽取 Agent 严格只读当日公告。
- **代码切换严格当日默认窗口**：
  - `d2d/ca_blind_router.py`（`blind_initial_capture`）与 `tools/run_ca_blind_agent.py`（CLI 参数）默认收紧为 **`lookback_days=0, lookahead_days=0`**（IR 窗口同步收紧至当日，同时保留 CLI 参数可按需覆写以兼容旧 v2.1 复跑）。
- **新增可复现严格当日版 GT 生成脚本与数据集**：
  - 保留冻结的 `data/ca-engine-groundtruth-v2.1.json` 只读不动；
  - 新增 `tools/build_sameday_gt.py`，将 18 条延迟归档样本对齐到实际 SEC `filingDate`（并记录 `v2_1_announcement_date` 与 `date_alignment_basis` 供审计），生成 `data/ca-engine-groundtruth-v2.2-sameday.json`（200/200 通过 `strict_schema` 校验，0 schema issues）。

### 6.3 改完后的提升
- **31 条严格当日小样本盲测抽检**（`runs/ca-blind-sameday-spotcheck`，`lookback=0, lookahead=0`）：
  - **总体**：Event Recall **`31/31 (100.0%)`**，Value Acc **`62/68 (91.2%)`**，Status Acc **`90/94 (95.7%)`**，**Fabricated `0`**；
  - **8 条跨类严格当日对齐样本**（`HBIA` 拆股、`FIZZ` 特别派息、`LQR` 股票股息、`BY` & `UNP` 并购、`KLXE` 配股、`UPLD` 退市、`WDC` 常规分红）：在**完全不看未来一天**的严格当日模式下 **8/8 (100%) 全部精准检出、0 编造**（其中 `WDC`/`FIZZ`/`LQR` 字段值与状态全部 100%）。

---

## 7. 改动文件与测试清单

### 7.1 核心代码与工具
| 文件 | 改动摘要 |
|---|---|
| [d2d/ca_profiles.py](../d2d/ca_profiles.py) | 统一 `ENGINE_REQUIRED_FIELDS` 运行时完备判定、条件适用性与 `not_disclosed` 结案；加强 `MERGER`/`BUYBACK`/`RETURN_OF_CAPITAL` 语义引导 |
| [d2d/ca_blind_router.py](../d2d/ca_blind_router.py) | 默认收紧 `lookback=0, lookahead=0`；路由文档排序 `ranked[:6]` + 60KB 多家族摘要 + 10-Q 降权 + 1099-DIV 规则 + `tls_error` 重试；无条件 12(k) 检索；接通非 Q4 官方 IR |
| [d2d/ca_resolution.py](../d2d/ca_resolution.py) | 段落锚点/复核触发/`terms_incomplete` 对齐 `required` 字段；非现金估值与散文 `stock_term` 确定性否决；并购/回购字段规范化 |
| [d2d/ca_engine_benchmark.py](../d2d/ca_engine_benchmark.py) | 运行时按 `ENGINE_REQUIRED_FIELDS` 推导评测字段 + `validate_reference_required_fields()` Schema 守卫 |
| [d2d/sources/ca_all_extract.py](../d2d/sources/ca_all_extract.py) | 修复 stock-dividend 误判；重写 `extract_merger()` 防非现金估值编造；新增 1099-DIV 路由与年度税务表防编造 |
| [d2d/sources/sec_trading_suspensions.py](../d2d/sources/sec_trading_suspensions.py) | 修复全称月份正则；按年缓存与分页抓取；新增 12(k) PDF 正文 ticker 精确匹配 |
| [d2d/ca_pilot.py](../d2d/ca_pilot.py) | 新增 `buyback_price`/`buyback_ratio` 提取与股权计划比例防编造守卫 |
| [d2d/extract.py](../d2d/extract.py) | 修复 `"common/preferred stock dividend"` 与表头拼接误判股票股息 |
| [d2d/sources/ca_extract.py](../d2d/sources/ca_extract.py) | `_valid_target()` 拒绝 `"100"` 等纯数字误作并购目标 |
| [d2d/research_agent.py](../d2d/research_agent.py) & [d2d/research_tools.py](../d2d/research_tools.py) | `followup_need()` 与 `reread_option` 门禁同步对齐 `ENGINE_REQUIRED_FIELDS` |
| [tools/run_ca_blind_agent.py](../tools/run_ca_blind_agent.py) | 修复 `investigate()` 传参错误；Stage 2b 跳过门禁对齐 `required` 字段；默认 `--lookahead-days 0` |
| [tools/build_sameday_gt.py](../tools/build_sameday_gt.py) | **新增**：从冻结 GT v2.1 可复现生成严格当日版 GT v2.2 并执行 `strict_schema` 校验 |

### 7.2 文档、数据与测试
- **文档**：[ca-engine-end-to-end-design-20261217.md](ca-engine-end-to-end-design-20261217.md)、[ca-replication-progress.md](ca-replication-progress.md)、本文 `ca-changes-summary-20261217.md`。
- **数据**：新增 [data/ca-engine-groundtruth-v2.2-sameday.json](../data/ca-engine-groundtruth-v2.2-sameday.json)（保留只读 `v2.1` 不变）。
- **抽检产物**：
  - [runs/ca-blind-div-spotcheck/summary.md](../runs/ca-blind-div-spotcheck/summary.md)（16 条常规分红抽检）
  - [runs/ca-blind-ma-bb-spotcheck/summary.md](../runs/ca-blind-ma-bb-spotcheck/summary.md)（21 条并购+回购抽检）
  - [runs/ca-blind-sameday-spotcheck/summary.md](../runs/ca-blind-sameday-spotcheck/summary.md)（31 条严格当日抽检：10 ROC + 10 停牌 + 3 ZYME + 8 跨类对齐）
- **自动化回归测试**：[tests/test_ca_blind_workflow.py](../tests/test_ca_blind_workflow.py) 新增用例 #9–#15，[tests/test_ca_engine_agent_eval.py](../tests/test_ca_engine_agent_eval.py) 新增 Schema 守卫用例；全套 **`test_ca_*.py` (113) + `test_research_*.py` (49) = 162/162 PASS**。
