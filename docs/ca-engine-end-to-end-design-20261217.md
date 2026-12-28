# CA Engine：从 GT 验证到每日 Trading 交付的端到端设计

日期：2026-12-17  
状态：Draft for review（桥接设计）  
范围：美国市场（US-only）；11 类 canonical Corporate Actions  
定位：把现有三块设计连成一条可执行链路——Agent 对 ground truth 的验证、每日按票池运行、Trading 结果交付。

---

## 0. 文档定位

### Daily空结果口径补充（2026-12-18）

真实daily没有GT，不得仅凭空结果判定发现失败。完整有效检查后的结论为“截至本次截止时间，在配置监控范围内未发现新增披露”，不承诺全网零遗漏。Agent结束与coverage完整分开判断；检查失败记录部分完成，已发现的有效更新仍保留。无新增披露不代表字段永久未披露或事件结案。旧NO_CA/NONE不得覆盖已有open事件状态。详见 [Daily空结果判定与覆盖边界](ca-daily-empty-result-policy-20261218.md)，本补充优先于下文可能引起“绝对无事件”误解的旧表述。

### 公告节点与 daily 补全分开核验（2026-12-18 补充）

同一经济事件的不同日期公告分别建立GT记录：各自仅用该日可得证据独立评分；首次公告B类不因后续补齐而改写成A。daily工作流另外检验增量发现、同事件关联、required字段补全与延迟。BGSF示例为9月11日公告节点B、9月16日补充公告节点A，二者关联同一经济事件及不同版本。规范见 [公告日期与后续补全验证设计](ca-announcement-and-followup-validation-design-20261218.md)。该补充优先于将后续证据回填进首次公告评分的实现方式，尚未直接修改冻结GT或运行代码。


### 2026-12-18 评分口径更新（优先于本文旧版指标展示）

后续调优与 Webapp 的主正确率统一采用 **(A+B)/(A+B+C)**：A=全部适用 required 均有正确值；B=当日可得 required 已全部找对，其余未披露；C=未找全或取错；D=不参与引擎字段评分，排除分母。采用冻结 GT 的 Contract 口径，不以 Agent 自报未披露替代 GT。A/B 中的误填、状态错误继续单列，不能据此自动认定 READY。每轮必须输出总体、按类型分类表及逐条分组，并比较修复和回退。

详细定义、200条基线及验收要求见 [Required 字段完整性评分规范](ca-required-completeness-scoring-20261218.md)。当前基线 **A=69、B=52、C=59、D=20；正确率121/180=67.2%**。事件召回率、字段值/状态正确率改为辅助诊断指标。退市、停牌业务逻辑本轮不修改。

本文不重新定义已经冻结的字段和状态，而是补齐它们之间缺失的连接：

| 现有设计 | 回答的问题 | 在本文中的位置 |
|---|---|---|
| [agent-workflow-20261211.md](agent-workflow-20261211.md) | Dividend 公告日任务的初始工作流、来源分支、字段 grounding、置信度设想 | 作为方法参考，**不作为最终引擎口径** |
| [ca-engine-required-fields-workflow-design-20261216.md](ca-engine-required-fields-workflow-design-20261216.md)、[ca-engine-final-design-20261216.md](ca-engine-final-design-20261216.md) | Agent 如何识别 action type，并输出引擎 required terms 和 field_status | 第一阶段 |
| [ca-engine-gt-v2-design-20261216.md](ca-engine-gt-v2-design-20261216.md)、[ca-engine-groundtruth-v2.1-freeze-20261216.md](ca-engine-groundtruth-v2.1-freeze-20261216.md) | 当前 GT 的字段、状态、分组和评分口径 | 第一阶段 |
| [ca-daily-status-architecture-20261215.md](ca-daily-status-architecture-20261215.md) | 每日 sweep 后的四维状态、T 日、人工介入、版本与推送原则 | 第二阶段 |
| [ca-event-chains-20261216.md](ca-event-chains-20261216.md) | 后续公告补字段、日期节点和 open-chain 队列 | 第二阶段字段补全 |
| [ca-price-adjustment-fields-20261216.md](ca-price-adjustment-fields-20261216.md) | 价格调整需要哪些字段，哪些来自公告、哪些来自市场数据 | Trading 交付边界 |

### 本文新增的桥接决策

1. 把 **“已知公告日的抽取验证”** 与 **“未知公告日的每日发现”** 分开：第一阶段验证抽取，第二阶段先发现候选事件，再调用同一套 Agent。
2. 生产环境使用**稳定的经济事件 ID**；GT 中的 later-date node 与生产版本不是同一概念。
3. `READY` 的字段口径统一到引擎 required terms，不再单独维护一套旧的执行字段清单。
4. “置信度”采用**确定性的枚举等级**，不输出未经校准的概率百分比；四维状态仍是权威判定。
5. Trading 只消费 `VERIFIED + READY` 的事件；补充字段、修订、撤回、消费确认必须有明确语义。
6. **实盘盘前/盘后防漏调度与严格当日公告口径统一**：围绕 SEC EDGAR 美东 17:30 截点设计每日盘前增量水位线（或盘前 + 盘后双批次）抓取与幂等去重，并将 Phase 1 盲测抽取对齐到严格当日公告日（`lookback=0, lookahead=0`），消除向未来多看几天的前视偏差。

---

## 1. 目标与非目标

### 1.1 目标

**Phase 1：Agent 抽取能力验证**

- 将 Dividend 已验证的工作流思路迁移到全部 11 类 CA。
- 以 `ticker + announcement_date` 为输入，验证 Agent 能否发现事件、判断 action type，并按引擎 required terms 输出字段及字段状态。
- 使用冻结的 engine GT v2.1 给出按 action type 分组的正确率和证据质量。
- 只有通过准入 Gate 的 action type 才有资格进入每日生产。

**Phase 2：每日票池覆盖、字段补全与 Trading 交付**

- 按指定 ticker 名单每日发现新 CA，持续追踪同一事件直到完成、取消或退市等终态。
- 维护每个事件的 `event_state / verification_state / readiness_state / coverage_state`。
- 对公告时未披露的字段，按后续官方文件持续补齐，保留完整字段历史。
- 输出事件级置信度、字段级证据、价格调整日和给 Trading 的版本化结果包。
- 只有 `VERIFIED + READY` 的事件进入 Trading 通道；所有失败与来源缺口可审计。

### 1.2 非目标

- 不涉及下单或执行交易；Trading 的消费侧负责实际交易动作。
- 不在本设计中计算最终调价价格；价格、汇率、交易所日历等外部输入由市场数据服务提供。
- 初始阶段不扩展到 AU 等市场，不在美国 `required` 字段中包含 `franking`。
- `DELISTING`、`TRADING_SUSPENSION` 保留为事件类型，但不进入当前引擎的价格调整评分。
- 不修改已经冻结的 v1 / v2.1 ground truth 文件。
- 不把 JGLO 的日常监控数据库或 US-DIST 的申报核验状态直接当作本生产链路的输入。

---

## 2. 端到端总图

```mermaid
flowchart TD
    subgraph P1["Phase 1 · 已知公告日：抽取验证"]
        A1["Engine GT v2.1<br/>200 references / 198 tasks"] --> A2["无答案泄漏任务构造<br/>ticker + announcement_date"]
        A2 --> A3["官方来源抓取<br/>SEC EDGAR / SEC 12(k)<br/>Issuer IR (Q4 + 非 Q4 页/RSS/Sitemap)"]
        A3 --> A4["Classifier<br/>action_type + stage"]
        A4 --> A5["Typed extraction<br/>engine required terms"]
        A5 --> A6["确定性 grounding<br/>value / status / evidence"]
        A6 --> A7["Evaluator<br/>event / value / status / fabrication"]
        A7 --> A8{"Gate A<br/>按 action type 准入"}
    end

    subgraph P2["Phase 2 · 每日票池覆盖"]
        B1["注册 ticker + 来源矩阵"] --> B2["Daily sweep<br/>capture + coverage"]
        B2 --> B3["Candidate event discovery<br/>ticker + window"]
        B3 --> B4["Candidate → 已知候选公告日"]
        B4 --> B5["复用 Phase 1 Agent<br/>ticker + candidate announcement_date"]
        B5 --> B6["事件识别与去重<br/>event_id / event_version"]
        B6 --> B7["字段补全<br/>后续官方文件 → 新版本"]
        B6 --> B8["四维状态 + 置信度"]
        B7 --> B8
        B8 --> B9{"Gate B<br/>每日 shadow 验收"}
    end

    subgraph P3["Trading 交付"]
        C1["Gate C<br/>受控 trading channel"]
        C2["READY / CORRECTION / WITHDRAWAL"]
        C3["消费确认、重放、修订可追溯"]
    end

    A8 --> B1
    B9 --> C1
    C1 --> C2
    C2 --> C3
```

这套结构有两个重要边界：

- **Phase 1 测的是“给定公告日时的抽取能力”**，不包含每日系统自己发现公告日的难度。
- **Phase 2 的 discovery 输入是 ticker + 时间窗口**；发现到候选事件后，才把候选公告日传给 Phase 1 的同一个 Agent，保持 benchmark 与生产的抽取契约一致。

---

## 3. 统一契约

### 3.1 五个职责分开

| 组件 | 负责 | 不负责 |
|---|---|---|
| 来源采集器 | 抓取、robots、限流、快照、哈希、来源覆盖 | 判断字段值是否正确 |
| Agent | 识别事件、action type，提出字段值和证据 | 决定 `READY`、写 Trading 结果、绕过 grounding |
| 确定性校验器 | quote/span、字段类型、日期关系、冲突和状态校验 | 生成答案或选择没有证据的值 |
| 状态计算器 | 计算事件/验证/就绪/覆盖四维状态与置信度 | 改变原始证据 |
| 交付层 | 版本化、Trading 通道、幂等、确认、撤回 | 解释业务规则、修补证据 |

原则：**Agent 可以提出，系统必须验证；Agent 的输出永远不能直接等同 `READY`。**

### 3.2 任务输入：两种模式

**Phase 1 benchmark 输入：**

```json
{
  "task_id": "ca-0001",
  "ticker": "XYZ",
  "announcement_date": "2026-01-15"
}
```

- 任务 ID 必须是 opaque 的，不能包含 action type、日期等答案。
- 不在 prompt 中放 ground truth 的 action type、字段值、答案 URL 或 GT 文档 ID。
- 文档由 harness 根据公开来源抓取后提供给 Agent。

**Phase 2 每日发现输入：**

```json
{
  "sweep_id": "US-2026-12-16",
  "ticker": "XYZ",
  "window": {"start": "2026-12-16", "end": "2026-12-16"},
  "source_policy_version": "us-ca-sources-1"
}
```

发现层输出候选事件后，再调用抽取任务：

```json
{
  "task_id": "sweep-20261216-XYZ-ann-20261216",
  "ticker": "XYZ",
  "announcement_date": "2026-12-16"
}
```

候选的 action hint 只能用于路由和排序，不能作为 Agent 必须回答的 action type 标签。

### 3.3 字段输出契约

每个引擎 required term 都必须以字段对象输出：

```json
{
  "value": "0.27",
  "status": "PRESENT",
  "quote": "declared a quarterly cash dividend of $0.27 per share",
  "span": [1120, 1179],
  "source_url": "https://www.sec.gov/Archives/edgar/data/.../ex991.htm",
  "source_date": "2026-01-15",
  "source_sha256": "...",
  "source_tier": "T1",
  "method": "QUOTATION",
  "derivation_basis": null,
  "field_as_of": "2026-01-15",
  "known_at": "2026-01-15T21:30:00Z"
}
```

字段状态统一使用：

| 状态 | 含义 | 使用方 |
|---|---|---|
| `PRESENT` | 官方来源明确给出值，或官方表格中可定位到值 | Agent、GT、生产 |
| `DERIVED` | 根据官方字段、交易所规则或适用市场规则推导，并带 `derivation_basis` | Agent、GT、生产 |
| `NOT_DISCLOSED_AT_ANNOUNCEMENT` | 已读到该公告，确认公告本身没有该字段 | Agent 预测、GT、生产 |
| `NOT_APPLICABLE` | 当前 action/条件/市场不适用，例如美国派息的 franking、现金并购的 stock term | Agent、GT、生产 |
| `BLOCKED` | 来源不可用、不可解析，或存在未解决的官方证据冲突，无法断言值或缺失 | 生产；benchmark 可记录 |
| `GT_GAP` | 答案侧尚未采集或验证，不等于发行人未披露 | **仅 GT / evaluator** |

口径补充：

- 只有当官方原文已覆盖读取，且确认公告本身没有该字段时，才可标记 `NOT_DISCLOSED_AT_ANNOUNCEMENT`。
- 来源访问失败、正文解析失败、未找到公告或无法判断时，用 `BLOCKED`，不得伪装成“未披露”。
- `GT_GAP` 是答案侧状态，不要求 Agent 预测。
- 对 `PRESENT` 的字段必须绑定 Tier 1 来源的 quote/span 或明确的官方结构化字段；没有证据的值一律不进入 `PRESENT`。
- **Phase 1 评测桥接说明**：上述字段对象与 `BLOCKED` 是生产/Phase 2 目标契约；当前 `d2d/ca_engine_benchmark.py` 的 `evaluate_engine_reference()` 仍读取扁平结构 `fields[k]` + `field_status[k]` 且尚未单独计分 `BLOCKED`。在 Gate A 冻结前，需通过输出适配器对齐或在 evaluator 中同步补齐字段对象与 `BLOCKED` 评测支持。

### 3.4 事件标识与版本

生产环境使用以下层级：

| 标识 | 含义 |
|---|---|
| `security_id` | 市场、上市证券和股类的稳定标识 |
| `event_group_id` | 同一份声明/同一公告触发的一组相关事件 |
| `event_id` | 一个可独立评估和交付的经济事件或分项 |
| `event_version` | 同一 `event_id` 的不可变版本，字段补全、修订、取消产生新版本 |
| `reference_id` | **仅用于 benchmark** 的日期节点参考，不代表生产事件数量 |

规则：

- 同一 ticker/date 可以有多个 `event_id`；例如同一公告包含 regular + special 派息、两笔分期派息、两笔分拆。
- 同一事件的不同来源、后续修订、补充公告，在生产中保持同一 `event_id`，通过版本变化记录。
- 禁止只用金额构造事件身份；匹配必须使用证券、action type、官方披露日期/来源以及事件分项。
- benchmark 的 later-date node 可以对应同一生产事件的后续版本，但两者不共用 ID 空间。
- 生产事件的字段分为：

```text
same_day_fields       首次公告当时可知的字段（不可被后续公告覆盖）
cumulative_fields     截至当前版本累计已知的字段
```

评估时读取 `same_day_fields`；生产交付时读取累计字段并附带每个字段的 `field_as_of` / `source_date`。

---

## 4. Phase 1：Agent 对 ground truth 的验证

### 4.1 目标工作流

12 月 11 日文档中的 Dividend 流程迁移到其他 CA 时，不应照搬旧 prompt 和所有类型的大 JSON，而应采用 12 月 16 日定义的引擎工作流：

```text
官方文档集合
→ Stage 1：event / action_type / subtype / stage 分类
→ Stage 2：只按该 action type 的引擎 required terms 做 typed extraction
→ 规则抽取；规则不足或存在歧义时使用受限 LLM
→ 字段级 grounding：quote/span、值类型、日期顺序、适用性
→ 同事件跨文档合并；冲突不静默选择
→ 输出 events + fields + field_status + evidence
```

这条链路的输入契约与 [ca-engine-final-design-20261216.md](ca-engine-final-design-20261216.md) 保持一致。`ca_agent.py` 中的“一次覆盖全部类型”的 generic prompt 应视为实现过渡，不作为最终接口。

阶段边界：

- Phase 1 **不测试每日发现覆盖**。每日系统自己找公告日的能力必须在 Gate B 单独验证。
- Phase 1 的 Agent 不得读取答案侧 GT、答案 URL、GT 的 action type。
- 输出可以是多事件列表；同一任务允许匹配多个 reference。
- 规则和 LLM 都可以提出候选，但最终字段必须先过确定性 grounding。

### 4.2 引擎 required terms 对齐

US 范围下，primary 评分字段按引擎类型映射；完整映射以 [ca_engine_spec.py](../d2d/ca_engine_spec.py) 和 12 月 16 日设计为准。摘要如下：

| canonical CA | 引擎 action | 引擎 required terms（US） | 说明 |
|---|---|---|---|
| `REGULAR_CASH_DIVIDEND` | `REGULAR_DIVIDEND` | `amount_per_share, currency, ex_date, issuer_identity` | 美国不要求 franking |
| `SPECIAL_CASH_DIVIDEND` | `SPECIAL_CASH` | 同上 | regular/special 保持类型区分 |
| `RETURN_OF_CAPITAL` | `RETURN_OF_CAPITAL` | `amount_per_share, currency, ex_date, official_capital_return_classification, issuer_identity` | 当前 GT 中部分为 tax-character notice，价格调整适用性需单独处理 |
| `STOCK_SPLIT_REVERSE` | `STOCK_SPLIT_STOCK_BONUS` | `split_ratio, split_direction, ex_date, issuer_identity` | internal ratio direction 必须明确 |
| `STOCK_OR_BONUS_DIVIDEND` | `STOCK_SPLIT_STOCK_BONUS` | 同上 | `ratio_basis` 仍为必要内部解释字段 |
| `DEMERGER_OR_SPIN_OFF` | `SPIN_OFF` | `stock_rate, child_ticker, child_ccy, child_issuance, ex_date, parent_identity` | 公告未披露不得默填 |
| `RIGHTS_ISSUE` | `RIGHTS_ISSUE` | `subscription_price, subscription_ratio, currency, ex_date, issuer_identity` | 认购期不进入 engine primary |
| `MERGER_AND_ACQUISITION` | `MERGER` | `target_identity, acquirer_identity, option_election, cash_term, cash_ccy, stock_term, event_dates, receiving_security, receiving_currency` | 9 项均固定在美股引擎 required 清单内；cash-only 时股票项标 `NOT_APPLICABLE`，stock-only 时现金项标 `NOT_APPLICABLE` |
| `BUYBACK_OR_TENDER` | `BUY_BACK` | `buyback_price, buyback_ratio, event_date` | 仅授权阶段可能大量缺失；执行阶段才有执行数据 |
| `DELISTING` | 无引擎价格调整类型 | 无 | 保留事件检测，不进入引擎价格调整评分 |
| `TRADING_SUSPENSION` | 无引擎价格调整类型 | 无 | 保留事件检测，不进入引擎价格调整评分 |

`record_date`、`payment_date`、`status`、`share_class` 等仍可作为 verification/audit 字段保留，但它们不是当前引擎 primary。评估时不得把 verification 字段的缺失直接算作引擎失败。

### 4.3 字段正确性的判定

“正确”必须拆成四类结果，不能合成一个模糊分数：

1. **事件存在性**：是否识别到该事件；
2. **action type**：时间、证券和事件形态是否匹配；
3. **字段值**：对引擎 required term 的 `PRESENT` / `DERIVED` 值是否与参考答案一致；
4. **缺失状态**：当 GT 为 `NOT_DISCLOSED_AT_ANNOUNCEMENT` / `NOT_APPLICABLE` 时，Agent 是否标记正确而不是编造。

grounding 至少需要检查：

- quote 是否真实存在于提供的原文；
- span 是否能定位该 quote；
- 值的类型是否正确（金额、币种、日期、比例、枚举、ticker、事件日期集合）；
- 日期角色和日期先后关系是否正确；
- 比例方向和 `N additional shares for M` 等算术表达是否正确；
- 是否把面值、总额、年化金额、历史事件或另一笔交易误当成目标字段；
- 是否把 Tier 2 wire/search 线索当成最终字段证据。

### 4.4 评测设计

使用冻结的 engine GT v2.1（只读基线）以及与其严格当日对齐的衍生版 v2.2-sameday：

```text
references: 200 条（191 条根参考 + 9 条后续日期节点）
tasks:      198 个唯一 (ticker, announcement_date) 任务
```

**严格当日公告日口径（v2.2-sameday）**：
- `data/ca-engine-groundtruth-v2.1.json` 保持只读冻结不变；
- 另存衍生版 `data/ca-engine-groundtruth-v2.2-sameday.json`，将 `announcement_date` 严格定义为**公告实际可检索发布/归档日**（SEC 取实际 `filingDate`，IR 取发布日；美东 17:30 之后提交的盘后 SEC 公告自动归属次一交易日 `filingDate`），消除 v2.1 中 15 条延迟 SEC 归档（`+1d ~ +6d`）与 2 条 legacy 延后来源带来的窗口前视需求；
- Phase 1 盲测抓取默认收紧为严格当日窗口（`lookback_days=0, lookahead_days=0`），仅基于给定 `date` 当天实际发布的公告抽取字段，与 Phase 2 每日增量调度口径完全一致。

任务构造、盲测入口与 evaluator 以以下文件为准：

- [ca_benchmark.py](../d2d/ca_benchmark.py) 中的 `build_pair_tasks()`；
- [ca_blind_router.py](../d2d/ca_blind_router.py) 与 [run_ca_blind_agent.py](../tools/run_ca_blind_agent.py)（Phase 1 复刻 Dividend 爬虫 + LLM 架构的严格盲测主入口；旧版 [run_ca_engine_benchmark.py](../tools/run_ca_engine_benchmark.py) / [ca_agent.py](../d2d/ca_agent.py) 作为过渡入口，后续需统一收口）；
- [ca_engine_benchmark.py](../d2d/ca_engine_benchmark.py) 中的 `evaluate_engine_dataset()`。

评分规则：

| 指标 | 定义 |
|---|---|
| Event recall | 识别到的事件 reference 数 / 可评 reference 数 |
| Action type accuracy | 预测 action type 与 GT 一致的事件数 / 已匹配事件数 |
| Field value accuracy | 可评字段中命中值正确的数量 / 可评字段数量；可评字段为 GT 的 `PRESENT`、`DERIVED` |
| Present-only value accuracy | 仅为 GT `PRESENT` 字段的 value accuracy（诊断用） |
| Derived accuracy | GT `DERIVED` 字段的值和 derivation basis 通过的数量 / GT `DERIVED` 字段数量 |
| Field status accuracy | 状态预测正确的字段数 / 全部适用 required terms 数量 |
| Fabricated fields | GT 为缺失或不适用但 Agent 给出值的字段数，以及无 Tier 1 证据的值数量 |
| Evidence pass rate | 具有有效来源、quote/span 或 derivation basis 的字段比例 |
| Cost / latency | 模型调用数、token、耗时、成本、未完成响应 |

> **当前 evaluator 实现差距说明**：`d2d/ca_engine_benchmark.py` 目前已实现 `Event recall`、`Field value accuracy`、`Field status accuracy` 以及 `Fabricated fields` 的前半口径（GT 为缺失/不适用但 Agent 给值）；`Present-only / Derived accuracy`、`Evidence pass rate` 以及“无 Tier 1 证据的值计入编造/违规”需在 Gate A 冻结前补入 evaluator。

分组报告至少包含：

- 按 11 类 action type；
- `source-backed` 与 legacy 来源不足的参考分开；
- 根参考与 later-date node 分开；
- 缺失字段的状态通过率与 value accuracy 分开；
- 失败原因分类：未找到来源、文档漏读、分类错误、字段漏提、字段归属错误、日期角色错误、证据不足、Grounding 拒绝、模型截断。

GT 自身的缺口必须披露：

- GT v2.1 中没有 `GT_GAP` / `BLOCKED` 状态；
- 68 条事件链仍为 open，表示后续字段尚未补齐；
- 因此“GT 冻结”不等于“所有 CA 的全部条款都已采集完成”。

### 4.5 Gate A：抽取能力准入

Gate A 是“该 action type 是否有资格进入每日生产”的第一道门。建议包含以下硬条件：

1. **全量运行完成**：198 个任务全部执行，不能把未运行任务静默排除。
2. **结果可复现**：预测、评估、汇总、summary 和 sha256 冻结保存。
3. **字段契约完整**：每个引擎 required term 都有字段对象和状态；`PRESENT` 都有 Tier 1 证据。
4. **禁止无证据发布**：Agent 输出在进入生产通道前，任何无来源值或无依据推导都不得成为 `PRESENT`/`DERIVED`。
5. **按 action type 分别签署正确率门槛**：不能用总体平均值掩盖某一类型失败。
6. **错误分类闭合**：已知的字段归属、日期角色、比例方向和事件归属错误有对应修复或明确的禁用范围。

文档已有的评估指标是“测量什么”，不是数值化的“多少分算通过”。因此本设计要求：

- 每个 action type 的数值门槛由业务/数据负责人在 Gate A 评审时签署并记录；
- 不能由工程侧用一个默认阈值替代；
- 未通过的类型保持“benchmark/研究”状态，不进入每日生产或 Trading。

当前状态：旧版 `ca-engine-v2.1-20261216` 仅有中断的 partial 结果（`146/198` 任务）；新版严格盲测入口 `tools/run_ca_blind_agent.py` 已于 2026-12-17 跑完首轮 **全量 `198/198` 任务（`200/200` references）** 基线，见 [runs/ca-blind-full-v2.1/summary.md](../runs/ca-blind-full-v2.1/summary.md)：

```text
tasks:              198 / 198
references:         200 / 200
event_recall:       167 / 200 (83.5%)
value_accuracy:     375 / 633 (59.2%; 已检出事件 375 / 524 = 71.6%)
status_accuracy:    595 / 816 (72.9%)
fabricated_fields:  18（其中 15 个集中在 MERGER_AND_ACQUISITION）
llm_usage:          962 calls | 513,821 in / 84,503 out tokens（均值 534 in / 88 out）
```

该全量基线**尚未通过 Gate A**，已定位的阻断项包括：
1. `run_ca_blind_agent.py` 调用 `research_agent.investigate()` 传参错误（导致 Stage 2b 深挖循环 143 次全部静默 `TypeError` 跳过），且 Stage 1 尚未接通非 Q4 官方 `ir_home` 抓取，致使 `REGULAR_CASH_DIVIDEND` Recall 跌至 `19/41 (46%)`；
2. `MERGER_AND_ACQUISITION` 存在全股票换股估值误入 `cash_term`/`cash_ccy`（12/18 编造字段）与 `receiving_currency`/`receiving_security` 漏提；
3. `BUYBACK_OR_TENDER` 缺少 `event_date` 映射（15/27 值漏提），`TRADING_SUSPENSION` 12(k) 归档漏检 5/10，`RETURN_OF_CAPITAL` 路由漏检 4/10。

### 4.6 交付物

```text
data/ca-engine-groundtruth-v2.1.json        只读
runs/<run-id>/predictions.jsonl             每任务预测与证据
runs/<run-id>/evaluation.json               每 reference 评估结果
runs/<run-id>/summary.md                    分类型/总体指标
runs/<run-id>/run-meta.json                 版本、配置、代码、预算
runs/<run-id>/failures.md                   失败分类与证据摘录
```

---

## 5. Phase 2：每日票池覆盖、事件记录与字段补全

### 5.1 票池注册

每个受监控 ticker 在进入每日任务前必须登记：

```text
market
ticker
security_id
CIK / issuer identity
primary exchange
share class（若有多个股类）
批准的 issuer IR / Q4 来源
启用的 action types
source policy version
effective_from / effective_to
```

注册检查：

- ticker → CIK/security 能唯一解析；
- 关键官方来源可用，或有明确记录的来源缺口；
- 股类和证券类型明确，防止把优先股、ADR、认股权证混入普通股 CA；
- 该 action type 已通过 Gate A（否则只运行研究任务，不进入 Trading 数据流）。

### 5.2 每日调度

每次 sweep 的对象是：

```text
market × ticker × 已完成日期窗口 × action type 范围
```

最低要求：

- 每个已完成的 America/New_York 自然日至少执行一次；
- 任务必须幂等，可补跑，可从持久游标恢复；
- 记录计划时间、截止时间、实际开始/结束时间、来源版本、预算和结果；
- 某次 sweep 失败不能改写游标为“已完成”；
- 对即将到达 T 的事件增加高优先级检查；
- 建议初始在下一个美东早晨执行上一已完成日的 sweep，但具体时间由运维配置，不在本文硬编码。

#### 5.2.1 美股盘前/盘后防漏检索节奏（SEC 17:30 ET 截点对齐）

为确保盘后公告不遗漏、当天开盘前（09:30 ET）能完成复核与调价，同时避免“昨天盘中公告”落入空档，每日抓取遵循以下真实来源时序机制：

- **SEC EDGAR 17:30 ET 截点**：美东 17:30 之前提交的 filing 标为当日 `filingDate = T`；**17:30 之后提交的盘后 filing** 当晚即可在 EDGAR 公开检索，但 SEC 官方自动标为 **次一交易日 `filingDate = T+1`**（`acceptanceDateTime` 仍为 `T` 晚间）；次日 06:00–08:30 ET 提交的盘前 filing 同样为 `filingDate = T+1`。
- **业务时效对齐**：美股 16:00 ET 收盘后发出的公告，市场最早也要在次日 09:30 ET 开盘才生效/交易；因此盘后公告在次日盘前（08:00–08:30 ET）抓到并产出结构化结果，不损失任何交易时效。
- **防漏与幂等去重**：如果每天只在 08:30 ET 查 `filingDate == T`，会漏掉 **前一日 08:30–17:30（前日盘中及收盘后 1.5 小时内）** 发出、标为 `T-1` 的公告。因此实盘支持两种零遗漏调度模式（均可由运维配置）：

| 模式 | 触发时间（America/New_York） | 扫描窗口与去重规则 | 覆盖范围 |
|---|---|---|---|
| **单次盘前模式（最简基线）** | 每日 `08:00–08:30 ET`（开盘前） | 按持久水位线 `[上次成功时间, 本次运行时间]`（按日期覆及 `{T-1, T}`），以 SEC `accessionNumber` 与 IR `URL + content_sha256` 幂等去重 | 兜住前日盘中/收盘公告（`T-1`）+ 前晚盘后公告（`filingDate = T`）+ 当日盘前公告（`filingDate = T`）；已处理公告不重复触发 |
| **盘前 + 盘后双批次（行业推荐）** | `18:00 ET`（盘后）+ 次日 `08:30 ET`（盘前） | `18:00 ET` 刚过 EDGAR 17:30 截点，一次扫完当日全部 `filingDate == T`；次日 `08:30 ET` 扫前晚盘后 + 当日盘前并去重 | 当天盘中/收盘公告在 18:00 即出结果；前晚盘后与次日盘前在 08:30 开盘前就绪 |

- **与 Phase 1 抽取契约的一致性**：无论单次盘前还是双批次，发现层按水位线识别新公告后，向抽取 Agent 传入的都是该公告的**实际可检索发布日 `date`**，Agent 在严格当日窗口（`lookback=0, lookahead=0`）内只读该日公告并输出所需字段，不向未来日期前视。

每日处理链路：

```text
1. 读取受监控 ticker 和日期窗口
2. 抓取官方来源；固定原文、URL、发布时间、sha256
3. 检查 required source matrix，记录每个来源的结论
4. 生成候选事件：ticker + 候选公告日 + 来源文档
5. 无候选：
   - coverage 完整且无待处理候选 → 本轮配置范围内未发现新增披露（兼容旧NO_CA；不覆盖已有事件状态）
   - coverage 不完整 → UNKNOWN / BLOCKED
6. 有候选：
   - 按候选公告日构造 Agent 任务
   - 跑 Phase 1 的 classifier + typed extraction
   - 验证字段、证据、冲突
   - 去重并建立/更新 event_id
   - 写入 event_version、field_history、status_latest
7. 对缺失字段、T 未知、冲突和低置信度事件建立后续任务
8. 计算四维状态和 confidence
9. 写入每日快照、ops feed；必要时写 Trading outbox
10. 为次日/下一窗口安排重查
```

关键点：发现层与抽取层分工明确。**Phase 1 的 Agent 输入仍然是 `ticker + announcement_date`**；每日发现层的工作是找出候选公告日，再把它交给 Agent。

### 5.3 每日发现与覆盖

候选事件至少包含：

```text
candidate_id
ticker
security_id
candidate_announcement_date
source_url / source_sha256
published_at
source_type / form / items
action_hints（仅内部路由，不作为答案）
document_ids
```

候选来源只包括官方类来源；wire/搜索只作为 lead。候选事件必须可回放到固定原文和 hash。

`candidate_announcement_date` 应表示首次官方公开披露该 CA 的日期，不能无条件把 SEC filingDate 当成公告日。若 SEC 申报日与发行人官方新闻稿日期不同，取有官方来源依据的更早公开日并记录日期依据；无法判定时保留多个候选日期和相应来源，不猜一个日期进入后续字段评分。

覆盖状态以 `ticker × action type × sweep window` 为粒度，而不是只看是否有事件：

```text
COMPLETE     所有 required sources 已成功检查，可解释
PARTIAL      部分 required source 未检查或失败
UNAVAILABLE  必要来源基本不可用
NOT_RUN      尚未执行
```

`required source matrix` 必须按 action type 和 source policy version 配置并签署，完整覆盖 **SEC EDGAR、SEC Section 12(k) 停牌令、Issuer IR（含 Q4 API 与非 Q4 官方 IR 新闻页/RSS/Sitemap）及交易所官方来源**。无注册的发行人 IR/Q4 来源、未配置的交易所来源，不能自动当作“没有信息”；必须显示为来源缺口或由明确策略豁免。

只有配置的必需来源、窗口、分页、解析和候选处理全部有效完成，且未发现新相关披露时，才可输出“截至cutoff，在配置监控范围内未发现新增披露”。旧NO_CA仅作该有限结论的兼容标记，不证明全网没有事件；已有open事件保留生命周期状态。部分来源失败时报告已检查范围结果及缺口，不仅凭空结果称为发现失败。

### 5.4 确定事件身份、去重与版本

每日会从多个来源看到同一事件：

- 同一事件的 SEC filing、8-K 附件和 issuer IR 新闻稿应对齐到同一个 `event_id`；
- 同一公告的 regular/special 派息拆成不同 `event_id`；
- 同一公告的多期付款拆成不同事件节点，但在同一 `event_group_id` 下；
- 后续公告在同一 `event_id` 上形成更新，而不是新建一个经济事件。

更新事件字段前必须检查：

- 证券、action type、事件身份、日期角色是否一致；
- 新证据是否来自同事件，而不是历史/其他交易；
- 新旧值是否构成更正、补充、取消，还是无法解释的真实冲突；
- 是否只是后续文件补充了首次公告未披露的字段。

### 5.5 字段补全与 field history

“持续补字段”不是重复抽取，而是一条受控的增量更新链：

```text
初始字段状态
→ 发现缺失/可后续补齐
→ 进入 follow-up queue
→ 按 next_check_after 重查官方来源
→ 匹配同一 event_id
→ 新证据通过 grounding
→ 产生新 event_version
→ 追加 field_history；不改写旧版本
→ 重新计算 readiness
```

字段保留两个视图：

- `same_day_fields`：首次公告日已知的内容；
- `cumulative_fields`：截至当前版本的累计内容。

后续公告补上的字段必须带 `field_as_of`、`source_date`、`known_at`，不允许把后续值静默回填成“首次公告值”。事件链可以复用 [ca-event-chains-20261216.md](ca-event-chains-20261216.md) 的 open-chain 队列语义，但队列中的 reference 是评测/审计节点，不是重复的经济事件。

触发重查的情况：

- 引擎 required term 缺失或为 `BLOCKED`；
- T = `price_adjustment_date` 未知；
- 距 T-3/T-1 仍不满足 READY；
- 新 filing/公告可能与已有事件有关；
- 事件状态可能从 announced 变为 effective/completed/cancelled；
- 官方来源之间出现金额、日期、比例、对价的冲突。

### 5.6 状态模型与 READY

沿用 [ca-daily-status-architecture-20261215.md](ca-daily-status-architecture-20261215.md) 的四维状态：

| 状态 | 回答什么 |
|---|---|
| `event_state` | 事件走到了哪一步（NONE / UNKNOWN / POSSIBLE / ANNOUNCED / EFFECTIVE / COMPLETED / CANCELLED） |
| `verification_state` | 事件的存在和身份是否由 Tier 1 官方来源确认（VERIFIED / INDICATIVE / BLOCKED） |
| `readiness_state` | 是否具备进入自动处理/调价的条件（READY / PARTIAL / NOT_READY） |
| `coverage_state` | 这次每日搜索的来源覆盖是否完整（COMPLETE / PARTIAL / UNAVAILABLE / NOT_RUN） |

本文补充统一口径：

- `verification_state` 只判断**事件是否存在、action type 和证券身份是否可靠**；字段值冲突不会单独改变事件存在性判断，但会使 `readiness_state` 为 `NOT_READY`。
- `readiness_state` 的直接依据应是**该 action 的引擎 required terms 已满足**，外加 T 已知、无 blocker、无未解决修订/取消。12 月 15 日文档中的示意性关键字段表应改由此处统一后的引擎字段表生成，不能长期并行维护两套。
- `NOT_DISCLOSED_AT_ANNOUNCEMENT` 是正常业务状态，不是事件不存在；应体现在 `readiness = PARTIAL` 和 follow-up queue，而不是把 `verification` 改成 `BLOCKED`。
- 对 `DELISTING`、`TRADING_SUSPENSION`，即使事件被识别，也不进入价格调整引擎；其 Trading 交付策略另行定义。

`READY` 的最低条件：

```text
verification_state = VERIFIED
+ 当前 action type 的引擎 required terms 全部
  为 PRESENT / DERIVED(with basis) / NOT_APPLICABLE
+ price_adjustment_date 已确定（不进入价格调整引擎的类型按单独策略处理）
+ 没有未解决 blocker / pending amendment / cancellation
+ 没有被标记为需要人工复核的阻断
```

`T`（价格调整日）按 action type 计算，例如：

```text
现金派息        ex_date
拆股/合股      market_effective_date
股票股息        ex_date 或适用的 distribution_date
分拆            ex_distribution_date 或 distribution_date
配股            ex_rights_date
并购            completion_date 或适用 effective_date
```

`BUYBACK_OR_TENDER` 没有统一的每股调价 T，第一版只进入事件与 ops 通道；在 Trading 公式单独定义前不进入自动调价。对 `DELISTING`、`TRADING_SUSPENSION` 同样不进入价格调整引擎，按各自的事件生命周期处理。

`T` 未知的事件进入 `DATE_MISSING` 队列；在 T-3、T-1、T 日按 1215 文档的规则进入预警、人工复核或 incident 流程。

### 5.7 人工复核

以下情况必须产生可认领的 review queue 任务：

- 官方来源存在无法解释的条款冲突；
- 来源无法访问、无法解析或必需来源缺失；
- T 未知且接近 T-1；
- 事件身份、证券类别、action type 或分期拆分无法确定；
- Agent 与规则结果冲突且有证据支撑；
- 一个已经交付 Trading 的事件收到可能导致价值/日期变化的修订；
- 需要人工确认取消、撤回、完成或 correction 的影响范围。

人工处理必须记录 reviewer、决定、理由、影响版本；不能只改 latest 不写历史。

---

## 6. 置信度与 Trading 交付

### 6.1 confidence 的口径

本设计不使用未经校准的百分比概率作为生产字段。事件级使用确定性的 `confidence.level`，与四维状态并存但不替代它们：

| level | 条件 | 典型含义 |
|---|---|---|
| `HIGH` | `verification = VERIFIED`，所有适用的引擎 required terms 均为 `PRESENT` / `DERIVED`（带 basis）/ `NOT_APPLICABLE`，没有未解决的官方冲突 | 事件和当前阶段的引擎条款均可确认 |
| `MEDIUM` | `verification = VERIFIED`，但至少一个适用 required term 为 `NOT_DISCLOSED_AT_ANNOUNCEMENT`，没有未解决冲突 | 事件已确认，条款仍需后续文件 |
| `LOW` | `verification = INDICATIVE`，或存在影响关键条款的来源缺口/无法确认 | 只能作为观察/研究线索 |
| `UNKNOWN` | `verification = BLOCKED`，或事件存在性无法判断 | 不可用于交易 |

输出对象包含：

```json
{
  "level": "HIGH",
  "basis": ["VERIFICATION_VERIFIED", "REQUIRED_TERMS_COMPLETE", "NO_OPEN_CONFLICT"],
  "policy_version": "ca-confidence-1",
  "field_summary": {
    "applicable": 4,
    "present": 4,
    "derived": 0,
    "not_disclosed": 0,
    "not_applicable": 0,
    "blocked": 0
  }
}
```

补充规则：

- `confidence.level` 是**事件与条款可靠性的业务枚举**，不是统计概率，也不是 `READY` 的替代品。
- `verification = VERIFIED` 可以同时只有 `MEDIUM`（事件已确认但后续条款未披露）。
- `HIGH` 不自动等于 `READY`（还可能需要 T、人工复核或满足其他交付条件）；`READY` 必须按 5.6 的 gate 单独计算。
- 1211 文档中的 V2/V1/I/R 只作为早期证据强度思路参考，不与本表直接混用。若业务需要“双源/独立来源”要求，作为字段级 `evidence.independence` / source policy 的附加条件，不改变四维状态和本枚举的含义。
- 在拥有足够的已标注生产样本前，不把置信度转成小数概率；未来如需数值化，只能作为额外字段，不能覆盖这里的语义。

### 6.2 两个输出通道

| 通道 | 内容 | 消费者 |
|---|---|---|
| `ops` | 所有状态变化、全部候选、PARTIAL/BLOCKED/NO_CA、复核队列、字段补全 | 运营、研究、审批人员 |
| `trading` | 仅 `VERIFIED + READY` 的事件；以及已交付事件的 CORRECTION / WITHDRAWAL | Trading / 下游引擎 |

Trading 通道**不接收**：

- 只有 INDICATIVE / POSSIBLE 的事件；
- BLOCKED/UNKNOWN；
- NO_CA 的“本轮配置范围内未发现新增披露”；
- 来源覆盖不完整但还没有形成 READY 事件的候选。

`NO_CA`、coverage 和监控完整性只进入 `ops`，不能作为交易事件推送。

对已经发现的单个事件，Trading 准入只由 `VERIFIED + READY` 决定；`coverage_state` 主要限制能否对配置范围输出“未发现新增披露”结论，以及监控是否完整。`coverage_state` 仍需随 Trading 结果包披露，以便下游了解该事件周围监控的完整程度；它不单独否决一个已有充分官方证据的 READY 事件。

### 6.3 Trading 结果包

建议使用完整快照型事件包，并保留版本和幂等语义：

```json
{
  "schema_version": "ca-trading-event-1",
  "delivery_id": "dlv-...",
  "event_id": "ca-...",
  "event_group_id": "cag-...",
  "event_version": 3,
  "delivery_type": "READY",
  "idempotency_key": "sha256(event_id|event_version|delivery_type)",
  "generated_at": "2026-12-17T11:00:00Z",
  "known_at": "2026-12-17T10:55:00Z",
  "market": "US",
  "security": {
    "ticker": "XYZ",
    "security_id": "US:XYZ:COMMON",
    "cik": "0000000000",
    "exchange": "NYSE",
    "share_class": "COMMON"
  },
  "event": {
    "action_type": "REGULAR_CASH_DIVIDEND",
    "engine_action_type": "REGULAR_DIVIDEND",
    "event_stage": "announced",
    "announcement_date": "2026-01-15",
    "event_state": "ANNOUNCED",
    "verification_state": "VERIFIED",
    "readiness_state": "READY",
    "coverage_state": "COMPLETE"
  },
  "price_adjustment": {
    "date": "2026-01-29",
    "date_basis": "ex_date_explicit",
    "required_market_inputs": ["P_cum", "FX(if non-USD)"]
  },
  "fields": {
    "amount_per_share": {
      "value": "0.27",
      "status": "PRESENT",
      "method": "QUOTATION",
      "quote": "declared a quarterly cash dividend of $0.27 per share",
      "source_url": "https://www.sec.gov/...",
      "source_date": "2026-01-15",
      "source_sha256": "...",
      "source_tier": "T1"
    },
    "currency": {"value": "USD", "status": "PRESENT"},
    "ex_date": {"value": "2026-01-29", "status": "PRESENT"},
    "issuer_identity": {
      "value": {"ticker": "XYZ", "cik": "0000000000", "name": "XYZ Corp."},
      "status": "PRESENT"
    }
  },
  "confidence": {
    "level": "HIGH",
    "basis": ["VERIFICATION_VERIFIED", "REQUIRED_TERMS_COMPLETE", "NO_OPEN_CONFLICT"],
    "policy_version": "ca-confidence-1"
  },
  "supersedes_version": 2,
  "review_required": false
}
```

说明：

- `fields` 至少包含该 action type 的引擎 primary 字段；`record_date`、`payment_date`、`status`、`share_class` 等审计字段可以作为 `verification_fields` 附带，但不能被 Trading 误当作引擎 primary。
- `required_market_inputs` 只列出下游计算需要的价格/汇率/日历输入；本系统不把价格等外部数据伪装成公告字段。
- `same_day_fields` 与 `cumulative_fields` 的差异通过版本和字段级 `field_as_of` 表达。
- `event_stage` 是来源披露的阶段，`event_state` 是系统运营状态；两者不能混用。

### 6.4 交付时序与修订语义

Trading 交付必须遵循：

```text
state 更新与 outbox 写入同一事务
→ 持久化 outbox
→ 至少一次投递
→ 消费方按 event_id + event_version 幂等
→ 消费确认 ack
→ 记录失败重试和最终结果
```

`delivery_type`：

| 类型 | 何时发送 | 消费者动作 |
|---|---|---|
| `READY` | 事件首次达到 VERIFIED+READY，或重新达到 | 按 event_id 建立/更新当前有效事件 |
| `CORRECTION` | 已交付事件收到官方更正，仍是 READY | 用新版本替换旧字段；按 supersedes 版本关联 |
| `WITHDRAWAL` | 已交付事件不再满足 READY、被取消、被撤回或出现无法解决的官方冲突 | 撤销/停止依据旧版本的下游处理 |

补充规则：

- **已经进入 Trading 的事件受修订影响时，必须发送 CORRECTION 或 WITHDRAWAL，不能只改内部 latest。**
- 只有 material change 触发 Trading 消息，例如关键字段值/状态变化、T 变化、事件阶段变化、READY/非 READY 变化、取消/撤回、影响 T 的修订。
- 纯日志、来源补充、非关键 verification 字段变化只进入 ops。
- 下游必须支持重放：`event_id + event_version` 和 delivery log 可用于恢复。
- T 日前后需要明确冻结/生效策略；`READY` 未达到或 T-1 仍未闭合的事件进入人工队列并停止自动交易交付。

### 6.5 与市场数据的分工

公告侧负责：

```text
事件身份、action type、公告条款、价格调整日、证据与字段状态
```

市场数据侧负责：

```text
P_cum、P_acquirer、P_child、P_cum_rights、FX、交易所日历等
```

见 [ca-price-adjustment-fields-20261216.md](ca-price-adjustment-fields-20261216.md)。Trading 结果包可以声明 `required_market_inputs`，但本系统不得用 LLM 或文本推断生成这些价格/汇率。外部输入缺失时，由 Trading 侧决定是否暂缓；这不应被伪装成公告字段缺失。

### 6.6 现有可复用的工程基础

- 抓取/快照：`d2d/net.py`、`robots.py`、`snapshots.py`、`d2d/us_discovery.py`（含非 Q4 官方 IR 链接抓取）、`d2d/sources/sec_trading_suspensions.py`（SEC 12(k)）。
- Agent 与决议：`d2d/ca_blind_router.py`、`d2d/ca_profiles.py`、`d2d/research_agent.py`、`d2d/ca_resolution.py`、`tools/run_ca_blind_agent.py`（`d2d/ca_agent.py` 仅作过渡参考）。
- Agent 评测：`d2d/ca_engine_benchmark.py`（需补齐 `evidence_pass_rate` 与 `BLOCKED` 支持）、`tools/run_ca_blind_agent.py` / `tools/run_ca_engine_benchmark.py`。
- 每日持久队列、游标、重试：可参考 `d2d/us_monitor.py`，但必须按 CA/事件模型重新设计，不能直接沿用派息 claim 的状态语义。
- 版本化、消费确认、修订：可参考 `d2d/publication.py`、`decision_ops.py`、`delivery.py`；本设计需要把它们推广到 CA 事件和 Trading feed。

---

## 7. 持久化模型

建议的生产存储（可复用现有命名习惯）至少包含：

| 表 | 内容 |
|---|---|
| `ca_universe` | ticker/security/CIK/IR 来源/启用 action types/生效区间 |
| `ca_source_policy` | source matrix 版本、每类 required sources 和豁免规则 |
| `ca_sweep` | sweep_id、窗口、状态、计划/开始/结束时间、预算 |
| `ca_source_check` | 每次 sweep 对每个来源的检查结果、错误、快照 hash |
| `ca_candidate` | 候选公告、来源文档、候选日期、内部 action hints |
| `ca_event_group` | 事件组 |
| `ca_event` | 稳定 `event_id`、证券、action type、root source |
| `ca_event_version` | 不可变版本，保存 `same_day_fields`、`cumulative_fields`、阶段、状态 |
| `ca_field_history` | `(event_id, field, version)`、值、status、quote、source、`field_as_of`、`known_at` |
| `ca_status_latest` | 当前事件状态、四维状态、T、confidence 的物化视图 |
| `ca_daily_snapshot` | 每个 sweep 的不可变快照 |
| `ca_followup_queue` | 待补字段、待重查、next_check_after、T 相关任务 |
| `ca_review_queue` | 人工复核任务、原因、认领、决定 |
| `ca_agent_run` | Agent 版本、输入、调用、预算、字段拒绝、证据 hash |
| `ca_delivery` | Trading/ops outbox、delivery_id、幂等键、状态、重试 |
| `ca_delivery_ack` | 消费确认、时间、消费方版本 |

最小约束：

- `event_version`、`field_history`、`ca_daily_snapshot` 追加写入；
- `status_latest` 是派生结果，不允许成为唯一事实来源；
- 所有字段历史必须能追溯到原文快照的 URL 和 SHA-256；
- GT 表和生产表分开，生产任务不得读取 GT 表。

---

## 8. 验收 Gate 与推进顺序

### Gate A：Phase 1 抽取能力

进入条件：v2.1 GT 冻结、任务构造与 evaluator 固定。  
通过条件：

- 198 个任务全量完成并冻结；
- 结果按 action type/cohort 给出；
- 每个可评字段有状态、有证据或明确阻断；
- 各类型达到业务签署的数值门槛；
- 已知错误已修复或被明确禁止进入生产。

### Gate B：每日发现与覆盖 shadow

Gate A 只验证“公告日已知时的抽取”。进入 Gate B 的内容：

- 固定 ticker 名单和日期窗口；
- 使用独立签核的参考事件及 `checked_no_event` 窗口；
- 每日跑 Phase 2，但**不向 Trading 发送**；
- 评估公告定位率、原文实读率、事件召回/精确率、来源覆盖完整率、字段状态正确率、T 日 readiness、人工介入率、成本与延迟；
- 对每个 ticker × action type 保留覆盖说明。

Gate B 通过条件应以“目标窗口全部可解释”为核心，而不是只看找到的事件数。

### Gate C：Trading 受控启用

- 先接入 shadow/paper 消费端；
- 验证 `READY` 交付、确认、重推、CORRECTION、WITHDRAWAL；
- 验证消费方幂等和回放；
- 由业务、Trading、CA 数据 owner 共同签署；
- 按 action type、ticker 小范围启用，再扩大。

任何阶段都不允许通过降低证据门槛来提升投递率。

---

## 9. 实施清单

| 优先级 | 工作 | 交付 |
|---|---|---|
| P0 | 修复 Phase 1 已知缺陷并完成 GT v2.1 全量达标冻结 | 修复 `investigate` 传参与非 Q4 IR / 并购 / 回购缺陷；补齐 `evidence_pass_rate`、`run-meta.json`、`failures.md` 与冻结 hash |
| P0 | 冻结生产字段/状态/置信度契约 | 本文第 3、6 节的实现版本 |
| P0 | 确认每个 action type 的 Gate A 数值门槛 | 经签署的准入配置 |
| P1 | 建立每日 ticker 注册与 source matrix | 可解释的 coverage 判定 |
| P1 | 实现每日 capture/discovery 队列 | 持久 sweep、候选、快照、coverage |
| P1 | 将已发现候选接入 Phase 1 Agent | ticker + candidate announcement date |
| P1 | 实现事件身份、版本和 field_history | 事件库、后续日期节点、审计回放 |
| P1 | 实现四维状态、READY 与 confidence | 每日 latest 与状态变更 |
| P1 | 实现后续官方文件补字段队列 | follow-up、T 未知队列、重查 |
| P2 | 实现 ops 视图与人工复核 | 可认领、可签核、可回放 |
| P2 | 实现 Trading outbox、ack、修订/撤回 | Gate C 自动交付 |
| P2 | 接入市场数据接口 | 价格/汇率/日历输入清单和契约 |

测试重点：

- 类别正确但字段角色错误；
- 同 ticker/date 多事件；
- 后续公告补字段不改变 `same_day_fields`；
- 来源缺口不能被判定为 `NO_CA`；
- 非 READY 事件永不进入 Trading；
- CORRECTION/WITHDRAWAL 被消费方正确处理；
- 重放产生相同状态，不重复投递；
- 预算耗尽、模型超时、来源拒绝、解析失败都能产生可解释状态；
- 任何 `PRESENT` 都没有无证据值。

---

## 10. 待确认事项

| 事项 | 当前设计默认 | 需要谁确认 |
|---|---|---|
| Gate A 各类型数值门槛 | 由业务在冻结 benchmark 后签署，不预设固定值 | 业务/数据 owner |
| 首批每日票池和 action types | 逐类型灰度，不一次开放全部 | 业务 + 工程 |
| 各 CA 的 required source matrix | 版本化配置，不以未配置来源当无事件 | 数据/合规 |
| confidence 是否保持枚举 | 初始仅使用 `HIGH/MEDIUM/LOW/UNKNOWN`，不发布概率 | 业务 + Trading |
| 事件身份和同日多事件规则 | 稳定 event_id；分期/分项单独事件节点 | 数据 + 工程 |
| Trading 推送协议 | 至少一次 + 幂等 + ack；READY/CORRECTION/WITHDRAWAL | Trading + 工程 |
| 价格、汇率、日历的来源 | 由市场数据服务提供，系统只列所需输入 | Trading + 数据 |
| 复核人与授权 | 人工复核队列由指定角色处理，决定不可改写历史 | 运营/合规 |
| 日频与盘中 SLA | 每日 sweep 是基线；T 日前可追加检查 | 业务 + 运维 |

其中前两项和 v2.1 全量 benchmark 是当前最直接的阻塞项。

---

## 11. 参考材料

2026-12-18 新流程实现、执行命令、验收证据和未完成边界见 [单日检索与持续追踪实施](ca-workflow-v3-implementation.md)。新入口与旧历史补证成绩分开；`temporal-followup-01` 修订后有 203 个公告节点，8 条完成来源审核、175 条待审、20 条排除，详情见 [GT 修订报告](ca-gt-temporal-followup-revision-01.md)。

- [agent-workflow-20261211.md](agent-workflow-20261211.md)
- [ca-all-agent-design-20261215.md](ca-all-agent-design-20261215.md)
- [ca-engine-required-fields-workflow-design-20261216.md](ca-engine-required-fields-workflow-design-20261216.md)
- [ca-engine-final-design-20261216.md](ca-engine-final-design-20261216.md)
- [ca-engine-gt-v2-design-20261216.md](ca-engine-gt-v2-design-20261216.md)
- [ca-engine-groundtruth-v2.1-freeze-20261216.md](ca-engine-groundtruth-v2.1-freeze-20261216.md)
- [ca-event-chains-20261216.md](ca-event-chains-20261216.md)
- [ca-daily-status-architecture-20261215.md](ca-daily-status-architecture-20261215.md)
- [ca-price-adjustment-fields-20261216.md](ca-price-adjustment-fields-20261216.md)
- [ca-us-engine-change-plan-20261216.md](ca-us-engine-change-plan-20261216.md)
- [ca-engine-runner-grouping-ir-20261216.md](ca-engine-runner-grouping-ir-20261216.md)
- [ca-replication-progress.md](ca-replication-progress.md)
