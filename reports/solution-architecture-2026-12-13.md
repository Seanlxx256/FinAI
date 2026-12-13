# 公司行动数据系统：架构与策略方案（US → Canada）

## 一、项目初衷 vs 现状
**初衷**：对美股（后续加拿大）公司行动做**点对点、可泛化、一手来源**的自动化抽取——
给定 (ticker, 事件)，输出完整字段（股息 5 字段、拆股比率/日期、并购对价/完成日、分拆 ticker/日期等），
过程可审计、可解释、可复用到所有 CA 类型与市场。

**现状（实测）**
- 股息：26/40 = 65%（权威全跑）。失败 14 笔中：11 笔日期不在 SEC（数据层）、3 笔金额选错季度行（工程层，可修→29/40）。
- 非股息：拆股/并购/分拆/回购共 20 笔仅 TSLA 拆股 1 笔 4/4 PASS；其余失败主因是"事件句/角色抽取"，不是数据缺失。
- 已证明：换更强推理模型无收益（CoT 对比：同 prompt 同证据，sol 输出更长但无新字段）。
- 已证明：IR 被 WAF/JS 拦、Wayback 只有挑战页、YUM 类 PIT 时点不存在 → **单靠 SEC 无法 100%**。

**根因判断**：当前架构把问题当成"从 SEC 文档抽字段"，
而真实问题是**跨来源的公司行动事件装配（event assembly）+ 点对点证据链**。
SEC 只是其中一个来源；新闻稿/交易所通知/发行人 IR/新swire 才是日期类字段的主要载体。

---

## 二、跳出框架：三条重构主线
### 1) 从"文档抽取器"→"事件装配与证据图谱"
```
Sources (adapters) → Documents (immutable, hashed, PIT-stamped)
      → EventProposals (typed slots + evidence spans + confidence)
      → Resolution Engine (cross-source consensus, arithmetic/temporal validators)
      → Event Ledger (bitemporal: announced_at / observed_at / version)
      → Product API / Dataset
```
- 每个字段都带 **证据片段（doc_id, span, quote）** 与来源层级（tier）。
- 冲突不丢弃，进入 **conflict set** 由规则+LLM+人工复核解决。

### 2) 来源策略：分层 + 回退链（first-party 优先，但不再单源依赖）
| 层级 | US | 加拿大 |
|---|---|---|
| T1 监管申报 | SEC EDGAR：8-K(2.01/2.02/8.01/9.01 ex99)、10-Q/10-K 附注、DEF 14A、XBRL facts | SEDAR+：年度/中期报告、Material Change Report、Press Release 附件、XBRL |
| T2 交易所通知 | NYSE/Nasdaq 股息公告、FINRA 公司行动 | TSX/TSXV 公告（Dividend/Distribution notices） |
| T3 发行人 IR | Q4 Inc./InvestorKit/WordPress API、RSS/JSON、新闻室（需 JS 渲染） | 同（加拿大大量发行人用 Q4/InvestorKit） |
| T4 新swire 副本 | Business Wire / PR Newswire / GlobeNewswire（发行人原文的托管副本） | GlobeNewswire / Marketwired |
| T5 存档 | Wayback、archive.today（仅作补充，WAF 站多为挑战页） |
| T0 商业数据 | Polygon/FMP/IEX/Refinitiv（**仅作冷启动与交叉校验**，不作为证据来源） |

**关键变化**：把 T3/T4 接入一等公民；不再假设 IR 不可达（WFC 已实测 200，只是 JS/API）。
接入方式：CMS 数据端点（Q4 `GetPressReleaseList`、InvestorKit JSON）、RSS、结构化 feed、浏览器渲染池（Playwright + stealth 针对 WAF/JS）。

### 3) 抽取：事件句 + 角色槽位（代替全文窗口/正则）
```
EventSentenceDetector → role classifier →
  slots: {announcement, record, pay, effective, completion, ratio, consideration, target, tickers}
validators: 时序（announce≤record≤pay/effective）、勾稽（ratio×股本、对价≈每股×股本、金额与 XBRL 一致）
```
- LLM 只做"句内角色标注 + 冲突仲裁"，不做自由抽取；输出必须带 quote/span 才能采纳（grounding veto）。
- 每族一个 schema（P0/P1/P2，见 ca-field-design.md）。

---

## 三、Agent 架构（可执行版）
| 角色 | 职责 | 工具 |
|---|---|---|
| Orchestrator | 事件装配状态机、预算、终止条件 | 事件台账、validator |
| SEC Analyst | 枚举 filing、展品排序、句内抽取 | EDGAR API、全文/索引、XBRL |
| IR Analyst | 识别 CMS/feed、JS 渲染、文章抓取 | Playwright 池、Q4/InvestorKit 端点 |
| News Analyst | 新swire 检索与首发识别 | wire 站内搜索/API |
| Archive Analyst | 缺失文档的存档补取 | Wayback/CDX/archive.today |
| Critic/Verifier | 交叉验证、反例搜索、置信度 | 证据图谱查询 |
| Playbook Learner | 沉淀每家发行人的可用路径（CMS 类型、URL 模式） | 运行日志→playbook 库 |

**记忆**：per-issuer playbook + per-CMS 适配器库，下一票直接命中正确路径（成本/时间指数下降）。
**终止**：5 字段齐 + 交叉验证通过即停；否则进入人工复核队列（带全部证据）。

---

## 四、点对点（PIT）与可审计
- 每次抓取写 `(url, fetched_at, sha256, http_status, render_hash)`；事件版本 bitemporal（announced_at vs observed_at）。
- 所有下游查询支持 `as_of`；禁止使用晚于 PIT 的文档（除非显式回填模式）。
- 回填：历史 GT 重建时，按 `observed_at` 截断来源。

---

## 五、US→Canada 扩展要点
| 维度 | 差异与动作 |
|---|---|
| 监管 | SEDAR+ 取代 SEDAR；抓取 API/每日文件（company filings, press releases）；无 10-Q，用 interim reports |
| 交易所 | TSX/TSXV 股息公告 + 公司行动通知；ticker 带 .TO/.V |
| 新swire | GlobeNewswire/Marketwired 覆盖率高于美国，日期字段多在此 |
| 语言 | 英/法双语 filing 与新闻稿 |
| 币种/税 | CAD；合格股息税务信息（T5/税务附注） |
| 数据模型 | 增加 market 维度（US/CA）、entity_id 映射（CIK ↔ SEDAR+ profile ↔ ticker） |
| 覆盖基线 | 先 20 家加拿大大型发行人（RY/TD/ENB/CNR/CP/BCE/T/SU/CNQ/BMO…）验证管线 |

---

## 六、90 天实施路线（4 个 workstream）
| 阶段 | 内容 | 交付/KPI |
|---|---|---|
| W1（0-2 周） | 修股息 3 笔金额选行（DOV/MAR/LOW-08） | 29/40=72.5% |
| W2（2-6 周） | 事件句+角色抽取层；拆股族先做到 4/8 PASS | 非股息首批 ≥5 PASS |
| W3（4-8 周） | 来源适配器：wire 副本 + Q4/InvestorKit + 渲染池；股息补齐 | 股息 ≥36/40 |
| W4（6-12 周） | SEDAR+ 适配器 + 加拿大 20 家试点 | CA 试点字段准确率 ≥70% |
| 持续 | playbook 学习、证据图谱、评测看板 | 成本/票下降 50%，复现率 100% |

**人力**：2 后端（采集/解析）+1 数据工程（图谱/PIT）+1 ML（角色抽取/校验）+1 领域专家（CA 规则）。
**风险**：wire/IR 的 ToS 与反爬（需法务评估、优先官方 API/合作）；WAF 出口（代理/渲染农场成本）；加拿大数据授权。

## 七、北极星指标
1. 字段级准确率（按 family/market/PIT）2. 覆盖率（可获取事件比例）3. 点对点可复现率
4. 单事件成本与延迟 5. 人工复核率
目标：US 股息≥90%、拆股/并购/分拆≥75%、加拿大首批≥70%，人工复核<5%。
