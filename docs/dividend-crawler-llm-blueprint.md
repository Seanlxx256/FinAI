# Dividend 爬虫 + LLM 引导工作流拆解与跨 CA 复刻蓝图

本文档基于仓库现有实现（只读梳理，未改动任何代码），系统整理 **现金派息（`CASH_DIVIDEND`）Workflow B** 的端到端「确定性爬虫 + LLM 引导规划 + 局部语义复核 + 接地硬校验」流程，并给出复刻到其他 10 类公司行动（CA）的**可复用骨架与需替换插槽清单**。

> [!IMPORTANT]
> **核心设计哲学（为什么它又准又省 Token？）**
> 1. **爬虫与规则管边界，LLM 管歧义**：所有网络抓取、URL 合法性、Tier-1 来源门禁、SHA256 快照绑定、原文 `quote + span` 接地校验、Token 预算上限全部由确定性代码强制执行；LLM 绝不直连网络、绝不自造 URL、绝不允许无原文摘录产出字段。
> 2. **绝不把全文直接灌给 LLM**：规划步只看精简 JSON 菜单（`max_output_tokens=240`）；读正文时先按关键词打分切出 Top-3 局部窗口（每段 ±450 字符，`max_output_tokens=300`）。
> 3. **早停门控 + 按需触发**：确定性初抓已补齐核心字段时直接跳过 Agent 循环；进入循环后仅在出现冲突、字段缺失、多候选竞争或抓源受阻时才调用 LLM。

---

## 一、端到端 5 阶段全景流程

主入口：[run_independent_discovery.py](file:///e:/work/_UBS/combined-ca-1215/tools/run_independent_discovery.py)

```mermaid
flowchart TD
    S0["Stage 0: 预算与隔离初始化\nrun_independent_discovery.py\nSharedClient + Fetcher + snapshots/"] --> S1

    S1["Stage 1: 确定性初抓 (0 LLM)\nus_discovery.discover()\nSEC EDGAR (8-K/6-K/10-Q) + Issuer IR"] --> G1{"_core_fields_complete()?\n核心字段是否已齐"}

    G1 -->|"是 (直接早停, 0 Agent Token)"| S3
    G1 -->|"否 (缺字段/无候选/源受阻)"| S2

    subgraph S2 ["Stage 2: 爬虫 + LLM 引导探索循环 (research_agent.investigate)"]
        direction TB
        O["Observe & Gap\nfollowup_need() + 统计失败原因/未读SEC"] --> M["Build & Rank Menu\n汇总 13 类合法工具动作 (取 Top 9)"]
        M --> T{"触发 LLM 规划?\n_planning_trigger / llm_planner"}
        T -->|"否 (单选项或高确定性恢复)"| RPick["规则取 rank 第一项"]
        T -->|"是 (多候选/缺字段/冲突/恢复)"| LPick["LLM choose() 选工具 + 精炼 query\nmax_output_tokens=240"]
        RPick --> ACT
        LPick --> ACT["Act: 执行确定性爬虫工具\n写入 snapshots/ (SHA256 锁定)"]
        ACT --> VER["Tier-1 门禁 + 规则初抽\n可选 _review_hints / step_critic"]
        VER --> STOP{"达到预算上限 / 菜单耗尽?"}
        STOP -->|"否"| O
        STOP -->|"是 (若仍无候选, 触发 _critic_reread 局部重读)"| S2END["落库 case-journals/ticker.sqlite\n输出 continuation 断点"]
    end

    S2END --> S3["Stage 3: 离线批处理文档复核\nus_batch.run()\n仅按 4 种路由条件对缺漏/歧义文档调 LLM\n(max_output_tokens=512)"]
    S3 --> S4["Stage 4: 归并、语义复核与审计落库\nresearch_resolution.build_cases()\nsemantic_check() + 跨文档互证 + 冲突检测\n-> publish_research_states() / review-queue.json"]
```

---

## 二、逐阶段代码级拆解

### Stage 0：输入准备、安全隔离与共享预算账本
* **参考数据加载**：[run_independent_discovery.py](file:///e:/work/_UBS/combined-ca-1215/tools/run_independent_discovery.py#L64-L98) 读取 `watchlist.json`（CIK）和 `ir.json`（`ir_home`、`official_archives`、`publisher_directory`）；缺失 CIK 时由 EDGAR 动态解析。
* **运行协议封存**：将窗口、tickers、`output_schema`、预算上限、代码指纹写入 `protocol.json`，支持 `--resume` 断点续跑且防配置漂移。
* **共享预算与哈希缓存（关键降本组件）**：[shared_client.py](file:///e:/work/_UBS/combined-ca-1215/d2d/ai/shared_client.py#L21-L83)
  * 所有模型调用都经过 `SharedClient(root/'model-budget.sqlite', ...)`。
  * 以 `digest([model_id, system, user, max_output_tokens])` 为主键：命中已完成请求直接返回缓存结果（**0 Token、0 延迟**）；未命中则先在 SQLite 中预留 `charge`，超预算直接返回 `shared_budget_exhausted`。
  * 预算切分：总预算拆成 `planner` 额度（默认 50%，按标的数 `cumulative_allowance()` 逐步释放，未用完自动滚存给下一标的）+ `document review` 保留额度（默认 50%）。
* **抓取与快照缓存**：所有 HTTP 抓取经过 [net.py](file:///e:/work/_UBS/combined-ca-1215/d2d/net.py) 的 `Fetcher`，带域名白名单（`allowed_hosts`）、robots.txt 检查、限速、以及按 URL 落盘的不可变字节快照（`.body` + `.json` sidecar + `sha256`）。

---

### Stage 1：确定性初抓 + 早停门控（零 LLM 开销）
* **初抓执行**：[run_independent_discovery.py](file:///e:/work/_UBS/combined-ca-1215/tools/run_independent_discovery.py#L297-L299) 调用 [us_discovery.py](file:///e:/work/_UBS/combined-ca-1215/d2d/us_discovery.py) 的 `discover()`（默认限时 150s）：
  1. 查 SEC EDGAR `submissions/CIK*.json`，在披露窗口内拉取最多 `max_filings=3` 份申报、`max_docs=2` 份正文/展品；
  2. 抓发行人注册的 `ir_home` 及最多 `max_ir_links=3` / `max_ir_pages=2` 页新闻稿；
  3. 对拿到的每份文档运行确定性正则/表格抽取器，生成 `candidates`（含 `field_suggestions`、`quote`、`span`），并记录所有失败尝试（`attempts`，区分 403/429/robots/模板壳页）。
* **早停门控**：[run_independent_discovery.py](file:///e:/work/_UBS/combined-ca-1215/tools/run_independent_discovery.py#L100-L116)
  * `_core_fields_complete(result)` 检查是否已有候选同时包含 `{"distribution_amount", "record_date", "pay_date"}`。
  * **若已完整，直接跳过整个 Stage 2 Agent 循环**（0 次规划调用、0 次额外网络请求），直接进入 Stage 3/4。

---

### Stage 2：爬虫 + LLM 引导探索循环（核心引擎）

实现位置：[research_agent.py](file:///e:/work/_UBS/combined-ca-1215/d2d/research_agent.py) + [research_tools.py](file:///e:/work/_UBS/combined-ca-1215/d2d/research_tools.py)

#### 2.1 状态与证据缺口评估（Observe & Gap）
每轮循环开始先调用 [followup_need()](file:///e:/work/_UBS/combined-ca-1215/d2d/research_agent.py#L143-L192)：
* 对已知候选通过 [assess_candidate()](file:///e:/work/_UBS/combined-ca-1215/d2d/research_tools.py#L554-L578) 做即时接地检查；
* 计算当前最需要解决的研究问题（`action`）：
  * `resolve_evidence_conflict`（同一事件多份官方源字段冲突，最高优）
  * `find_corroborating_official_terms`（缺字段，如缺币种/除息日/支付日）
  * `resolve_unbound_event`（识别到了宣告语句但未绑定出字段）
  * `check_for_later_disclosure`（已有完整候选，检查是否有更晚披露）

#### 2.2 工具菜单动态构建（13 种标准化 Action）
规则层根据当前已抓页面、robots.txt、SEC 申报清单、失败记录动态拼装候选动作池，按 `rank` 排序、去重（`_visit_key` 过滤 `utm_*` 等跟踪参数）、剔除被封禁域名（`blocked_hosts | denied_origins`），**最多只给 LLM 看 Top 9 项**：

| 类别 | 工具名（`tool`） | 类型 | 作用与触发时机 |
|---|---|---|---|
| **Issuer 导航** | `search_archive` | navigate | 翻阅 IR 新闻列表页、官方归档页、股息历史页、兄弟 newsroom |
| | `search_feed` | navigate | 解析 RSS/Atom Feed |
| | `search_sitemap` | navigate | 解析 `robots.txt` 声明的 sitemap（每域名限 3 次） |
| | `search_site` | navigate | 使用官网页面上观测到的站内 GET 搜索表单（支持 LLM 精炼 `query`） |
| **Issuer 读取** | `read_release` | read | 抓取并解析单篇官方新闻稿，运行规则抽取 |
| | `read_linked_release_pdf` | read | 当网页是 JS/模板壳页时，下载页面唯一绑定的官方公告 PDF |
| | `read_issuer_dividend_registry` | read | 下载官网股息历史页直链的 `.xlsx` 历史表做交叉补全 |
| **SEC 定向补读** | `read_indexed_sec_release` | read | 读取初抓未打开的 SEC 申报（如 8-K Item `8.01`）或搜索命中的合法 EDGAR URL |
| **官网源发现** | `confirm_exchange_profile` / `confirm_sec_filing_origin` | read | 当主 IR 域名缺失或被拒时，从 Nasdaq/NYSE 档案或 SEC 申报中验证发行人官方域名并动态注册新 Fetcher |
| **外部线索检索** | `search_official_domain` / `search_publisher_index` | navigate | 通过索引（如 GDELT）按域名/公司检索线索 URL（支持 LLM 精炼 `query`） |
| | `search_publisher_archive` / `read_attributed_release` | navigate/read | 当官网全被拒或耗尽时，查 Nasdaq 发布目录寻找带署名线索 |
| | `search_disclosure_web` | navigate | Brave / OpenAI Web Search 兜底（仅返回 URL 线索，**永不直接把搜索摘要当证据**，命中官方或 SEC URL 后再转回 `read_*` 工具核实） |
| **局部深度重读** | `inspect_primary_passage` | read | 规则漏抽或金额缺失时，用 LLM 对已锁定快照的局部段落做 `semantic_check()` |

> **导航/读取预算保护**（[research_agent.py](file:///e:/work/_UBS/combined-ca-1215/d2d/research_agent.py#L803-L804)）：在 `max_actions` 中强制保留至少 1–2 次给 `read` 类动作（`navigation_cap = max_actions - reserved_reads`），防止 Agent 把步数全花在翻目录/搜索上却没读到正文。

#### 2.3 LLM 规划触发与受约束决策（Plan）
* **何时触发 LLM**：[research_agent.py](file:///e:/work/_UBS/combined-ca-1215/d2d/research_agent.py#L214-L226)、[L975-L986](file:///e:/work/_UBS/combined-ca-1215/d2d/research_agent.py#L975-L986)
  * 菜单只有 1 项或明显只需走源确认/兜底时，直接按规则执行，**不花 LLM 调用**；
  * 当出现以下任一触发器（或开启 `llm_planner=1`）时，才调 [choose()](file:///e:/work/_UBS/combined-ca-1215/d2d/research_agent.py#L282-L326)：
    1. `official_evidence_conflict`（官方证据冲突）
    2. `targeted_evidence_gap`（明确字段缺失且有针对性检索选项）
    3. `search_recovery`（主站被封/JS 壳页/连续翻 sitemap 无果等恢复场景）
    4. `competing_release_candidates`（多个高分新闻稿难分伯仲）
    5. `source_recovery_after_observation`（上一步失败需要换路）
* **发给 LLM 的极简上下文**（典型仅 **500–900 input tokens**）：
  * `ticker`, `window`, `gap`, `source_gaps`（含具体失败原因，如 403 vs robots）, `candidates`（仅字段摘要，不含正文）, `unread_filings`（SEC 未读列表）, `prior[-3:]`（最近 3 步摘要）, `options`（最多 9 条 `[序号, tool, label, path_tail]`）。
* **强制输出格式与兜底**（`max_output_tokens=240`）：
  * 必须返回 `{"reason": "...", "pick": N}`（检索类工具可选附带校验过的 `query`）。
  * JSON 解析失败、序号越界、非法 query → **记录审计后自动回退到规则第一名 `menu[0]`**，永不中断流程。

#### 2.4 执行、来源门禁、容错降级与收尾重读（Act & Verify）
1. **执行与防篡改**：抓取后先用 `pinned_pair()` 校验磁盘快照 SHA256；若遇 429/反爬挑战/非 path robots 拒绝，立即将该域名加入 `blocked_hosts` 不再重试。
2. **Wayback 兜底**：若实时官网被拒且剩余时间 > 90s，调用 `_archived_candidate()` 从 Wayback 抓取发行人原页面快照（仍保持 Primary 来源属性）。
3. **动态扩源**：若抓到的页面链接到了同根域兄弟新闻站（`linked_news_sites`）或交易所档案确认了新官网（`advance_origin`），动态签发同源 Fetcher 加入菜单。
4. **Tier-1 来源铁律**：[research_agent.py](file:///e:/work/_UBS/combined-ca-1215/d2d/research_agent.py#L1059-L1071) 强制校验 `source_tier == 1`（SEC 或已确认发行人官网），任何第三方/通稿站直接写入 `non_primary_rejected` 丢弃。
5. **可选单步复核**：支持 `--review-candidates 1`（`_review_hints` 局部核对规则字段）和 `--step-critic 1`（`step_critic` 审查上一步是否跑偏）。
6. **循环结束兜底重读（`_critic_reread`）**：[research_agent.py](file:///e:/work/_UBS/combined-ca-1215/d2d/research_agent.py#L381-L462)、[L1107-L1115](file:///e:/work/_UBS/combined-ca-1215/d2d/research_agent.py#L1107-L1115)
   * 如果整轮探索结束仍没有目标候选，从未评估过的已锁定 SEC/Issuer 官方快照中取最多 2 篇，调用 `semantic_check()` 做局部段落重读，捞回规则漏掉的非标准表述。
7. **防崩溃审计日志**：每步先写 `planning_reserved` / `planned`，执行完写 `observed`，全程写入 SQLite 哈希链（`case-journals/{ticker}.sqlite`），崩溃后绝不重复扣费或重复发外部请求。

---

### Stage 3 & Stage 4：局部窗口抽取、接地硬校验与案例归并

实现位置：[us_batch.py](file:///e:/work/_UBS/combined-ca-1215/d2d/us_batch.py) + [research_resolution.py](file:///e:/work/_UBS/combined-ca-1215/d2d/research_resolution.py)

#### 3.1 批量文档复核（Stage 3：`us_batch.py`）
* 对所有标的和文档做去重（按内容 `sha256` 建表，同一份公告不重复分析）。
* **按路由触发 LLM**（`_MODEL_ROUTES`）：仅对 `incomplete_or_ambiguous` / `bounded_inventory` / `no_rule_event` / `audit_sample` 四类文档调度模型，输出上限仅 `_OUTPUT_LIMIT = 512`。

#### 3.2 局部语义复核与“零幻觉”接地机制（Stage 4：`semantic_check()`）
这是 Dividend 流程**最值得其他 CA 复刻的核心代码**（[research_resolution.py](file:///e:/work/_UBS/combined-ca-1215/d2d/research_resolution.py#L57-L184)）：

1. **关键词打分切片（`passages()`）**：
   * 绝不截文档开头前 N 千字（那是导航栏/封面/免责声明）。
   * 扫描全文所有关键词命中点，按周围 `[-260, +420]` 字符内的共现特征打分（如 `per share` +6、`shareholders of record` +4、`payable` +3、金额 +3、日期 +2）。
   * 取分数最高、不重叠的 **Top-3 窗口（每个窗口 `[-450, +480]` 字符，合并上限 1,400 字符）**。
2. **精简语义判定（`semantic_check()`）**：
   * 仅把这 ≤3 段短文本发给 LLM（`max_output_tokens=300`）。
   * 让模型做两件事：① 判断事件性质 `kind ∈ {current, historical, conditional, other_security, unclear}`（过滤历史回顾、条件声明、优先股干扰）；② 给出 ≤450 字的**原文逐字引用 `quote`** 及各字段的 `[标准化值, 原文短语]`。
3. **规则一票否决（`passage_terms()` + `valid_span()`）**：
   * `s.count(quote) == 1`：引用必须原文逐字唯一出现，算出精确字符偏移 `[lo, hi]`。
   * 每个字段短语必须在 `quote` 中唯一出现，且经由 `_check_amount` / `_check_date` 确定性解析器重新验算一致（如发现 `"increased from $0.50 to $0.55"` 错抽成旧金额 `0.50` 直接拒收 `prior_dividend_rate`；`pay_date < record_date` 直接拒收 `payment_precedes_record_date`）。
   * 任何通不过接地校验的字段直接丢弃并记录 `field_rejections`，**LLM 无法注入幻觉值**。
4. **跨文档互证与状态机（`build_cases()` + `publish_research_states()`）**：
   * 合并规则抽取、批量模型抽取、局部复核抽取三路结果，用 `compare()` 比对差异；
   * 跨同日官方源互补币种/类别（`add_component_evidence` / `add_currency_evidence` / `attach_dividend_registries`）；
   * 最终生成不可变版本化状态：`awaiting_event_signoff`（无冲突待签收）/ `human_review_required`（有冲突或缺失进 `research_human_hold`）/ `needs_evidence`（待继续抓源）。

---

## 三、4 处 LLM 调用点总览（对比为何 Token 极省）

| 调用点 | 代码位置 | 输入形态 | `max_output_tokens` | 触发条件 | 失败/幻觉防护 |
|---|---|---|---|---|---|
| **1. 导航规划** `choose()` | [research_agent.py](file:///e:/work/_UBS/combined-ca-1215/d2d/research_agent.py#L282) | 精简任务状态 + Top-9 菜单 JSON（无正文） | `240` | 多候选/缺字段/冲突/源恢复（或 `llm_planner=1`） | 越界/非法 JSON 自动回退 `menu[0]`；URL 必须在白名单菜单内 |
| **2. 单步纠偏** `step_critic()` | [research_agent.py](file:///e:/work/_UBS/combined-ca-1215/d2d/research_agent.py#L245) | 上步结果 + 缺口 + Top-9 菜单 | `200` | 可选（默认关，`--step-critic 1`） | 仅建议重排菜单，无直接写字段权限 |
| **3. 局部段落复核** `semantic_check()` | [research_resolution.py](file:///e:/work/_UBS/combined-ca-1215/d2d/research_resolution.py#L161) | 关键词打分 Top-3 短窗口（每段 ~900 字） | `300` | 规则漏抽/缺金额/有冲突/循环结束零命中 | 强制 `valid_span` + 唯一子串 + 字段解析器一票否决 |
| **4. 离线文档复核** `us_batch` | [us_batch.py](file:///e:/work/_UBS/combined-ca-1215/d2d/us_batch.py#L33) | 精选相关 chunk（[chunks.py](file:///e:/work/_UBS/combined-ca-1215/d2d/ai/chunks.py)） | `512` | 仅 4 类路由命中文档（规则完整不触发） | Schema 校验 + `grounded_rows()` span 重锚定 + 规则比对 |

> [!TIP]
> 对比新 11 类盲测（[ca_agent.py](file:///e:/work/_UBS/combined-ca-1215/d2d/ca_agent.py)）单次塞入 **5×7,000 = 35,000 字符原文 + `max_output_tokens=8192` + 未关 thinking**，Dividend 流程的每个调用点都是**极短输入 + 极短输出 + 硬门控跳过 + SQLite 哈希缓存**。

---

## 四、其他 10 类 CA 复刻蓝图：复用骨架 vs 替换插槽

### 4.1 可 100% 原样复用的通用基础设施（0 领域耦合）

以下模块几乎完全与“派息”无关，其他 CA 可直接复用：
* **网络与快照层**：[net.py](file:///e:/work/_UBS/combined-ca-1215/d2d/net.py)、[snapshots.py](file:///e:/work/_UBS/combined-ca-1215/d2d/snapshots.py)、[robots.py](file:///e:/work/_UBS/combined-ca-1215/d2d/robots.py)、[transport.py](file:///e:/work/_UBS/combined-ca-1215/d2d/transport.py)、[wayback.py](file:///e:/work/_UBS/combined-ca-1215/d2d/wayback.py)
* **内容解析层**：`d2d/content/`（HTML/PDF/表格解码与质量判定：`ok` / `js_shell` / `template_shell` / `access_challenge`）
* **官网源发现与搜索层**：[issuer_origin.py](file:///e:/work/_UBS/combined-ca-1215/d2d/issuer_origin.py)、[disclosure_search.py](file:///e:/work/_UBS/combined-ca-1215/d2d/disclosure_search.py)、[source_tier.py](file:///e:/work/_UBS/combined-ca-1215/d2d/source_tier.py)、[release_recovery.py](file:///e:/work/_UBS/combined-ca-1215/d2d/release_recovery.py)
* **模型客户端、预算、缓存与审计层**：[client.py](file:///e:/work/_UBS/combined-ca-1215/d2d/ai/client.py)（注意给所有 profile 统一补齐关闭 thinking 参数）、[shared_client.py](file:///e:/work/_UBS/combined-ca-1215/d2d/ai/shared_client.py)、[usage.py](file:///e:/work/_UBS/combined-ca-1215/d2d/ai/usage.py)、[batch_audit.py](file:///e:/work/_UBS/combined-ca-1215/d2d/batch_audit.py)
* **Agent 状态机主循环骨架**：[research_agent.py](file:///e:/work/_UBS/combined-ca-1215/d2d/research_agent.py) 的菜单去重/排序、预算预留、崩溃恢复、`blocked_hosts` 熔断、动态扩源、断点续跑机制。

### 4.2 必须抽离的 8 个 `CAProfile` 可插拔插槽

目前 Dividend 逻辑硬编码在 4 个文件里；只要把以下 **8 个插槽** 统一收口到一份声明式 `CAProfile` 注册表（基于已有的 [task_profiles.py](file:///e:/work/_UBS/combined-ca-1215/d2d/ai/task_profiles.py) + [ca_action_spec.py](file:///e:/work/_UBS/combined-ca-1215/d2d/ca_action_spec.py) 扩展），即可让一套引擎跑通全部 11 类 CA：

| # | 插槽名称 | 当前 Dividend 硬编码位置 | 复刻到其他 CA 时如何配置 |
|---|---|---|---|
| **1** | **核心字段与早停规则** `core_fields` / `is_complete()` | [run_independent_discovery.py](file:///e:/work/_UBS/combined-ca-1215/tools/run_independent_discovery.py#L100)（`_core_fields_complete`）<br>[research_agent.py](file:///e:/work/_UBS/combined-ca-1215/d2d/research_agent.py#L151)（`followup_need`） | 读取 `CAProfile.required_fields`（对接 [ca_action_spec.py](file:///e:/work/_UBS/combined-ca-1215/d2d/ca_action_spec.py)），不再写死 `amount/record_date/pay_date`。 |
| **2** | **规划与复核 Prompt** `plan_system` / `critic_system` / `context_system` | [research_agent.py](file:///e:/work/_UBS/combined-ca-1215/d2d/research_agent.py#L29)（`PLAN_SYSTEM`）<br>[research_resolution.py](file:///e:/work/_UBS/combined-ca-1215/d2d/research_resolution.py#L41)（`CONTEXT_SYSTEM`） | `plan_system` 直接复用并完善 [task_profiles.py](file:///e:/work/_UBS/combined-ca-1215/d2d/ai/task_profiles.py)；按家族模板化生成 `context_system`（指定该家族的 `terms` 键与反误判提示，如区分回购“授权”与“实际执行”）。 |
| **3** | **SEC 申报表单与 Item 路由** `sec_forms` / `priority_items` / `lookback_days` | [research_agent.py](file:///e:/work/_UBS/combined-ca-1215/d2d/research_agent.py#L676)（硬编码 `8.01`）<br>[research_tools.py](file:///e:/work/_UBS/combined-ca-1215/d2d/research_tools.py#L525)（硬编码 `8-K/6-K/10-Q`） | 按 CA 注入优先表单与窗口，例如：`MERGER`（`8-K 1.01/2.01`, `S-4`, `425`, `DEFM14A`, `SC 13E3`）、`BUYBACK`（`SC TO-I/T`, `8-K 7.01/8.01`, `10-Q/K`）、`DELISTING`（`25`, `25-NSE`, `8-K 3.01`）、`RIGHTS_ISSUE`（`S-3`, `424B5`, `8-K 1.01/3.02`）。 |
| **4** | **特殊主源工具插件** `extra_source_tools` | 仅 Dividend 有 `read_issuer_dividend_registry`（`.xlsx` / 股息表） | 为 `TRADING_SUSPENSION` 注册 `read_sec_12k_order`（已有 [sec_trading_suspensions.py](file:///e:/work/_UBS/combined-ca-1215/d2d/sources/sec_trading_suspensions.py)）；为 `DELISTING` 注册交易所退市通知抓取（Form 25 / NYSE / Nasdaq notices）。 |
| **5** | **IR 链接分类词典与搜索词模板** `link_keywords` / `search_queries` | [research_tools.py](file:///e:/work/_UBS/combined-ca-1215/d2d/research_tools.py#L24-L33)（`_RATE`, `_ACTION`, `_DIVIDEND_HISTORY`）<br>[research_agent.py](file:///e:/work/_UBS/combined-ca-1215/d2d/research_agent.py#L196)（`_term_searches`）、[L867-L893](file:///e:/work/_UBS/combined-ca-1215/d2d/research_agent.py#L867-L893)（Web 恢复 query） | 将 URL/标题打分词典、站内搜索默认词、Web Search 恢复 hint 全部参数化（如 `stock split ratio effective date`、`merger agreement consideration closing`、`share repurchase authorization`、`delisting Form 25`）。 |
| **6** | **确定性候选抽取器** `rule_extract(doc)` | [research_tools.py](file:///e:/work/_UBS/combined-ca-1215/d2d/research_tools.py#L21)（`_candidate` / `extract_dividend_fields`） | 接入并按家族路由到现有的 [ca_extract.py](file:///e:/work/_UBS/combined-ca-1215/d2d/sources/ca_extract.py) / [ca_all_extract.py](file:///e:/work/_UBS/combined-ca-1215/d2d/sources/ca_all_extract.py)，统一输出带 `quote` + `span` 的 `field_suggestions`。 |
| **7** | **关键词段落窗口切片器** `select_passages(text, candidate)` | [research_resolution.py](file:///e:/work/_UBS/combined-ca-1215/d2d/research_resolution.py#L57-L90)（`passages()` 硬编码股息词典） | 保留“全文扫描 → 周边共现打分 → 非重叠 Top-3 窗口（±450 字符）”算法不变，仅把锚词与加分词典做成 `CAProfile.passage_anchors` + `boost_terms`。 |
| **8** | **字段接地校验器与冲突规则** `verify_terms(quote, span, proposals)` | [research_resolution.py](file:///e:/work/_UBS/combined-ca-1215/d2d/research_resolution.py#L91-L159)（`passage_terms()`） | 保留 `quote` 唯一子串校验与 `[lo, hi]` 偏移校验不变，按字段类型注册通用校验器：`decimal/money`、`iso_date`、`ratio`（如 `10-for-1`）、`enum`（`status/event_stage/exchange`）、`ticker`（需显式交易所前缀）、`date_order`（如 `record_date <= effective/payment_date`）。 |

---

### 4.3 11 类 CA 复刻配置速查矩阵

| CA 家族 | 主力官方源（优先级） | 关键 SEC Form / Item | 早停核心字段（示例） | 段落打分高权重词（示例） |
|---|---|---|---|---|
| `REGULAR_CASH_DIVIDEND` | SEC 8-K + Issuer IR/历史表 | `8-K (8.01/2.02)`, `6-K`, `10-Q` | `amount_per_share`, `record_date`, `payment_date` | `per share`, `of record`, `payable` |
| `SPECIAL_CASH_DIVIDEND` | SEC 8-K + Issuer IR | `8-K (8.01/7.01)`, `6-K` | `amount_per_share`, `is_special`, `record_date`, `payment_date` | `special cash dividend`, `one-time`, `of record` |
| `RETURN_OF_CAPITAL` | SEC 8-K/19a-1 + Issuer 税务页 | `8-K`, `N-CSR`, `19a-1` notice | `distribution_nature`, `amount_per_share`/`tax_year`, `record_date` | `return of capital`, `Section 19`, `tax character` |
| `STOCK_SPLIT_REVERSE` | SEC 8-K/PRE14A + Issuer IR | `8-K (5.03/8.01)`, `DEF 14A`, `10-Q` | `ratio`/`new_per_old`, `effective_date`/`market_effective_date` | `split`, `for-one`, `split-adjusted`, `effective` |
| `STOCK_OR_BONUS_DIVIDEND` | SEC 8-K + Issuer IR | `8-K (8.01)`, `6-K` | `ratio`, `security_issued`, `record_date`, `distribution_date` | `stock dividend`, `bonus share`, `payable in shares` |
| `BUYBACK_OR_TENDER` | SEC 8-K/SC TO + Issuer IR | `SC TO-I/T`, `8-K (7.01/8.01)`, `10-Q/K` | `event_stage`, `authorization_amount` / `price_range`, `expiration_date` | `repurchase`, `authorization`, `tender offer`, `million/billion` |
| `MERGER_AND_ACQUISITION` | SEC 8-K/S-4/425 + 双方 IR | `8-K (1.01/2.01)`, `S-4`, `425`, `DEFM14A` | `target`, `consideration`, `status`, `completion_date` | `merger agreement`, `per share in cash`, `closing`, `acquire` |
| `DEMERGER_OR_SPIN_OFF` | SEC 8-K/Form 10 + 双方 IR | `Form 10/10-12B`, `8-K (2.01/8.01)` | `parent_ticker`, `child_ticker`, `record_date`, `completion_date` | `spin-off`, `separation`, `distribution ratio`, `NYSE:/NASDAQ:` |
| `RIGHTS_ISSUE` | SEC S-3/424B5/8-K + IR | `424B5`, `S-3`, `S-1`, `8-K (1.01/3.02)` | `subscription_ratio`, `subscription_price`, `record_date`, `subscription_period` | `rights offering`, `subscription price`, `transferable`, `expire` |
| `DELISTING` | SEC Form 25 / 8-K 3.01 + 交易所 | `25`, `25-NSE`, `8-K (3.01)`, `15` | `exchange`, `reason`, `voluntary`, `last_trading_date`/`effective_date` | `delist`, `Form 25`, `Item 3.01`, `last day of trading` |
| `TRADING_SUSPENSION` | **SEC 12(k) 停牌令** + 交易所公告 | SEC 12(k) Order, `8-K (3.01)` | `market`, `reason`, `suspension_start`, `suspension_end` | `Section 12(k)`, `trading suspension`, `commencing`, `terminating` |

---

## 五、复刻实施时的 4 条硬性建议（避免再出现百万 Token 爆炸）

1. **盲测场景先做“零/低成本分流”，再进对应 `CAProfile`**：
   * 如果入口像 `run_ca_benchmark.py` 一样**未知 CA 类型**（只给 `ticker + announcement_date`）：先用确定性初抓（SEC + 12(k) + IR）拿文档 → 用规则/轻量分类器（只看标题 + 命中的短句，不喂全文）判定候选 CA 家族 → 再进入对应 `CAProfile` 的 `investigate()` / `semantic_check()`，**绝不把 11 类 Schema + 5 篇全文一次灌给 LLM**。
2. **统一关闭推理模型 thinking Token**：
   * 在 [client.py](file:///e:/work/_UBS/combined-ca-1215/d2d/ai/client.py#L387-L388) 中不只针对 `qwen_chat*`，应为所有结构化规划/抽取调用显式关闭或限制 reasoning tokens，并将规划/抽取的 `max_output_tokens` 严格锁在 `240` / `400` / `600`。
3. **所有新 CA 调用必须统一接入 `SharedClient`**：
   * 复刻后自动获得 SQLite 预算硬上限、按请求哈希 0 Token 缓存、崩溃不重扣费的能力。
4. **先用 1 个非股息家族跑通闭环再铺开**：
   * 建议按难度阶梯推进：**`STOCK_SPLIT_REVERSE`（结构最像股息，验证插槽抽象）→ `BUYBACK_OR_TENDER` / `DELISTING`（验证多阶段/专用 Form 25）→ `MERGER` / `SPIN_OFF`（验证长周期与双主体）→ 其余 5 类**。
