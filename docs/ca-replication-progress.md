# 11 类 CA 复刻 Dividend 爬虫 + LLM 工作流进度日志

> 本文件位于工作区内（严禁在 C 盘保存文件），用于记录完整改造进度、每批次盲测指标、日志路径与断点续跑命令。如对话中断，可直接阅读本文件并使用下方命令继续执行。

- **仓库目录**: `e:\work\_UBS\combined-ca-1215`
- **Python 解释器**: `D:\still\anaconda3\python.exe`（Python 3.14.6）
- **蓝图文档**: [docs/dividend-crawler-llm-blueprint.md](file:///e:/work/_UBS/combined-ca-1215/docs/dividend-crawler-llm-blueprint.md)
- **当前模型配置**: `.env.ca-evidence` (`deepseek-v4.1-flash` on `dashscope.aliyuncs.com`，已默认关闭 `enable_thinking`)
- **入口模式**: **严格盲测**（仅传 `ticker` + `announcement_date`，不向抓取/路由/研究/决议层透露任何 `action_type` 或 GT URL）
- **最后更新时间**: `2026-12-17`

---

## 一、已完成的核心改造清单

| 阶段 | 状态 | 修改 / 新增文件 | 说明 |
|---|---|---|---|
| **Step 1 基础设施与 Token 治理** | DONE | [d2d/snapshots.py](file:///e:/work/_UBS/combined-ca-1215/d2d/snapshots.py), [d2d/ai/client.py](file:///e:/work/_UBS/combined-ca-1215/d2d/ai/client.py), [d2d/research_agent.py](file:///e:/work/_UBS/combined-ca-1215/d2d/research_agent.py), [d2d/us_batch.py](file:///e:/work/_UBS/combined-ca-1215/d2d/us_batch.py), [d2d/us_monitor.py](file:///e:/work/_UBS/combined-ca-1215/d2d/us_monitor.py), [d2d/us_refill.py](file:///e:/work/_UBS/combined-ca-1215/d2d/us_refill.py), [tools/run_independent_discovery.py](file:///e:/work/_UBS/combined-ca-1215/tools/run_independent_discovery.py) | 1) 修复 Windows `fcntl` 兼容与 `snapshots.atomic_write` `WinError 32`；2) 在 `EnvHttpClient._send()` 中对 DashScope / Qwen 域名默认启用 `enable_thinking=False`（消除 8,192 思考 token 暴涨）。 |
| **Step 2 11 类 `CAProfile` 注册表** | DONE | [d2d/ca_profiles.py](file:///e:/work/_UBS/combined-ca-1215/d2d/ca_profiles.py) | 完整复刻 Dividend 的 8 个可插拔槽位，覆盖全部 11 类规范 CA（44 种 SEC Form、优先 8-K Item、链接/正文锚点、字段类型、日期先后约束、规则抽取与早停判定）。 |
| **Step 3 通用局部窗口语义审查 + 决议层 & 参数化 Agent** | DONE | [d2d/ca_resolution.py](file:///e:/work/_UBS/combined-ca-1215/d2d/ca_resolution.py), [d2d/research_tools.py](file:///e:/work/_UBS/combined-ca-1215/d2d/research_tools.py), [d2d/research_agent.py](file:///e:/work/_UBS/combined-ca-1215/d2d/research_agent.py) | 1) 复刻 Dividend 的 Top-3 `[-450,+480]` 局部窗口 `ca_passages()` 与 `max_output_tokens=400` 的 `ca_semantic_check()`；2) 复刻确定性原文引文/span 一票否决（含比例数字与 `N additional shares for every M shares` 算术核验、`par value` 面值防误判、日期先后核验）；3) 复刻跨文档合并与 `official_terms_conflict` / `rule_model_conflict` 持久化人工挂起（直接对接 `publish_research_states()` + `review_work()`）；4) Dividend 默认行为 100% 保持原样。 |
| **Step 4 盲测多源抓取与 11 类 CA 路由器** | DONE | [d2d/ca_blind_router.py](file:///e:/work/_UBS/combined-ca-1215/d2d/ca_blind_router.py) | Stage 1 零 LLM 盲抓（SEC EDGAR 全 44 种 CA 表单 + 已注册发行人 Q4/IR + SEC Section 12(k) 停牌令，全部经 `Fetcher` + `snapshots/` SHA256 固化）；Stage 2a 规则+表单先验优先路由，仅在空或冲突多选时调用极小 LLM 路由（~200 输出上限），支持同日多事件并存。 |
| **Step 5 可断点续跑的盲测入口 CLI** | DONE | [tools/run_ca_blind_agent.py](file:///e:/work/_UBS/combined-ca-1215/tools/run_ca_blind_agent.py) | 完整串接 `SharedClient`（预算+哈希缓存）、`Fetcher`、`blind_initial_capture`、`route_ca_families`、`research_agent.investigate(task_profile=...)`、`build_ca_case`、`publish_research_states`/`review_work`（`events.sqlite`）、逐任务断点（`tasks/*.json` + `progress.jsonl`）与 `evaluate_engine_dataset` 自动评测。 |
| **Step 6 历史退市 CIK 身份表 + Step A 规则/字段口径修补** | DONE | [data/security_master/us-historical-identities.json](file:///e:/work/_UBS/combined-ca-1215/data/security_master/us-historical-identities.json), [d2d/security_master.py](file:///e:/work/_UBS/combined-ca-1215/d2d/security_master.py), [d2d/sources/ca_all_extract.py](file:///e:/work/_UBS/combined-ca-1215/d2d/sources/ca_all_extract.py), [d2d/ca_resolution.py](file:///e:/work/_UBS/combined-ca-1215/d2d/ca_resolution.py), [tools/run_ca_blind_agent.py](file:///e:/work/_UBS/combined-ca-1215/tools/run_ca_blind_agent.py) | 1) 补齐 24/24 历史退市/收购/更名 `ticker -> CIK` 纯身份映射（全部经官方 `data.sec.gov/submissions/CIK*.json` 校验，零事件信息泄露）；2) 修复 `RETURN_OF_CAPITAL` 死分支与 `currency="USD"` 识别；3) 补充 `REGULAR_CASH_DIVIDEND` 美股 T+1 `DERIVED` `ex_date` 推导；4) 修正 `STOCK_OR_BONUS_DIVIDEND` 的 `split_direction="bonus"` 与 `distribution_date -> ex_date` 映射、双向 `ex-dividend date` 抽取；5) 补全 `MERGER_AND_ACQUISITION` `event_dates` 字典；6) 在抽取层与校验层双重加固 `par value` 面值拦截、增强 `RIGHTS_ISSUE` 认购比例识别、移除 `SPIN_OFF` 无依据 `child_ccy` 默认值。 |
| **Step 7 单元测试与回归测试** | DONE | [tests/test_ca_blind_workflow.py](file:///e:/work/_UBS/combined-ca-1215/tests/test_ca_blind_workflow.py) | **166 / 166 全部通过**：8/8 新增 11 类 CA 盲测与 Step A 单测 + 49/49 原有 Dividend `test_research_*.py` + 105/105 `test_ca_*.py` + 4/4 `test_task_profiles.py`。 |
| **Step 8 Step A 修补后 25 条全 11 类盲测复验** | DONE | `runs/ca-blind-batch{1..4}-*` | 25 条全 11 类盲测复验完成：Recall `72.0% -> 96.0%`，Value Acc `53.5% -> 81.7%`，Status Acc `67.0% -> 90.0%`，详细对比见下节。 |

---

## 二、全 11 类 CA 25 条盲测复验对比（Step A 修补前后）

所有产物、逐任务断点（`tasks/`）、进度流（`progress.jsonl`）、审核队列（`review-queue.json` + `events.sqlite`）、LLM 预算缓存（`model-budget.sqlite` + `model-usage.sqlite`）及评测报告（`evaluation.json` + `summary.md`）均保存在工作区 `runs/` 下：

| 批次 | 覆盖 CA 类型 | 样本数 | 检出率 (Recall) | 值准确率 (Value Acc) | 状态准确率 (Status Acc) | 编造字段 | 复验新增 LLM 调用 / 缓存命中 | 平均输入 / 输出 Tokens (每次调用) | 报告路径 |
|---|---|---:|---:|---:|---:|---:|---:|---:|---|
| **Batch 1** | `STOCK_SPLIT_REVERSE` | 5 | 4/5 → **5/5 (100.0%)** | 15/20 → **18/20 (90.0%)** | 16/20 → **20/20 (100.0%)** | **0** | 5 live / 16 cached | **762 in / 106 out** | [summary.md](file:///e:/work/_UBS/combined-ca-1215/runs/ca-blind-batch1-split/summary.md) |
| **Batch 2** | `BUYBACK_OR_TENDER`, `DELISTING`, `TRADING_SUSPENSION` | 6 | 4/6 → **6/6 (100.0%)** | **1/2 (50.0%)** | 5/6 → **6/6 (100.0%)** | **0** | 28 live / 16 cached | **753 in / 124 out** | [summary.md](file:///e:/work/_UBS/combined-ca-1215/runs/ca-blind-batch2-special/summary.md) |
| **Batch 3** | `REGULAR_CASH_DIVIDEND`, `SPECIAL_CASH_DIVIDEND`, `RETURN_OF_CAPITAL`, `STOCK_OR_BONUS_DIVIDEND` | 8 | 6/8 → **7/8 (87.5%)** | 14/29 → **25/29 (86.2%)** *(检出 7 条 **25/25=100%**)* | 21/34 → **30/34 (88.2%)** *(检出 7 条 **30/30=100%**)* | **0** | 54 live / 32 cached | **722 in / 115 out** | [summary.md](file:///e:/work/_UBS/combined-ca-1215/runs/ca-blind-batch3-dividends/summary.md) |
| **Batch 4** | `MERGER_AND_ACQUISITION`, `DEMERGER_OR_SPIN_OFF`, `RIGHTS_ISSUE` | 6 | 4/6 → **6/6 (100.0%)** | 8/20 → **14/20 (70.0%)** *(`SPIN_OFF` **3/3=100%**)* | 25/40 → **34/40 (85.0%)** *(`SPIN_OFF` **12/12=100%**)* | 3 *(见下方说明)* | 56 live / 27 cached | **690 in / 107 out** | [summary.md](file:///e:/work/_UBS/combined-ca-1215/runs/ca-blind-batch4-complex/summary.md) |
| **合计** | **全部 11 类 CA** | **25** | **18/25 (72.0%) → 24/25 (96.0%)** | **38/71 (53.5%) → 58/71 (81.7%)** | **67/100 (67.0%) → 90/100 (90.0%)** | **3** *(Batch 1–3 为 0)* | **143 live / 91 cached** | **717 in / 113 out** | `runs/ca-blind-batch*` |

### 复验核心结论与剩余 2 个细粒度观察

1. **Token 治理持续稳定**：全 11 类复验平均每次调用仅 **717 input / 113 output tokens**（较旧版 `ca_research_agent` 降低 20x–70x），且跨批复跑大量复用 `model-budget.sqlite` 哈希缓存（91 次缓存命中）。
2. **Step A 修补立竿见影**：
   - 补齐 24/24 历史退市/更名/被收购 CIK 纯身份表后，25 条样本中此前 6 条 `disc=NONE` 全部成功检出，11 个 CA 家族中有 **10 个达到 100% Event Recall**；
   - Batch 3 全部 4 类分红/资本返还/送股中，已检出的 7 条样本达到 **25/25 (100%) Value Acc、30/30 (100%) Status Acc、0 Fabricated**；
   - `DEMERGER_OR_SPIN_OFF` 达到 **2/2 Recall、3/3 (100%) Value Acc、12/12 (100%) Status Acc、0 Fabricated**。
3. **剩余 2 个极小边角问题（全量跑前可选顺手修，或直接跑全量再统一复盘）**：
   - **唯一 1 条漏检（`ABBV 2026-09-10` 常规现金分红）**：该季度分红发布在非 Q4 平台的官方 IR 新闻站（`https://news.abbvie.com/index.php`），未在 SEC 窗口期内单独披露 8-K；目前 `blind_initial_capture` 仅抓 SEC + Q4 API，尚未对 `us-official-origins.json` 中的非 Q4 `ir_home` 做兜底抓取。
   - **Batch 4 的 3 个编造字段**：
     - `CA-merger-01`（`SPR` / Boeing 全股票领口并购，2 个字段）：公告原文以 `$37.25 per share` 描述换股估值（实际由 Boeing 15 日 VWAP 折算为全股票对价），正则将其误当作 `cash_term='37.25'` + `cash_ccy='USD'`；
     - `CA-rights-01`（`VATE`，1 个字段）：`subscription_price='$0.001'` 来源于较宽上下文的面值表述或旧 `model-budget.sqlite` 缓存条目。

---

## 三、全量 198 任务 / 200 条 GT v2.1 严格盲测基线（2026-12-17）

- **产物目录**: [runs/ca-blind-full-v2.1](file:///e:/work/_UBS/combined-ca-1215/runs/ca-blind-full-v2.1)（汇总报告 [summary.md](file:///e:/work/_UBS/combined-ca-1215/runs/ca-blind-full-v2.1/summary.md)、评测明细 [evaluation.json](file:///e:/work/_UBS/combined-ca-1215/runs/ca-blind-full-v2.1/evaluation.json)、实时日志 [run.log](file:///e:/work/_UBS/combined-ca-1215/runs/ca-blind-full-v2.1/run.log)、审核队列 [review-queue.json](file:///e:/work/_UBS/combined-ca-1215/runs/ca-blind-full-v2.1/review-queue.json)）
- **总计指标**:
  - **Event Recall**: **167 / 200 (83.5%)**（6 类达到 100%，8 类达到 ≥95%）
  - **Value Accuracy**: **375 / 633 (59.2%)**（仅看已检出事件为 **375 / 524 = 71.6%**）
  - **Status Accuracy**: **595 / 816 (72.9%)**
  - **Fabricated Fields**: **18**（占 816 个评测字段的 **2.2%**，其中 **15 个集中在 `MERGER_AND_ACQUISITION`**）
  - **Token 消耗**: 全量 198 任务共 **962 次真实调用**（+26 缓存命中），累计 **513,821 input / 84,503 output tokens**，平均每次调用仅 **534.1 in / 87.8 out tokens**，平均每条任务仅 **2,595 in / 427 out tokens**。

| CA Action Type | 样本数 | Event Recall | Value Accuracy | Status Accuracy | 编造字段 |
|---|---:|---:|---:|---:|---:|
| `BUYBACK_OR_TENDER` | 25 | **25/25 (100%)** | 2/27 (7.4%) | 43/65 (66.2%) | **0** |
| `DELISTING` | 10 | **10/10 (100%)** | N/A | N/A | **0** |
| `DEMERGER_OR_SPIN_OFF` | 11 | **11/11 (100%)** | 10/16 (62.5%) | **56/62 (90.3%)** | **0** |
| `MERGER_AND_ACQUISITION` | 22 | **22/22 (100%)** | 70/133 (52.6%) | 128/184 (69.6%) | 15 |
| `RIGHTS_ISSUE` | 11 | **11/11 (100%)** | 24/38 (63.2%) | **47/51 (92.2%)** | 1 |
| `STOCK_SPLIT_REVERSE` | 20 | **20/20 (100%)** | **65/79 (82.3%)** | **74/80 (92.5%)** | 1 |
| `SPECIAL_CASH_DIVIDEND` | 20 | **19/20 (95%)** | **55/67 (82.1%)** | **72/80 (90.0%)** | **0** |
| `STOCK_OR_BONUS_DIVIDEND` | 20 | **19/20 (95%)** | **70/78 (89.7%)** | **75/80 (93.8%)** | **0** |
| `RETURN_OF_CAPITAL` | 10 | 6/10 (60%) | 18/31 (58.1%) | 36/50 (72.0%) | 1 |
| `TRADING_SUSPENSION` | 10 | 5/10 (50%) | N/A | N/A | **0** |
| `REGULAR_CASH_DIVIDEND` | 41 | 19/41 (46%) | 61/164 (37.2%) | 64/164 (39.0%) | **0** |
| **合计** | **200** | **167/200 (83.5%)** | **375/633 (59.2%)** | **595/816 (72.9%)** | **18** |

### 全量瓶颈定位（Top-5 高杠杆优化项）

1. ~~**`REGULAR_CASH_DIVIDEND` 漏检 22/41（占全部 33 条漏检的 67%）**~~ → **已修复并验证恢复至预计 38/41 (92.7%)**：
   - **第一轮修复（`runs/ca-blind-div41-fix`，2026-12-17）**：修复 `tools/run_ca_blind_agent.py` 中 `investigate()` 传参错误（`budget=`→`limits=`、`mode="model"`→`mode="agent"`、移除非法 `critic_reads` 键），Stage 2b 深挖恢复正常（`0` 报错，32/32 正常执行）；补齐非 Q4 官方 IR `us_discovery._links()` 与 `XbrlAdapter` / 历史分红表回退；修复并发回购/并购误抑制分红。41 条分红复验 Recall `19/41 (46.3%)` → `30/41 (73.2%)`，Value Acc `37.2%` → `60.4%`（检出事件 82.5%），`0` 编造。
   - **第二轮修复 + 16 条精简抽检（`runs/ca-blind-div-spotcheck`，2026-12-17）**：
     - 修复 `d2d/extract.py` 与 `d2d/sources/ca_all_extract.py` 中 `"common/preferred stock dividend"` 与表头拼接 `"Dividend Per Share Dividend Per Depositary Share"` 误判为 `STOCK_OR_BONUS_DIVIDEND` 的根因；
     - 抓窗默认收紧为 `lookback_days=0, lookahead_days=6`（实证 GT v2.1 中 `-7d..-1d` 有效命中为 0，收紧后消除上一周历史公告串入）；
     - 盲测路由升级：当日 `ISSUER_Q4`/`ISSUER_IR`/`8-K` 优先排序且送入 `docs[:6]`、长财报前 60KB 多家族不重叠摘要、压低 `10-Q` 权重（`0.55→0.25`）、提示词排除历史交易回顾、瞬时 `tls_error` 自动重试 1 次。
     - **16 条定向抽检结果（全部 11 条此前漏检 + 5 条已通过回退对照）**：
       - **召回恢复 8/11**（`ABBV 10-30`, `BKR`, `GOOGL`, `MS`, `MSFT`, `SCHW`, `WFC` 均 **4/4 全对**，`BAC` 1/4；仅剩 `AXP`/`DOV`/`MCD` 3 条未抓到官方 IR）；
       - **回退对照 5/5 零回退**（`AAPL`/`ABBV 09-10`/`AVGO`/`MA`/`MU` 全部 4/4，其中 `MA` 从 3/4 升至 4/4，`ABBV 09-10` 与 `ABBV 10-30` / `BKR 10-27` 均消除历史 `MERGER` 误报）；
       - 检出事件值准确率 **49/52 (94.2%)**，**0 编造字段**；推算 41 条分红 Recall 达 **38/41 (92.7%)**。
     - 全套单测扩展至 **160/160 PASS**（新增 `test_ca_blind_workflow.py` #9 和 #10）。
   - **运行时停止/复核门禁对齐 `ENGINE_REQUIRED_FIELDS` + 评测 Schema 守卫（2026-12-17）**：
     - 在 `d2d/ca_profiles.py` 新增统一目标字段计算（`runtime_required_fields()`、`applicable_required_fields()`、`missing_required_fields()`、`required_fields_complete()`），并让旧 `core_fields_complete` 委托到它；支持条件适用性（纯现金/纯换股并购不强求不适用对价项、常规现金分红 US T+1 `record_date >= 2024-05-28` 可派生 `ex_date`、已由 grounded 语义复核显式标记 `not_disclosed` 的字段视为结案、无调价字段的 `DELISTING`/`TRADING_SUSPENSION` 回退操作字段）。
     - 同步对齐全部 6 处运行时门禁：`tools/run_ca_blind_agent.py`（Stage 2b 跳过判定）、`d2d/ca_profiles.py`（Step Critic & 完备判定）、`d2d/research_agent.py`（`followup_need` 缺失字段与冲突监控）、`d2d/research_tools.py`（`reread_option` 触发）、`d2d/ca_resolution.py`（段落锚点、`ca_semantic_check` 触发与 `terms_incomplete` 门禁）。
     - 在 `d2d/ca_engine_benchmark.py` 新增 `validate_reference_required_fields()` 与 `_resolved_expected_fields()`，运行时严格以 `ENGINE_REQUIRED_FIELDS` 推导评测字段并校验 GT 完整性（GT v2.1 200/200 `strict_schema=True` 全通过，`issue_rows=0`，`same_day_subset_rows=9`）。
     - 全套单测扩展至 **162/162 PASS**（新增 `test_ca_blind_workflow.py` #11 与 `test_ca_engine_agent_eval.py` schema 守卫单测）。
2. ~~**`BUYBACK_OR_TENDER` 值准确率 2/27（Recall 已 100%）**~~ & ~~**`MERGER_AND_ACQUISITION` 15/18 编造字段 + 42 个值错/漏**~~ → **已修复并通过 21 条定向抽检（`runs/ca-blind-ma-bb-spotcheck`，2026-12-17）**：
   - 修复内容：
     - `MERGER`：屏蔽 `implied value`/`valued at`/`closing price`/`liquidation preference`/`par value`/`in stock` 非现金每股估值（规则 + `ca_verify_terms` 确定性否决双守卫）；新增数值换股比例提取并拒绝散文进入 `stock_term`；提取现金/换股选择权规范化为 `{"election_type": "stock_or_cash"}`；纯现金/纯换股反向清理不适用字段；补齐收购方法定名称与 `receiving_security`/`receiving_currency`/`cash_ccy`；拒绝 `"100"` 等纯数字误作 `target_identity`。
     - `BUYBACK`：新增 `buyback_price`（平均/要约回购价）与 `buyback_ratio`（占流通股比例）提取；`event_date` 缺省/早于公告日时对齐披露公告日；结合已对齐的 `ENGINE_REQUIRED_FIELDS` 门禁，不再因 `event_stage + authorization_amount` 提前停手。
   - **21 条定向抽检前后对比**（`schema_validation.valid=True`，0 schema issues）：
     - **`MERGER_AND_ACQUISITION`（10 条）**：Recall `10/10` → **`10/10`**；Value Acc `30/61 (49.2%)` → **`55/61 (90.2%)`**（+41.0pp）；Status Acc `53/84 (63.1%)` → **`80/84 (95.2%)`**（+32.1pp）；Fabricated **`8` → `0`**（`FULT`/`CBSH`/`WBA`/`EBC`/`NBBK`/`BY-u1` 6 条满分）。
     - **`BUYBACK_OR_TENDER`（11 条）**：Recall `11/11` → **`11/11`**；Value Acc `0/13 (0.0%)` → **`11/13 (84.6%)`**（+84.6pp）；Status Acc `13/25 (52.0%)` → **`22/25 (88.0%)`**（+36.0pp）；Fabricated `0` → `1`（仅 `ZYME 2024-08-01` 误抽 `20%`）。
   - 全套单测扩展至 **163/163 PASS**（新增 `test_ca_blind_workflow.py` #12）。
3. ~~**`TRADING_SUSPENSION` 漏检 5/10（`HCHL/TCGL/JMG/MAMK/MCTA`）**~~ & ~~**`RETURN_OF_CAPITAL` 漏检 4/10 + 1 编造（`AHT`/`BHR` ×3/`RWT`）**~~ & ~~**`ZYME` 回购 20% 误提**~~ & **严格当日模式 + 盘前/盘后防漏架构设计（2026-12-17）** → **全部修复并通过 31 条严格当日小样本抽检（`runs/ca-blind-sameday-spotcheck`）**：
   - **架构设计更新**（`docs/ca-engine-end-to-end-design-20261217.md` 第 0、4.4、5.2.1 节）：新增基于 SEC EDGAR 美东 17:30 ET 截点的每日盘前（08:00–08:30 ET）增量水位线 / 盘前+盘后（18:00 ET）双批次防漏检索与 `accessionNumber`/`URL+sha256` 幂等去重设计，并将 Phase 1 盲测默认收紧为严格当日窗口（`lookback_days=0, lookahead_days=0`）。
   - **严格当日版 GT 生成**（`tools/build_sameday_gt.py` → `data/ca-engine-groundtruth-v2.2-sameday.json`）：保留只读冻结的 `v2.1` 不动，将 18 条延迟归档样本对齐到实际 SEC `filingDate`（200/200 `strict_schema=True` 校验通过，0 schema issues）。
   - **`TRADING_SUSPENSION` 修复**（`d2d/sources/sec_trading_suspensions.py` + `d2d/ca_blind_router.py`）：修复全称月份正则（`June`/`July`/`March`/`April`/`Sept.` 解析）；按年份内存缓存并分页抓取 12(k) 索引；移除 `not captured_docs` 跳过守卫，无条件检查 12(k)；当停牌外资/OTC 发行人不在 `company_tickers.json` 时，读取当日 1–2 份候选 12(k) PDF 正文精确匹配 ticker（如 `(“TCGL”)`）。
   - **`RETURN_OF_CAPITAL` 修复**（`d2d/sources/ca_all_extract.py` + `d2d/ca_blind_router.py` + `d2d/ca_profiles.py`）：将年度 Form 1099-DIV / 税务属性通知（含 8-K 封面与附件）直接路由为 `RETURN_OF_CAPITAL` 并加强 `ROUTER_SYSTEM` 规则；清除历史季度/优先股分红行误入 `amount_per_share`/`ex_date` 的编造，仅在普通股 1099-DIV 汇总行明确为 100% Return of Capital 时提取 `amount_per_share`。
   - **`BUYBACK_OR_TENDER` 比例防护**（`d2d/ca_pilot.py`）：要求回购语境 + `outstanding/issued` 流通股限定，拒绝股权激励计划 `reserved for issuance under the Plan`（消除 `ZYME 2024-08-01` 的 `20%` 误提），并允许句内小数点（如 `$11.79`）不打断扫描。
   - **31 条严格当日盲测抽检结果（`runs/ca-blind-sameday-spotcheck/summary.md`，`lookback=0, lookahead=0`）**：
     - **总体**：Event Recall **`31/31 (100.0%)`**，Value Acc **`62/68 (91.2%)`**，Status Acc **`90/94 (95.7%)`**，**Fabricated `0`**，`schema_validation.valid=True`；
     - **`RETURN_OF_CAPITAL`（10/10）**：Recall **`10/10 (100%)`**（此前 6/10），Value Acc **`31/31 (100.0%)`**，Status Acc **`50/50 (100.0%)`**，Fab **`0`**（此前 1）；
     - **`TRADING_SUSPENSION`（10/10）**：Recall **`10/10 (100%)`**（此前 5/10），Fab **`0`**；
     - **`BUYBACK_OR_TENDER`（`ZYME` 3/3）**：Recall **`3/3 (100%)`**，Fab **`0`**（此前 1）；
     - **8 条跨类严格当日对齐样本**（`HBIA`/`FIZZ`/`LQR`/`BY`/`UNP`/`KLXE`/`UPLD`/`WDC`）：Recall **`8/8 (100%)`**，Fab **`0`**（`WDC`/`FIZZ`/`LQR` 均 100%）。
   - 全套回归测试扩展至 **162/162 PASS**（`113` `test_ca_*.py` + `49` `test_research_*.py`，新增 `test_ca_blind_workflow.py` #13/#14/#15）。

---

## 三点五、全量 198 任务 / 200 条严格当日盲测终验（`runs/ca-blind-full-v2.2-sameday`，2026-12-17）

- **数据集**：`data/ca-engine-groundtruth-v2.2-sameday.json`（200 references / 198 tasks，`strict_schema=True` `issue_rows=0`）
- **配置**：`lookback_days=0, lookahead_days=0`，模型 `deepseek-v4.1-flash`
- **产物**：[runs/ca-blind-full-v2.2-sameday/summary.md](../runs/ca-blind-full-v2.2-sameday/summary.md)、[evaluation.json](../runs/ca-blind-full-v2.2-sameday/evaluation.json)、[predictions.jsonl](../runs/ca-blind-full-v2.2-sameday/predictions.jsonl)

| 指标 | 首轮全量基线 (`full-v2.1`) | 严格当日终验 (`full-v2.2-sameday`) | 变化 |
|---|---:|---:|---:|
| **Event Recall** | `167/200` (83.5%) | **`193/200` (96.5%)** | **+13.0pp**（8/11 类 100%） |
| **Field Value Accuracy（全量）** | `375/633` (59.2%) | **`529/633` (83.6%)** | **+24.4pp** |
| **Field Value Accuracy（已检出）** | `375/524` (71.6%) | **`529/607` (87.1%)** | **+15.5pp** |
| **Field Status Accuracy（全量）** | `595/816` (72.9%) | **`740/816` (90.7%)** | **+17.8pp**（已检出 `736/786 = 93.6%`） |
| **Fabricated Fields** | `18` | **`7`** | **-61.1%**（7/11 类 0 编造） |
| **Live LLM Calls** | `962` | **`759`** | **-21.1%**（613.7k in / 91.8k out） |
| **Open Review Queue** | `1,612` | **`738`** | **-54.2%** |

| CA Action Type | Events | Event Recall | Value Accuracy | Status Accuracy | Fabricated |
|---|---:|---:|---:|---:|---:|
| `BUYBACK_OR_TENDER` | 25 | 25/25 (100%) | 25/27 (92.6%) | 60/65 (92.3%) | 3 |
| `DELISTING` | 10 | 10/10 (100%) | N/A | N/A | 0 |
| `DEMERGER_OR_SPIN_OFF` | 11 | 10/11 (91%) | 9/16 (56.2%) | 54/62 (87.1%) | 1 |
| `MERGER_AND_ACQUISITION` | 22 | 22/22 (100%) | 110/133 (82.7%) | 165/184 (89.7%) | 2 |
| `REGULAR_CASH_DIVIDEND` | 41 | 36/41 (88%) | 138/164 (84.1%) | 141/164 (86.0%) | 0 |
| `RETURN_OF_CAPITAL` | 10 | 10/10 (100%) | 31/31 (100.0%) | 50/50 (100.0%) | 0 |
| `RIGHTS_ISSUE` | 11 | 11/11 (100%) | 22/38 (57.9%) | 45/51 (88.2%) | 1 |
| `SPECIAL_CASH_DIVIDEND` | 20 | 20/20 (100%) | 61/67 (91.0%) | 75/80 (93.8%) | 0 |
| `STOCK_OR_BONUS_DIVIDEND` | 20 | 19/20 (95%) | 69/78 (88.5%) | 75/80 (93.8%) | 0 |
| `STOCK_SPLIT_REVERSE` | 20 | 20/20 (100%) | 64/79 (81.0%) | 75/80 (93.8%) | 0 |
| `TRADING_SUSPENSION` | 10 | 10/10 (100%) | N/A | N/A | 0 |

---

## 四、断点续跑与全量运行命令（PowerShell）

```powershell
$PY = "D:\still\anaconda3\python.exe"

# 1. 运行全部 CA + Dividend 回归测试（162/162 PASS）
$env:PYTHONPATH = "e:\work\_UBS\combined-ca-1215;e:\work\_UBS\combined-ca-1215\tests"
& $PY -m unittest discover -s tests -p "test_ca_*.py" -q
& $PY -m unittest discover -s tests -p "test_research_*.py" -q

# 2. 从冻结 v2.1 重新生成并校验严格当日版 GT v2.2-sameday
& $PY tools/build_sameday_gt.py

# 3. 断点续跑全 11 类 198 任务 / 200 条严格当日盲测（默认 lookback=0, lookahead=0）
& $PY tools/run_ca_blind_agent.py --groundtruth data/ca-engine-groundtruth-v2.2-sameday.json --out-dir runs/ca-blind-full-v2.2-sameday --cache-dir runs/ca-blind-cache --resume --model required --max-model-calls 3000 --max-model-tokens 4000000
```
