# Document-to-Data — US-DIST 证据验证系统（从零复现）

一个**零第三方依赖**的 Python 实现，复现 Document-to-Data 的研究与验证框架，
聚焦 US-DIST（美国上市证券现金分红）一条 Route，并附带可重复的配对评测 harness。

- 执行内核：**纯规则 Python**，检索、抽取、校验全部确定性，无 LLM。
- 数据：**真实公开数据**。公开股票网站的分红表作为「待验证声明」，
  SEC EDGAR / 公司 IR 作为「权威证据」。
- 字段契约：**从 Ulysses 计算说明书 §5.a 反推**，不是拍脑袋列的。

## 0. Current State（唯一权威口径）

**版本 v3.2 · 2026-11-30 · 91 案 / 841 份快照 / 180 项单元测试 / 哨兵 PASS**

本节是全项目**唯一**的当前水位。下文 §10 起的设计笔记写于各自轮次，
其中的数字是**当轮口径**，不代表现在；逐轮过程见 `docs/experiments.md`，
变更摘要见 `CHANGELOG.md`。运行 `python3 cli.py consistency` 可自动校验
本节数字与 `runs/comparison.json` 是否一致。

> **v3.2 只修访问控制，指标一律不变。** robots.txt 返回 HTTP 200 但正文是 HTML
> 错误页（软 404）时，旧实现把它当成「无指令 = 全部放行」，方向是**放行**而非保守。
> 现在按正文与 content-type 判定，新增 `not_a_policy` 状态并拒绝；缓存加载时同样重判，
> 旧缓存无需重抓即被纠正。91 案裁决 **0 变化**、全部指标 **0 漂移**——因为评测跑 replay，
> 读本地快照不过闸。变的只是**今后允许抓什么**。
>
> **随之暴露的取证瑕疵：** `investors.pepsico.com` 正是命中此 bug 的主机，
> 我们持有的那 1 份 114 KB 快照是在策略被误读为放行时抓取的。
> 该快照仍可用于 replay，但**它的取得是否合规未经确认**，已记入 `docs/data-compliance.md`。
>
> replay CPU 中位是墙钟测量，逐次运行会漂移（本轮 127.5→128.0、180.5→186.5），
> 不是行为变化；`consistency` 对该行做严格比对，重跑后需同步本节数字。

### headline（真实事件口径，分母 23）

| 指标 | baseline | candidate | 分母 |
|---|---|---|---|
| 真实派息案 VERIFIED | 21.74% (5) | **52.17% (12)** | 23 真实派息案 |
| 真实完整字段覆盖 | 30.43% | **60.87%** | 23 真实派息案 |
| 检索步数均值 | 15.09 | **12.68** | 68 计分案 |
| 检索步数总数 | 1026 | **862** | 68 计分案 |
| 建模 live 延迟中位 | 12600 ms | **9000 ms** | 68 计分案 |
| replay CPU 中位 | 128.0 ms | 186.5 ms | 68 计分案（**候选更慢，是代价不是延迟**） |
| 恰当弃答 | 100% | **100%** | 43 应弃答案 |
| 构造冲突判定正确率 | 90% | **100%** | 20 构造冲突案 |
| 误放行率 | 0% | **0%** | 14 个 VERIFIED 输出 |
| 误放行单侧 95% 上界（混合口径） | 45.07% | 19.26% | 14 个 VERIFIED 输出 |
| **误放行单侧 95% 上界（仅真实事件）** | 45.07% | **22.09%** | **12 个真实 VERIFIED 输出** |
| 过度弃答上界（真实口径） | 78.26% | **47.83%** | 23 真实派息案 |

**引用误放行上界时请用 22.09%（真实口径），不是 19.26%。** 后者把 2 个构造放行
算进了分母，构造案不会以我们没设计过的方式失败，计入只会让区间虚假变紧。

### 归因：本轮增益有多少不属于路由改进

v3.1 修的是**两条 route 共用的抽取内核**，所以 baseline 也一起涨了：

| 口径 | v3 | v3.1 |
|---|---|---|
| baseline 真实 VERIFIED | 4.35% | 21.74% |
| candidate 真实 VERIFIED | 43.48% | 52.17% |
| **可归因于路由的差值** | **39.13 pp** | **30.43 pp** |

**候选的绝对水平提高了，但路由本身的贡献变小了。** 作业考核的是路由改进，
汇报时必须用差值 30.43 pp，不能拿 52.17% 当作路由的功劳。

### 分组

| 组 | 真实案 | baseline VERIFIED | candidate VERIFIED | 路由差值 | 说明 |
|---|---|---|---|---|---|
| dev | 8 | 0% | 37.5% | 37.5 pp | 规则调优所用，**已污染** |
| holdout | 6 | 33.33% | 83.33% | 50.0 pp | 5 家参与过调参，**已污染** |
| fresh | 9 | 33.33% | 44.44% | 11.11 pp | 抓取后改过规则，**已不再是一次性纯净样本** |

operational 时点场景另有 23 案，VERIFIED 4.35% → 39.13%，**不计入**上面的正确率分母。

### 候选变差的地方（自动生成，见 report.md「Where the candidate is WORSE」）

| 分组 | 指标 | baseline | candidate |
|---|---|---|---|
| 全样本 | 建模 live 延迟 P95 | 13500 ms | 15677 ms |
| fresh | 检索步数均值 | 14.56 | 15.89 |
| fresh | 建模 live 延迟 P95 | 12600 ms | 16200 ms |

**总体均值下降掩盖了陌生发行人上的退化。** 这些是建模耗时不是真实网络 SLA，
但足以指向一个工程方向：对无 playbook 的发行人设硬性 fallback 预算。

### 必须同时说出口的五件事

1. **人工复核仍然是 0 案。** 所有「正确率」要么来自构造，要么来自机器举证。
   `cli.py review --export` 已导出待签队列（P1 真实放行 12 / P2 真实未放行 11），
   闭环缺的是人，不是代码。
2. **24 个不同基础事件，构造占 66.18%。** 91 这个数字不代表 91 个独立观测。
3. **dev / holdout / fresh 三组都已被规则改动碰过。** 想要干净的泛化数字，
   需要再备一批从未接触过的发行人。
4. **案件级强印证仍是 0%。** 金额层面有第二来源，整案五字段没有。
5. **数据合规未完成。** 已实现 robots.txt 访问控制，但爬虫例外适用性、
   全文留存与再发布、竞争性数据库与模型训练、机构内部使用四项均未确认，
   见 `docs/data-compliance.md`。

---

## 1. 系统边界

```
公开股票网站  ──►  Claim（待验证声明，等同于真实系统里的 AMC / Aspire vendor feed）
                        │
                   Router（选择研究路径）
                        │
        ┌───────────────┴───────────────┐
   SEC EDGAR                      Issuer IR
   （监管证据）                    （发行方证据）
        └───────────────┬───────────────┘
                   Extraction（确定性抽取 + 原文定位）
                        │
                   Verification（四层校验）
                        │
        VERIFIED / INDICATIVE / BLOCKED + 证据链 + 差异报告
```

**声明来源永远不是证据。** 这是整个系统的第一条硬规则。

没有使用 Bloomberg / Reuters：其数据受许可与付费墙限制，项目文档自身的
data-governance 章节也标注了 redistribution / caching 约束。公开分红表在实验里
提供同样的结构信号，且不涉及这些问题。

---

## 2. 字段契约怎么来的

Ulysses §5.a：

    AF_{t-1}^i = Price_{t-1}^i / (Price_{t-1}^i − Dist_t^i × (1 − Tax_t^i))

进入这个公式的 CA 字段只有金额、币种、生效日；其余变量（Price、PriceFX、
ActNOSH、Fee、Rate、Spread、DCF）来自行情与参考数据，**不属于文档验证范围**。

据此把 US-DIST 必需字段分成两档（`d2d/contract.py`）：

| 字段 | 档位 | 缺失后果 |
|---|---|---|
| `distribution_amount` | AF-critical | BLOCKED |
| `currency` | AF-critical | BLOCKED |
| `ex_date` | AF-critical | BLOCKED |
| `record_date` | cash-timing | INDICATIVE |
| `pay_date` | cash-timing | INDICATIVE |

### 两个从真实数据里发现的设计约束

**(1) ex-date 不在公告里。** Apple 2026-11-02 的 EX-99.1 原文只写：

> The dividend is payable on November 16, 2026, to shareholders of record as of
> the close of business on November 12, 2026.

没有 ex-date——它由交易所结算规则决定。所以 `ex_date` 允许用**显式推导**
（record date 在 T+1 下等于 ex-date）而不是原文引用，对应项目工作流第 4 步的
「supporting quotation **or explicit derivation**」。证据记录里 `method` 字段
区分 `QUOTATION` 与 `DERIVATION`。

**(2) 分红声明藏在附件里。** Apple 2026-11-09 的 8-K 是发债；分红在 11-02
财报 8-K 的 **EX-99.1**。只取 primary document 的策略永远看不到它——这正是
项目文档「部分股息公告没有独立 SEC 文件」那条 lesson 的具体形态。

---

## 3. 三态判定规则

```
任何字段 CONFLICT                        → BLOCKED
证券身份未解析 / 事件类型冲突              → BLOCKED
任一 AF-critical 字段无证据                → BLOCKED
仅 cash-timing 字段缺失                  → INDICATIVE
全部必需字段有证据且一致                  → VERIFIED
```

另外三条硬约束：

- **事件身份用日期锚定，绝不用待验证的金额锚定**，否则错误金额会去挑选
  「能确认它自己」的文件。
- **as-of 之后发布的证据一律排除**（`FUTURE_EVIDENCE_EXCLUDED`），避免未来信息泄漏。
- **检索失败 ≠ 事件不存在**。`RETRIEVAL_FAILED` / `NO_EVIDENCE_FOUND` /
  `ACCESS_DENIED` 分开记录。

---

## 4. 两条 Route（这就是被评测的 Routing Improvement）

| | `v0-naive`（baseline） | `v1-playbook`（candidate） |
|---|---|---|
| 来源顺序 | 固定：IR 首页爬 → SEC → Nasdaq | playbook 决定；已知无效来源直接跳过 |
| SEC 检索 | 最近 10 条申报，**无表单过滤、无日期窗口** | 表单过滤 + ex-date 日期窗口 |
| 取哪份文件 | 只取 primary document | 读 filing index，**优先 EX-99 附件** |
| Nasdaq alert | 每次都试 | 标记 `SKIPPED_DEAD_END`，零请求 |
| 早停 | 无，跑完全部步骤 | 必需字段齐了立即停 |
| 跨事件记忆 | 无 | **写回 per-issuer playbook** |

### Playbook：把「某公司官网怎么查」蒸馏成可复用配方

`playbooks/<TICKER>.json` 记录：哪个来源真正产出了证据、哪些表单与附件命名
约定有效、哪些 IR 路径是死路、IR 站是否 JS 驱动导致首页爬取无效。
同一发行人的下一个事件直接从这份知识出发，而不是从零探索。

---

## 5. 评测协议（三阶段，保证可比）

```
warm     live   两条 route × 全部案例   learn=False   → 建立快照并集，不写 playbook
train    replay candidate × dev split  learn=True    → 只在开发发行人上学 playbook
measure  replay 两条 route × 全部案例   learn=False   → 读同一份字节，差异归因于策略
```

**为什么必须 replay：** 如果两条 route 各自实时联网，比的是网站响应速度而不是
路由策略。预热后两条 route 读完全相同的快照，attempts 与 elapsed 的差异才可归因。

**held-out 按发行人切分**，不是按案例切分——否则同一发行人的变体会泄漏 playbook。

### 指标

文档要求的五项 + 两项安全指标：

| 指标 | 定义 |
|---|---|
| Complete-field Coverage | 全部必需字段**有证据**的案例占比（CONFLICT 也算有证据） |
| Manually Reviewed Correctness | **仅** constructed + human_review 案例中状态与预期一致的占比 |
| Evidence-reviewed Correctness | 再加上 machine_attestation（机器举证）案例；**与上一项不可混用** |
| Retrieval Attempts | 策略实际发起的检索步数，**含缓存读取**，只排除主动跳过 |
| Modeled Live Latency | 按 warm 阶段实测的 per-URL 真实延迟，对该 route 请求的 URL 求和 |
| Replay CPU | 解析与验证的 CPU 耗时，单列，**不代表真实延迟** |
| Appropriate Abstention | 应弃答案例中未被判为 VERIFIED 的占比 |
| False Verification Rate | VERIFIED 输出中实际不该 VERIFIED 的占比 |
| Evidence Citation Accuracy | 证据是否带真实原文引用与可定位 span |

两个耗时口径必须分开看，这是第一版报告踩过的坑：

- **只数真实 socket 请求**会让所有 replay 运行的 attempts 恒为 0，指标失去意义。
  路由决策「要不要取这份文档」才是被评测的对象，缓存命中同样是一次决策。
- **replay 的 CPU 耗时不是延迟**。候选读的文档更多（也更相关），CPU 反而更高；
  拿它当延迟会得出「改进后更慢」的错误结论。因此另建 URL→实测延迟映射，
  两条 route 对同一 URL 付同样的钱，差值才归因于策略。无实测样本的 URL
  按 900 ms 计，并在报告中披露。

### Ground truth 的诚实处理

vendor 声明**不是** ground truth。案例带 `label_source`：

- `constructed`：由已核对证据的案例扰动一个维度而来，预期结果由构造保证。
- `human_review`：人工对照引用证据确认（`cli.py review --case X --mark VERIFIED`）。
- `machine_attestation`：**机器举证**，不是人工复核（`cli.py attest --case X --apply`）。
  准入判据：状态 VERIFIED、全部字段 SUPPORTED/DERIVED、每条证据来自权威源、
  QUOTATION 必须带原文 token 与发布日、DERIVATION 必须带显式规则。
  **两条 route 都检**，避免只用候选的成功来挑样本。
- `pending_review`：真实声明，尚未取得举证或人工确认。

correctness 与 abstention 只在已标注案例上计算，报告里同时披露未复核数量。

**举证有选择效应，必须知道**：真实声明只有在至少一条 route 产出带可核验引用的
VERIFIED 时才拿到 `machine_attestation` 标签；两条都失败的仍是 `pending_review`，被排除在分母外。
所以 Evidence-reviewed Correctness 的**绝对水平偏高**（取不到证据的难案不在分母里），
应当读 v0→v1 的**差值**，不要读水平。

---

## 6. 用法

```bash
python3 cli.py cases --as-of 2026-11-28   # 构建案例集（真实 + 构造）
python3 cli.py cases --mode replay        # 离线夹具：只用本地快照重建，零网络
python3 cli.py warm                        # live 预热快照（数分钟）
python3 cli.py train --reset               # 在 dev 发行人上学 playbook
python3 cli.py eval                        # 配对评测，输出 runs/report.md

python3 cli.py run --ticker AAPL --route v1-playbook   # 单案完整 trace
python3 cli.py review --export                         # 导出待人工签署清单 + 证据卷宗
python3 cli.py review --import runs/review_queue.csv   # 回填人工裁决
python3 cli.py review --case AAPL-2026-11-12           # 查看单案证据并人工标注
python3 cli.py attest --case AVGO-2026-09-21 --apply   # 机器举证（区别于人工标注）
python3 cli.py trace --case AAPL-2026-11-12            # Task 1 五项走查
python3 cli.py corroborate --case XOM-2026-11-16       # 多花一次官网访问，测独立性
python3 cli.py sentinel-check                          # 改词表后必跑：误伤 + 漏抓双向检验
python3 cli.py robots                                  # 各站点访问策略与实际放行/拒绝
python3 cli.py consistency                             # 校验 README §0 数字与评测结果是否一致
python3 cli.py freeze --tag v3.2                       # 冻结代码/数据/指标哈希与复现命令
python3 -m unittest discover -s tests -v               # 180 项单元测试，无网络
```

产物：

- `runs/report.md` — 评测报告（全量 / dev / held-out 三张表 + 逐案明细）
- `runs/comparison.json` — 结构化对比
- `runs/measure/<case>__<route>.json` — 每次运行的完整证据链与逐次检索日志
- `data/snapshots/` — 原始文档快照 + sha256 + 抓取时间
- `playbooks/` — 学到的 per-issuer 检索配方
- `runs/traces/*.md` — Task 1 五项走查（含构造冲突案例）
- `runs/corroboration/*.json` — 第二来源探针结果
- `runs/sentinel-check.json` — 哨兵词表的双向安全检验
- `runs/robots.json` — 各主机 robots 策略状态与放行判定
- `runs/review_queue.csv` / `runs/review_dossier.md` — 人工签署队列与证据卷宗
- `data/robots/` — robots.txt 缓存与抓取时间

---

## 7. 目录

```
d2d/
  model.py       数据对象、三态、reason codes、证据方法
  contract.py    US-DIST 字段契约（源自 Ulysses 5.a）+ AF 影响函数
  textutil.py    确定性文本与日期解析
  net.py         限速 HTTP、快照缓存、live/replay、逐次检索日志
  extract.py     正则抽取 + 原文 span
  verify.py      四层验证与三态判定
  router.py      v0-naive / v1-playbook 两条策略
  playbook.py    per-issuer 配方蒸馏与复用
  cases.py       案例集构造与 ground-truth 标注口径
  evaluate.py    三阶段协议、指标、报告
  sources/
    vendor.py    公开分红表 → Claim
    sec.py       EDGAR batch / naive 两种检索
    issuer.py    IR explore / replay
```

---

## 8. 已知边界

- **来源可得性是天花板。** 路由优化能减少无效检索、能正确弃答，但不能凭空
  创造出不存在的公告。不要把它当成覆盖率提升手段。
- **样本量。** 构造案例可控，但真实 BLOCKED 样本很少，abstention 比率的分母小，
  单案变化就是若干百分点。报告里同时给出分子分母。
- **elapsed 是策略耗时，不是真实世界延迟。** replay 下不含网络时间；真实延迟
  由来源响应方差主导，这正是采用 replay 的原因。真实延迟用 modeled 口径单列。
- **覆盖率与正确性会分离。** XOM 就是例子：两条 route 都取到了证据（覆盖率相同），
  但 baseline 从 IR 页面取证时触发 `EVENT_TYPE_CONFLICT`（同一篇稿子同时宣布分红与
  200 亿美元回购）而 BLOCKED，候选锁定 SEC EX-99.1 后 VERIFIED。只看覆盖率会漏掉
  这个改进。
- **真实案例的 correctness 尚未计入。** 12 条真实声明仍是 `pending_review`，
  所以 XOM 这类真实案例的状态改善**不会**反映在 correctness 数字里，只在逐案表中可见。
  这是刻意的：不把机器判定冒充人工复核。
- **未实现**：CA-DIST、并购 / 拆股 / 配股 Route、人工审核队列 UI、下游 Ulysses
  集成。字段契约已按 5.b–5.h 预留结构，但本版只实现 5.a。
- **IR 注册表是策展的参考数据**，真实系统里应来自 Security Master。

---

## 9. 从真实文档里学到的检索规律（已固化为回归测试）

这几条都不是猜的，是 held-out 发行人暴露出来后修的：

1. **附件命名风格远比想象的多。** `ex991`（Apple）、`exhibit991`（PepsiCo）、
   `hd_exhibit991x...`（Home Depot）、`livef8k3q26991`（ExxonMobil，连 `ex` 前缀都没有）。
   只认 `ex99` 的正则会把后三家的新闻稿全部判成 0 分，预算被别的附件吃掉。
2. **SOX 认证附件永远不含分红声明。** `exhibit31x` / `exhibit32x` 必须降权，
   否则一份 10-Q 的三张认证书就能耗尽 max_docs 预算。
3. **record date 的措辞会插入证券限定语。** XOM 写的是
   "shareholders of record **of common stock at** the close of business on ..."，
   而不是常见的 "as of"。KO 用 shareowners，MSFT 干脆用表格。
4. **财报脚注里的 per-share 金额不是声明。** PepsiCo 10-Q 有
   "Cash dividends declared per common share were $1.4800"，但没有 record/pay date，
   无法锚定事件身份，必须拒绝——抽到金额不等于拿到证据。

---

> **以下 §10–§14 是按轮次追加的设计笔记。**
> 保留它们是因为里面记录的是「为什么这么设计」和踩过的坑，不是当前指标。
> 文中出现的一切数字均为**当轮口径**；当前水位一律以 §0 Current State 为准。

## 10. 独立性模型与构造冲突

### 10.1 「两个网站」不等于「两个来源」

SEC 的 EX-99.1 **就是发行人新闻稿本身**。sec.gov 和公司官网多数时候是同一份
文件的两个副本。按域名数来源，会把一份稿子数成两个独立证据。

`d2d/provenance.py` 因此按三层判定，而不是按域名：

1. **origin_class** — 谁作出的声明（发行人公告 / 发行人定期报告 / 交易所 / 监管直发）
2. **declaration_key** — `(amount, pay_date, record_date)` 三元组哈希。
   同样的金额加同样两个日期，就是同一份声明，与页面装饰无关
3. **legal_character** — `FILED_CERTIFIED` > `FILED` > `FURNISHED` > `UNFILED_WEB`，
   读 8-K 的 `items` 字段判定，**不读域名**

第 3 条有实测反例：AAPL / XOM / PEP 的分红 8-K 的 items 都含 2.02 或 7.01，
属于 **furnished**（未经 SOX 认证）；而 KO 的分红证据在 10-Q 里，是 **filed + 认证**。
按域名把 sec.gov 一律当最高级，会把这三家的法律地位标高。

印证分五级，按**字段**给，案件级取 AF-critical 字段的**最小值**（不是平均）：

| 级别 | 含义 |
|---|---|
| L0_NONE | 无引用型证据 |
| L1_SINGLE | 只有一个来源 |
| L2_ECHO | 多份文档，但同一份声明 —— **不是**交叉验证 |
| L3_WEAK | 两个独立来源，但都不是认证文件 |
| L4_STRONG | 两个独立来源，至少一个 FILED_CERTIFIED |

三态判定不变，印证级别是**独立元数据**，不新增第四种状态。

### 10.2 构造冲突：只造副本，绝不动真快照

真实语料里跨源真冲突为 0，裁决代码没被压测过。
`d2d/sources/synthetic.py` 复制真实文档后扰动，给新 URL（`synthetic://`）
与新 doc_id，标 `is_synthetic=True`，**原快照一个字节都不动**。
合成证据不计入印证，伪造的第二来源不能把案件抬成「多源互证」。
注入对两条 route 完全对称，只压测裁决层。

12 案实测：状态准确率 100%，**诊断原因码准确率 100%**。
两个指标分开报，因为「BLOCKED 对了但诊断错了」只看状态是发现不了的。

`UNIT_MISMATCH`（只报总额）与 `SCOPE_DIFFERENCE`（含补充分红）
**只识别不自动裁决**：换算需要股本数或分项证据，本版没有。
猜一个换算比弃答更糟，所以保持 BLOCKED 并给出专门 reason。

### 10.3 必须如实说的一件事：现在全是单源验证

42 案里所有 VERIFIED 输出，`single_source_verified_pct = 100%`。
Echo Rate 与 Corroboration Rate 都是 0 —— 不是因为独立性好，
而是因为**默认路由字段齐了就早停，第二个来源根本没进来过**。

`cli.py corroborate` 就是为此加的探针：字段已齐之后故意多花一次官网访问。
XOM 是唯一探针成功的案例，结果值得看：

- 金额 / record_date / pay_date：L1_SINGLE → **L2_ECHO**（不是 L3）
- 案件级仍 **L1_SINGLE**，因为 currency 与 ex_date 只有推导值
- 状态 VERIFIED → **BLOCKED**，`EVENT_TYPE_CONFLICT`（同稿同时宣布回购）

多访问一次官网，没买到独立性，反而把案件打成 BLOCKED。
AAPL / KO / AVGO 探针返回 `no issuer evidence`（官网 JS 驱动）——
4 个案例只有 1 个成功，这个比例本身就是结论。

**把这套系统称作「多源交叉验证」是不成立的。** 它是一个单源权威验证系统，
外加一个已经建好、但还没有足够真实样本去行使的独立性模型。


---

## 11. 没见过的东西怎么办：形态哨兵 + 漂移监控

### 11.1 先说测出来的洞

七种真实存在但系统没见过的公司行动，实测四种被**静默放行**：
可选股息（DRIP 选新股）、scrip 股息、分期支付、宣派待批准。

它们的金额、币种、两个日期全都对得上，四层检查全过。
但 Ulysses 5.a 是现金公式，对 scrip 股息根本不适用。

**根因：架构只在「字段对不上」时弃答，不在「事件性质变了」时弃答。**

### 11.2 哨兵

`extract.event_shape_flags()` 是**否决层不是抽取器**：只决定要不要弃答，
永不产出字段值。命中即 `UNRECOGNISED_EVENT_SHAPE` → BLOCKED，不管字段多齐。

两条被实测推翻的设计，值得记住：

1. **扫全文行不通。** 474 份真实快照命中 35 份（7.4%），
   全是董事薪酬选择权、Form 4 内部人买入、离职补偿分期、IR 导航链接。
   改成只扫**每股金额附近**的窗口，且命中句必须提到 dividend/distribution，
   没有金额就不扫。35 → 1。
2. **普通 DRIP 不是异常。** 剩下那 1 条是过户代理的服务介绍。
   DRIP 多在二级市场买入，不改变现金分红性质。
   能选**新发股票**代替现金才是异常。删掉这条独立判据后 → **零误伤**。

同理排除「annual dividend paid in four quarterly installments」——正常季度实践。

### 11.3 效果

8 条形态案例（AAPL / AVGO 各 4）全部 BLOCKED，原因码全对。
**已有 42 案状态零变化，真实案例上哨兵零触发。**

| 指标 | 改动前(42案) | 改动后(50案) |
|---|---|---|
| Complete-field Coverage % | 64.29 | 70.00 |
| Reviewed Correctness % | 96.43 | 97.22 |
| Evidence-reviewed Correctness % | 97.14 | 97.67 |
| Retrieval Attempts (mean) | 8.36 | 8.30 |
| False Verification % | 0.00 | 0.00 |

### 11.4 漂移监控：四个当天可见的领先指标

准确率要等人工标注才动。这四个当天就动，而且动在准确率之前：

| 指标 | 含义 | v1 当前值 |
|---|---|---|
| UNKNOWN 分类率 | 分类器读不懂了 | 2.0% |
| 抽取缺口率 | 有内容但抽不出（≠ 死路） | **52.0%** |
| 形态拦截率 | 哨兵见到未建模形态 | 16.0% |
| 新域名率 | 证据来自训练没见过的站点 | 0.0% |

**52% 的抽取缺口率一直存在，只是以前没被计量。**
一半案例遇到过「页面里有分红内容但读不出来」，这是措辞或结构变化最早的信号。

四个指标单独报，不并进准确率：上升是「该去看一眼」，不是错误率证明。

### 11.5 什么能自学，什么不能

- **能**：检索路径、死路、页面结构、哪家只在 10-Q 披露。错了代价是检索成本，可回滚。
- **不能**：事件语义、AF 公式映射、税率。错了代价是持仓金额，不可回滚。

文档 5.c 拆股公式自己就有 A/B 口径矛盾（10 合 1 按字面 1.1、应为 0.1，差 11 倍）。
人写的规格都不自洽，让系统从数据归纳口径是在赌钱。


---

## 12. 改哨兵词表的安全绳：`sentinel-check`

词表是手写的，以后还要手工扩。每改一次都可能拦掉健康案例。
以前这个检验是手动跑的——手动的事迟早会被跳过，所以做成了一条命令。

```bash
python3 cli.py sentinel-check          # 全量：474 份快照 +  fixtures
python3 cli.py sentinel-check --quick  # 只跑 fixtures，秒回
```

**只查误伤是可以作弊的：把词表删光就是零误伤。** 所以必须两边同时过：

| 检查 | 目标 | 当前 |
|---|---|---|
| 真实语料误伤 | 0 | 0 / 474 |
| 已知无害说法不被拦 | 全过 | 7/7 |
| 已知危险形态仍被抓 | 全过 | 4/4 |

任何一边不过 → 退出码 1。

七条无害说法全部逐字取自真实语料，都是当初造成误伤的原文：
董事薪酬选择权、Form 4 内部人按 DRIP 买入、年度分红按季四次发放、
过户代理计划介绍、离职补偿分期、借款分期偿还、供应商融资提前付款选择权。

每条 fixture 都**先接一句真实分红声明再追加无害文本**，
这样每股金额存在、声明窗口真的被打开——否则 fixture 会因为「压根没东西可扫」而假装通过。

守卫本身也有回归测试：删光词表、放宽成裸词 `elect`，两种改法都必须被判 FAIL。


---

## 13. 补两个窟窿：读不出的，和只有单一来源的

### 13.1 「抽取缺口」里藏的不是读不出，是读错了

52% 的缺口率逐份查下来，只有 **12 份不同文档**（同一份 10-K 在 AAPL 多个变体里被重复计数）。
打开一看，问题比"读不出"严重：

| 文档 | 抽出来的值 | 实际应该 |
|---|---|---|
| PEP 10-Q | 币种 **EUR** | USD |
| O 10-Q | 金额 **3.258** | 0.2715（月度） |
| MAIN 新闻稿 | 金额 **0.30** | 0.27（常规月度） |

PEP 那个 EUR 来自它发的**欧元债券**表格——"these notes, issued in euros"，跟分红毫无关系。
O 那个 3.258 是**年化**股息。MAIN 那个 0.30 是**补充**股息，不是常规月度。

**根因和哨兵第一版一模一样：该只看声明句的地方，代码在扫整份文件。**
修哨兵时改了，币种和金额抽取里还留着。

这些错值当时没造成错判，纯粹是因为这些文档没有日期、过不了身份锚定被挡掉了。
**是运气，不是设计。**

### 13.2 改法

1. 币种抽取锚定声明窗口，且命中句必须提到 dividend/distribution
2. 分项判据（supplemental/special）同样锚定，远处一个 additional 不再触发
3. 排除年化口径（annualized / per annum / full-year）
4. 新增「提息」措辞 `dividend to X per share from Y`——Realty Income 第 137 次提息整条被漏掉就是因为这个
5. 多个每股金额并列时，用**声明动词**（declared/announced）认出哪一个是本次声明

第 3 条是被自己咬出来的：加完提息措辞后，PEP 立刻抽出 5.92——那是年化。补上年化排除才干净。

**缺口率 52% → 8%，50 案状态零变化，误验证率仍为 0。**

中间还修了一个不真实的 fixture：CAD 冲突案例原本把币种句追加在文件末尾，
真实公告不会这么写。锚定后够不着了，改成放进声明句内——是 fixture 不真实，不是锚定错了。

### 13.3 定期报告脚注：第一个真正的第二来源

10-Q/10-K 是 **filed + SOX 认证**，而且和 8-K 公告是**两份不同的文件**，不是同一份稿子的副本。
这是本语料里唯一现实的独立印证路径。

但脚注说的是**某个期间**的金额，没有日期。所以这条通道：

- **只出金额，绝不出日期**
- **绝不参与身份锚定**（否则去年的数字就能认领今年的事件）
- 走独立轨道进入证据池，在身份锚定**之后**
- 单独一份脚注永远不能把案件抬成 VERIFIED

路由侧：命中的是公告（8-K/EX-99.1）时，**最多多花一次请求**去取一份定期报告。
命中的本来就是定期报告则跳过。

### 13.4 结果：金额印证到了，案件印证还没有

**AAPL 的金额首次达到 L3_WEAK**，两个真正独立的来源：`ISSUER_PERIODIC` + `ISSUER_RELEASE`。

但案件级仍是 L1_SINGLE。因为案件级取 AF-critical 的**最小值**，
而脚注只印证金额，日期还是单源。**这是事实，不是指标没调好。**

所以报告分两个口径：

| 口径 | 值 |
|---|---|
| 金额印证率（L3+） | **22.22%** |
| 案件印证率（L3+） | 0% |
| 案件单源率 | 100% |

推导字段显式继承母字段级别：ex_date 继承 record_date，currency 继承 distribution_amount。
它们没有独立主张，不该显示成一个没有来源的 L1。

代价：检索次数均值 8.30 → 9.32。**多一次请求买到了金额上的独立印证，没买到日期上的。**
XOM 的 10-Q 里没有每股数字，探针如实报 NO_FIELD_EVIDENCE。

要拿到案件级印证，需要第二份**带日期**的独立文件。本语料里目前没有。

---

## 14. 多来源怎么核实、网页读不到怎么办

这一节回答四个问题：印证怎么才算数、验证环节改了什么、抓取怎么兜底、读不到的页面怎么处理。
所有结论都有实测支撑，**其中两条推翻了我上一轮的说法**。

### 14.1 先纠错：上一轮报的「金额印证 22%」是虚的

上一轮我说 AAPL 金额首次达到 L3_WEAK，两个独立来源。**这个说法过强了。**

推翻它的是 ExxonMobil。结构化事实里 XOM 最近一期报告的每股股息是 **1.03**，
而被验证的声明是 **1.07**。差 4 分钱，不是矛盾——是**提息**。

这说明一件事：

> 另一份文件说「这家公司每股派 1.03」，跟「这次派 1.07」不是同一件事。
> 前者是**常备费率**，后者是**本次事件**。费率会变。

回头看 AAPL：10-K 脚注原文是
`As of September 26, 2026, the Company's quarterly cash dividend was $0.27 per share`——
说的是**截至 9 月 26 日的费率**，而被验证的是 **11 月**那次派息。同一个数字，不同的期间。

PepsiCo 也一样：脚注覆盖 `12 weeks ended June 13, 2026`，事件是 9 月那次。

**所以按期间对齐重做了口径。**

### 14.2 期间范围：`EXACT` 与 `RATE_ONLY`

每条证据现在带一个 `period_scope`：

| 取值 | 含义 | 谁能给 |
|---|---|---|
| `EXACT` | 说的就是**这次事件** | 通过日期锚定的声明；期间包含事件日的结构化事实 |
| `RATE_ONLY` | 只是**常备费率**，期间不同或未写明 | 脚注、期间不匹配的事实 |

分级新增一档 **`L2_RATE`**，位置在 `L2_ECHO` 和 `L3_WEAK` 之间：

```
L0_NONE  没有证据
L1_SINGLE 单一来源
L2_ECHO   同一份文件看了两遍
L2_RATE   两份文件，但第二份只说常备费率      <-- 新增
L3_WEAK   两个来源，同一作者家族，都对准本次事件
L4_STRONG 两个来源，不同家族，都对准本次事件
```

**只有 `EXACT` 的证据才计入独立来源。** 实测结果：

| | 改之前 | 改之后 |
|---|---|---|
| 金额真印证率（L3+） | 22.22% | **11.11%** |
| 仅费率一致（L2_RATE） | 混在上面 | **22.22%** |

一半是误算。现在唯一站得住的 L3 是 **CSCO**：10-K（申报号 …132）与 10-Q（申报号 …185）
两份**不同申报**都覆盖事件期间。

### 14.3 过期费率绝不能变成「矛盾」

这是收紧口径时最容易踩的坑。如果把 XOM 的 1.03 当成第二个来源塞进裁决池，
它会和 1.07 打架 → 冲突 → BLOCKED。**一次正常提息会被判成数据矛盾。**

所以 `RATE_ONLY` 证据**完全不进裁决池**，只参与印证分级，并在
`diagnostics.rate_only_evidence` 里单独列出来。

回归测试 `test_stale_rate_must_not_manufacture_a_conflict` 锁死这条。

### 14.4 同一份申报的两种表示，不算两个来源

同一个陷阱换了个马甲：XBRL 事实和 10-Q 的 HTML，如果来自**同一个申报号**，
那就是一份文件两种格式，不是两个来源。

所以定期报告的来源指纹改用**申报号**而不是引文文本：

```python
if form.startswith(("10-Q", "10-K")) and doc.accession:
    return "accession:" + doc.accession.replace("-", "")
```

同申报号 → 折叠成 `L2_ECHO`；不同申报号 → 才算两个来源。
跟「SEC EX-99.1 就是发行人新闻稿」是同一条道理。

### 14.5 抓取兜底：三级阶梯

原来只有一条路：读网页 → 解析 HTML。读不到就算完。现在是三级：

| 级别 | 通道 | 需要什么 | 本轮实测 |
|---|---|---|---|
| 1 | SEC 申报 / 发行人网页 | HTML 可解析 | 原有 |
| 2 | **嵌入 JSON 还原** | 页面是 JS 渲染，但数据在 payload 里 | 通道打通，本批案例 0% 命中 |
| 3 | **SEC 结构化事实（XBRL）** | 只要 CIK，不要 DOM | **12% 案件出证** |

第 3 级接口：

```
https://data.sec.gov/api/xbrl/companyconcept/CIK{cik:010d}/us-gaap/CommonStockDividendsPerShareDeclared.json
```

它一次解决三件事：

- **不用解析 HTML**，JS 渲染拦不住它
- **币种是显式的**：单位键就是 `USD/shares`，不用再从裸 `$` 推断
- **带申报日期**，as-of 判定有真实时间锚

**但它不是第三个独立来源。** XBRL 事实是发行人在同一份 10-Q/10-K 里打的标签，
属于 `ISSUER_PERIODIC` 家族，跟脚注是回声关系。把它当新来源会虚增印证等级。

### 14.6 兜底逻辑一开始装反了

第一版我把 XBRL 探针放在 `if _covered(extractions)` 里面——**只在成功时才跑**。
真正需要兜底的「什么都没找到」反而不触发。

改成失败时优先跑之后，PEP 的变化：

| | 改之前 | 改之后 |
|---|---|---|
| 原因码 | `NO_EVIDENCE_FOUND` | `EVENT_IDENTITY_UNMATCHED` |
| 金额证据 | 无 | **1.48，来自认证申报** |
| 币种证据 | 无 | **USD，显式单位** |
| 状态 | BLOCKED | BLOCKED（日期仍缺，正确） |

这正好落在文档那条 lesson 上：**区分「检索失败」和「无证据」**。
现在能说清楚「金额我们拿到了，只是确认不了日期」，而不是笼统一句「没找到」。

### 14.7 期间过滤：结构化事实里混着累计数

同一个标签下，Apple 同时报：

- `0.27`　2026-03-29 → 2026-06-27（一个季度）
- `0.79`　2025-09-28 → 2026-06-27（九个月）
- `1.06`　2025-09-28 → 2026-09-26（全年）

取最新一条会拿到 **1.06**，错得离谱。所以按**期间长度**过滤：月度 20–40 天、
季度 75–105 天、半年 160–200 天，其余一律丢弃。

而且 `select()` **自己再校验一次**，不信任调用方已经过滤过——
因为年度区间**也包含**事件日期，光判断「包含」会把全年总额选成本次派息。
这个漏洞是测试 `test_selection_uses_period_not_amount` 抓出来的。

### 14.8 JS 页里到底有什么：PepsiCo 实证

`https://www.pepsico.com/investors/dividend-information` 返回 200、201 KB，
可见 DOM 里一个分红字都没有。但它的 `__NEXT_DATA__` 里藏着一张完整 HTML 表：

```
Declared | Amount | Record | Payable | Type
05/06/26 | $1.48  | 06/05/26 | 06/30/26 | Regular Cash
02/04/26 | $1.4225| 03/06/26 | 03/31/26 | Regular Cash
...共 103 行
```

**不需要浏览器，字节本来就在快照里。** `d2d/embedded.py` 把 JSON 里的 HTML 片段挖出来，
交给**同一套抽取器、同一套规则**——日期锚定、as-of 排除、冲突裁决一条都不少。

### 14.9 顺带修掉两个真 bug（表格通道一直是坏的）

还原出文本后发现表格抽取器还是返回空。查下来两个缺陷，都是通用的：

1. **日期解析完全不认数字格式。** `05/06/26`、`1/8/2027` 一个都解析不出来，
   103 行历史解析出 **0 个日期**，整个表格通道静默失效。
   已补 `MM/DD/YY` 与 `MM/DD/YYYY`；首位大于 12 时**拒绝**而不是猜成 DD/MM。

2. **表头别名缺短写法和连字符。** PEP 用 `Declared/Amount/Record/Payable`，
   MAIN 用 `Ex-Dividend Date`（归一化后带连字符，映射表里没有）。
   已补别名，并把归一化从「去空格」改成「去掉所有非字母数字」。

这解释了之前遗留的「MAIN 新闻稿表格列齐全却抽不到」。修完后 PEP 六月那行能完整抽出
金额 + 登记日 + 派息日 + 币种。

**但本批 50 案的嵌入还原命中率仍是 0%**——因为这些页面里没有对应事件的行
（PEP 表最新到 6 月，案例是 9 月）。通道通了，数据没覆盖，如实报 0。

### 14.10 会学错的地方：JS 页不是死路

一个更隐蔽的问题。JS 页的正文里没有分红措辞 → 旧逻辑归入 `dead_paths` →
playbook 学会「这个站点是死的」→ **从此永久绕开一个活着的站点**。

渲染方式不是站点死亡。现在单独分出 `js_shell_paths`，不写进死路名单。

这条属于「能自学什么」的边界：**可以学检索路径，但不能把「我读不懂」学成「这里没东西」。**

### 14.11 代价与仍然做不到的

**代价**：检索均值 9.32 → **11.38**（仍优于 baseline 15.08）。
多出来的请求买到了显式币种、真实申报日期，以及 PEP 这类案件从「没证据」变成「有金额缺日期」。

**仍然做不到**：

- **案件级印证率仍是 0%。** 案件级取 AF-critical 最小值，日期始终单源。
  要突破得有第二份**带日期**且**期间对准本次事件**的独立文件，本语料里没有。
- **金额真印证只有 CSCO 一例。** 不是代码问题，是数据覆盖问题。
- **没有真正的浏览器渲染。** 嵌入 JSON 能救 Next.js 这类把数据放在 payload 里的站点；
  如果数据是运行时再发 XHR 取的，本级兜底无效，只能落到第 3 级。
- **没有单案总时限。** 单个 URL 超时 25 秒、重试一次，一个慢站点可能拖住整案。
  预热时实测出现过一次约 8 分钟的停顿。

### 14.12 本轮验收

| 项目 | 结果 |
|---|---|
| 单元测试 | **87 项全过**（新增 24 项） |
| 50 案逐案状态 | **零变化** |
| 哨兵双向检验 | **PASS**：489 份快照 0 误伤 / 7 无害全放过 / 4 危险全捕获 |
| 误放行率 | 0% |
| 冲突诊断准确率 | 100% |

---

---

## 15. 历史与变更

- `CHANGELOG.md` — 逐版本变更摘要（v1 初版 / v2 第一轮评审修补 / v3 第二轮评审修补）。
- `docs/experiments.md` — 三轮评审的完整实验过程、探针、当轮数字与被推翻的判断。

搬走的原因很直接：这些内容里每一节都带着自己那一轮的「最终数据」，
和顶部并列时读者无法判断哪个才是现在的口径。现在 README 只有一个 Current State。

### v3 这一轮改了什么（2026-11-30）

1. **抓取层遵守 robots.txt**（`d2d/robots.py`）。此前抓取层从不读 robots，
   而 vendor 条款只给「遵守 robots.txt 的爬虫」豁免自动化禁令——不读就援引不了。
   现在闸门在唯一网络入口上，`fetch_json` 也走同一条路；replay 读本地快照不算请求，不设闸。
   实测：SEC 与 vendor 的目标路径全部放行；`api.nasdaq.com`、`investors.broadcom.com`
   被拒（前者原本就是超时死路，后者原本 403）。

   **这只是访问控制，不等于数据合规已完成。** 爬虫例外是否适用于内部研究程序、
   完整页面留存与交付物再发布（本地存有 34 份 vendor 页面全文，约 3.0 MB）、
   竞争性数据库与模型训练限制、机构内部使用定位，**四项均未确认**。
   逐条状态见 `docs/data-compliance.md`。对外表述统一为
   「已实现 robots.txt 访问控制，数据使用权限仍需按具体用途确认」。
2. **离线夹具**：`cases --mode replay` 只用本地快照重建 91 案，字段零差异，全程不联网。
3. **真实口径置信上界**：新增 `false_verification_real_upper95_pct`。
   12 个放行里只有 10 个是真实事件，上界从 22.09% 修正为 **25.89%**。
4. **人工复核闭环**：`review --export` 出待签队列 + 证据卷宗，`review --import` 回填。
   空备注、非法裁决、构造案三种情况一律拒收。**人工复核数量仍是 0——这一步只能由人做。**
5. **否定与历史语境误拦**：真声明旁边一句「去年股东否决了拟议分红」或
   「公司不再预期派发特别股息」，此前会把整案拦掉。现在双重闸门：
   只有同区域存在未否定的终局声明时才抑制该旁白；单独一句仍然拦。
   全量 841 份快照扫描：**判定零变化**，修的是潜在路径。
6. **来源排序统一**：`_SOURCE_RANK` 按发布方分级改为 `provenance.display_rank`，
   依次看终局性 → 是否修订 → 法律性质（certified > filed > furnished > web）→ 发布方 → 发布时间。
   **只决定冲突时显示哪个值，不参与裁决**；重跑后 91 案状态零变化。
7. **改名**：`agent_review` → `machine_attestation`。旧名读起来像「已经复核过」。
   旧拼写仍可读，不再写入。

### 这一轮里被实测推翻的两条评审意见

- **「事件混淆会导致错放行」**：构造同日 regular/special、相邻 2 天同额、相邻 4 天等
  5 种场景，全部 BLOCKED——身份即使被 ±3 天容差合并，逐字段比对仍抓出日期差。
  且全语料**靠容差匹配上事件的案子是 0 个**。降级为 P2。
- **「未终局措辞过度保守」举的例子**：`previously proposed and has now been approved`
  实测本来就不触发。真正的缺口是否定与历史语境，见上面第 5 条。

### 仍然没解决

- 人工复核 0 案；案件级强印证 0%。
- 三组样本都已被规则改动污染，缺一批从未接触过的发行人。
- 拆股公式 5.c 的 A/B 口径矛盾未解；HD 已 VERIFIED 但标注仍 pending。
- `UNIT_MISMATCH` / `SCOPE_DIFFERENCE` 只识别不裁决；无单案总时限。
