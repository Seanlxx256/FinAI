# GitHub `codex/combined-ca` 与本地 `combined-ca-1215` 比对及合并说明方案

- 日期：2026-12-17
- 本地目标：`E:\work\_UBS\combined-ca-1215`（分支 `codex/combined-ca`，HEAD `449eb5c`，工作树有大量未提交内容）
- 远端分支：[`codex/combined-ca`](https://github.com/Seanlxx256/FinAI/tree/codex/combined-ca)，本次取到的 HEAD：`65ff01e25c6ff70febe944274a57b37adfbdae46`
- 本次只做比对、模拟合并和方案整理；没有合并、提交或改写本地代码。仅对本地目标仓库执行了 `git fetch`，`origin/codex/combined-ca` 现已更新到 `65ff01e`。
- 当前会话目录 `E:\work\_UBS\combined-ca` 是另一条分支 `still07/ca-local-20261214`，不在本次比对范围内。

---

## 0. 结论先行

1. **从 Git 文本层面看，可以合，而且几乎没有冲突。** 远端在当前 HEAD 基础上新增 75 个提交，涉及 812 个文件（28 个修改、784 个新增），文本合并模拟为 **0 个冲突**。
2. **从业务语义看，不能“全量合入后当没事”。** 远端近期能力主要服务旧的“股息 + 4 类非股息 + 加拿大”流水线；本地 1215 已经另起了一套更完整的 11 类 CA engine。两边有 3 个必须现场处理的语义冲突（见第 4 节）：
   - 模型默认值改变，会直接影响本地 DeepSeek 配置；
   - 货币“禁止盲设 USD”和本地“允许 USD 默认”冲突；
   - 远端置信度 “derived 最多 4/5” 和本地 `HIGH` 允许 `DERIVED` 的定义冲突。
3. **建议分三批处理：**
   - **P0（立即做）**：先把本地工作安全锁存；合并远端代码/测试/文档；修模型默认值；把货币并置证据和 PIT/holdout 方法移植进本地 11 类引擎；合入独立证据账本；
   - **P1（随后做）**：LLM 验证的角色守门、IR registry、每日 watcher 作为“发现层”接入；
   - **P2（暂缓）**：加拿大 40 条扩展、25 市场与 AU/HK 试点、约 75 MB 的 ledger/market 快照缓存。
4. **技术上全部 812 个文件都能并入；真正要筛选的是“业务范围”和“运行数据”，不是 merge conflict。**

---

## 1. 比对基线

| 项目 | 本地 `combined-ca-1215` | 远端 `codex/combined-ca` |
|---|---:|---:|
| HEAD | `449eb5c`（2026-12-15 10:23） | `65ff01e`（2026-12-17 14:34） |
| 远端领先提交数 | — | **75** |
| 与本地 HEAD 相比的改动 | — | **812 文件**：28 修改、784 新增；+234,176 / -2,778 行 |
| 工作树 | 18 个已跟踪文件修改；11,025 个未跟踪文件（后台盲测已结束） | 本次只 fetch，未 checkout |
| 本地测试基线（文档） | `test_ca_*.py` 113 + `test_research_*.py` 49 = **162 PASS** | — |

本地工作树需要特别注意：

- **后台全量盲测已结束**（报告更新于 2026-12-17 16:20 后）：`runs/ca-blind-full-v2.2-sameday/` 已完成 198/198 任务并生成 `summary.md`、`evaluation.json` 等；现在可以做 Git 快照或合并，不再有写入竞争。
- 未跟踪文件里 **10,649 个在 `runs/`，约 0.95 GB**（最新数值）；
- 另外 `data/` 约 20.7 MB、`docs/` 约 7.5 MB；
- 因此**绝不能在合并前直接 `git add -A` / `git add .`**，否则会把上万个运行产物一起塞进 Git。
- 新增一个报告文件后，本地工作树仍是“已跟踪修改 + 未跟踪文件”的状态，与远端没有文件路径碰撞。

远端新增文件体积约 84.57 MB，其中：

- `data/` 占 80.42 MB；
- 主要是 `data/ca_ledger/snapshots` 63.04 MB、`data/market_ledger/snapshots` 12.09 MB；
- 真正属于代码、测试、文档的体积很小。

---

## 2. 文件级重叠与模拟合并

本地 18 个已跟踪改动 / 未跟踪代码与远端 812 个改动路径合并去重后，只有 **5 个共同文件**：

| 文件 | 本地改动 | 远端改动 | 自动合并结果 |
|---|---|---|---|
| [d2d/sources/ca_extract.py](../d2d/sources/ca_extract.py) | `_valid_target` 拒绝纯数字目标（如 “100”） | 增加 acquisition date 识别、目标语句中的 completion_date 优先 | 无冲突，两段逻辑可并存 |
| [d2d/sources/q4.py](../d2d/sources/q4.py) | 引入 `ca_pilot`，增加 `action_fields()` 支持回购/拆股/分拆/并购 | 金额正则兼容右括号，如 `$0.27) per share` | 无冲突；需保留本地新增 import |
| [tools/run_ca_agent.py](../tools/run_ca_agent.py) | 增加 BUYBACK family、字段标签、规则抽取和规范化 | 改为全局 LLM 验证，增加 mini/sol 路由、日期角色守门、verdicts、成本统计 | 无冲突；**但有模型默认值语义冲突**，见 4.4 |
| [tools/run_independent_discovery.py](../tools/run_independent_discovery.py) | 兼容 Windows，无 `fcntl` 时不崩溃 | 优先使用 `ir_merged.json`、核心字段加入 ex_date/currency | 无冲突 |
| [tools/run_other_ca.py](../tools/run_other_ca.py) | 增加 SC TO、Form 25、424B 等表单 | `documents_for()` 返回 items/accession；description 支持跨语言语义匹配 | 无冲突 |

其余本地已跟踪修改（research_agent、research_tools、extract、security_master 等）没有被远端改动，未发生路径层面的冲突。

### 2.1 模拟合并与测试结果

我把本地已跟踪改动应用到临时 worktree，再合入远端 `origin/codex/combined-ca`；然后把本地未跟踪的 CA engine 代码、测试和关键测试夹具拷入该预览目录运行：

- 合并：**0 个冲突**，5 个重叠文件自动合并成功；
- 本地 CA / 研究测试：**113 + 49 = 162/162 通过**；
- 远端核心相关测试（ledger、PIT、IR registry、Canada、holdout、webapp snapshot、Q4 等）：**81/81 通过**；
- 以 Linux/macOS 为目标的全量远端套件在 Windows 上不能直接全绿：合入本地测试后共 797 项，仍有 15 error / 3 fail，已知包含：
  - `pwd`、`fcntl` 等 POSIX 专属模块缺失；
  - macOS 证书路径断言；
  - 文件锁/独占写语义测试；
  - `core.autocrlf=true` 导致 holdout 冻结哈希变化（见第 6.2 节）。

**这说明代码合并本身是通的，但 Windows 上的完整回归仍需要平台适配或在 Linux CI 上跑。**

---

## 3. 远端 75 个提交的主要内容

远端不是一次小改，而是一整套“旧分红/PIT 流水线继续工程化”的迭代，主要包括：

| 主题 | 代表提交 | 主要内容 | 对本地 11 类 CA engine 的适配价值 |
|---|---|---|---|
| 货币严谨性 + 置信度上限 | `65ff01e` | 区分 explicit / XBRL / symbol-derived / context-derived currency；T+1 ex_date 标 derived；derived 不能拿满 authority，5 分制最多 4 分；无依据不设 USD | **很高**：本地目前存在多处盲设 USD，见 4.1 |
| PIT 口径 + holdout | `11fbc56`、`4d0f66b`、`f85a5e7`、`499243d`、`3e5fde3` | 区分 announced / confirmation；20 条 unseen-issuer holdout；冻结 manifest；core6、strict explicit-only 双口径 | **很高**：本地 200 条已被反复用于调参，缺少真正的 holdout |
| 证据账本 | `11fbc56`、`c603f16` | 追加式 documents/observations/events/versions/changes/runs/checkpoints，支持 as-of、authority、冲突保留 | **高**：正好对应本地 Phase 2 的版本、补字段、回放需求 |
| LLM 全局验证与模型路由 | `821af9c`、`a2b3acd`、`b1579c9`、`c13e56e` | 规则值可被 LLM 确认/纠正/新增；日期角色定义；引用与来源校验；mini 验证 + sol 升级 | **中高**：可借鉴日期角色守门和混合路由；但不要覆盖本地现有确定性 quote 校验 |
| IR registry | `be18d1a`–`8020fcc`、`d90ce55`、`d207025` | SEC 官网 → IR 域名发现 → 内容校验 → robots 审计 → 合并/复核/健康度 | **高**：本地 non-Q4 IR 召回缺口仍在（如 ABBV 等），但需统一本地 `data/security_master` 与远端 `data/registries` |
| 每日 watcher | `c603f16`、`3cc565b`、`58e1c54` | ticker + as-of 增量发现、checkpoints、digest、8-K 2.01 完成更新 | **高（方向）**：架构正是本地 Phase 2 所需，但实现调用旧 `run_ca_pit` / `run_ca_agent`，不能直接当 11 类引擎入口 |
| Webapp / 导出 / 邮件 / 自动刷新 | `7b3dbc8`、`6651843`、`9e40b2e`、`30817d7`、`34d7143` 等 | 6 字段表、CSV/XLSX/HTML 导出、邮件附件、数据刷新和 CI 校验 | **中**：可复用 UI/导出/运维框架，但远端 webapp 的数据模型仍是旧的 5 类 |
| 加拿大股息 | `5f54a6b`–`8062a7c` 等 | 20 → 40 条加拿大 GT、TMX 交叉核验、CAD/美元、日期规则 | **低（当前阶段）**：本地设计明确 US-first；可留作以后扩市场参考 |
| 25 市场 / AU+HK 试点 | `ce79aa7`、`6229c1a`、`b5e1c8c`、`4deb2d8` | 25 市场 registry、T1–T3 可行性、英语市场 6 条 pilot | **暂缓**：超出当前 US 11 类 engine 的范围 |
| 运维 / 回归 / 财务口径 | `b84a83a` 及后续 R1–R23 刷新 | ops report、成本/token、source health、final regression、provenance | **中**：可复用框架，但阈值和 80 行/36 条等断言写死了远端数据 |

---

## 4. 必须先处理的语义冲突

### 4.1 货币：本地仍在“盲设 USD”，远端已经明确禁止

本地现存问题：

- [d2d/ca_resolution.py:385](../d2d/ca_resolution.py#L385)：只要存在 `amount_per_share` 且没有 currency，就直接写入 `"USD"`；
- [d2d/ca_resolution.py:456](../d2d/ca_resolution.py#L456) 和 [d2d/ca_resolution.py:483](../d2d/ca_resolution.py#L483)：并购的 `cash_ccy`、`receiving_currency` 直接写 `"USD"`；
- [d2d/ca_pilot.py:74](../d2d/ca_pilot.py#L74) 的 `_currency()` 在没有匹配到符号时返回 `"USD"`；
- [d2d/sources/ca_all_extract.py](../d2d/sources/ca_all_extract.py) 多处用“文本里出现 `$` 或 USD 就写 USD”；
- 设计文档 [ca-engine-final-design-20261216.md:44](ca-engine-final-design-20261216.md#L44) 还写着 “For USD-only US issuers, currency may be defaulted to USD”。

远端 `65ff01e` 的做法：

- 区分 currency authority：`explicit`（ISO code / XBRL unit / US$ / U.S. dollars）> `table_derived` > `symbol_derived` > `evidence_derived`；
- 只有在金额上下文明确出现 USD/US$/U.S. dollars，或出现紧邻金额的裸 `$` 时，才允许推断；
- 单纯的 `$` 或全篇任意位置出现美元符号，不足以推断分红货币；
- T+1 推导出的 ex-date 标 `t_plus_1_derived`；
- 没有证据就返回缺失，不发明；
- 对 40 条 US 股息：合同口径 36/40，严格 explicit-only 仅 2/40。这个数字本身说明：如果不改 GT 证据，严格化会“掉分”，但这正是需要展示的诚实指标。

**本地影响被低估的点：**

- 本地 `data/ca-engine-groundtruth-v2.1.json` 中，`engine_fields` 里有 **82 个 currency 字段，全部为 USD；这 82 个字段的 `evidence` 都是空数组**，其中 41 个连 `source_url` 都没有；
- 因此不能把现有 36/40 或 200 条结果直接解释为“货币已经被显式证据验证”。需要像远端 core6 一样补齐 `currency_basis`，再给双口径。

**建议：**

1. 在本地 engine 输出和 GT 中增加 `currency_basis`、`ex_date_basis`；
2. 把“市场默认/发行人所在市场”改名为 `context_derived` 或 `market_derived`，不得标成 `PRESENT`；
3. 对 82 条本地 GT currency 逐条做证据回填；无法回填的降级为 derived 或缺失；
4. 评测同时给出：
   - **contract core6**：允许 US T+1 ex-date 推导和金额上下文货币推断；
   - **strict explicit-only**：只认可显式/结构化单位；
5. 置信度/权威度按 derived 封顶，具体见 4.3。

### 4.2 announced / confirmation 与 holdout：概念可借，字段表不能覆盖本地 11 类

远端 `d2d/pit_contract.py` 是一份只覆盖 4 个旧 family 的映射：

- `STOCK_SPLIT`、`MERGER`、`SPIN_OFF`、`OTHER_CORPORATE_ACTION`；
- 把 `completion_date` 等标为 confirmation；
- 另有 `data/gt-announcement-overlay.json`、late-disclosed 处理、freeze manifest。

本地已经进入 11 类时代，并且有：

- `d2d/ca_action_spec.py` 的 11 类 `ActionSpec`；
- `d2d/ca_engine_benchmark.py` 对 `same_day_fields` 的 schema 校验；
- GT v2.1 / v2.2-sameday 两套冻结数据。

**不能把远端 4 类 `PIT_FUTURE_FIELDS` 直接当成本地的完整 PIT 定义。** 正确做法是：

- 把 `field_phase`（announced / confirmation / late_disclosed）扩展到 11 类；
- 复用远端的 `freeze_manifest` 和 holdout-20 的方法；
- 把当前 200 条 11 类 GT 视为开发集，另建 unseen ticker / unseen issuer holdout；
- 只有在 11 类 holdout 上稳定后，再谈生产 Gate。

### 4.3 置信度：`HIGH` 是否允许 `DERIVED`，需要业务签字

本地 [ca-engine-end-to-end-design-20261217.md:619](ca-engine-end-to-end-design-20261217.md#L619) 及 [第 6.1 节](ca-engine-end-to-end-design-20261217.md#L621) 的口径是：

- `HIGH` = verified + 所有适用 required terms 为 `PRESENT` / `DERIVED` / `NOT_APPLICABLE`；
- 也就是说，**带推导的字段仍可拿 HIGH**。

远端 `65ff01e` 的口径是：

- 只有**直接证据**计入 authority；
- 只要存在 T+1 推导 ex-date 或 symbol/context 推导 currency，5 分制最多 4/5；
- 40 条中 35 条 ex-date 是 T+1 推导、26 条 currency 非 explicit，因此绝大多数事件不能拿满分。

本地建议两种方案任选其一，但必须选：

1. **保持现有三档/四档枚举**，把 `DERIVED` 从 `HIGH` 降为 `MEDIUM`；
2. **保留 HIGH 语义**，但新增 `confidence.evidence_authority`（或 `direct_evidence: true/false`）并在 Trading 展示时明确“含推导字段”。

不要直接把远程 webapp 的 5 分制数字复制进本地生产契约：本地明确采用 `HIGH / MEDIUM / LOW / UNKNOWN` 的业务枚举，而不是未经校准的概率分数。

### 4.4 模型默认值：合并后会用自己的 API key 去请求 GPT 模型（最容易被忽略）

本地 `.env.ca-evidence` 当前只有：

```text
CA_EVIDENCE_MODEL_ID=deepseek-v4.1-flash
CA_EVIDENCE_MODEL_ENDPOINT=https://dashscope.aliyuncs.com/compatible-mode/v1/chat/completions
...
```

**没有** `CA_EVIDENCE_VERIFY_MODEL` / `CA_EVIDENCE_ESCALATE_MODEL`。

远端 [tools/run_ca_agent.py](https://github.com/Seanlxx256/FinAI/blob/65ff01e25c6ff70febe944274a57b37adfbdae46/tools/run_ca_agent.py#L111-L158) 合并后会：

- `VERIFY_MODEL_DEFAULT = "gpt-4.1-mini"`；
- `ESCALATE_MODEL_DEFAULT = "gpt-6.1-sol"`；
- `model_client()` / `_worker_client()` 只读 `CA_EVIDENCE_VERIFY_MODEL`，**没有回退到本地 `CA_EVIDENCE_MODEL_ID`**；
- 因此本地 CA 引擎/benchmark 通过 `_worker_client()` 调用时，会把 `model_id` 改成 `gpt-4.1-mini`，但仍指到 DashScope endpoint，LLM 调用会失败或被拒绝；
- 另外 `data/model-prices.json` 没有 deepseek 的单价，成本统计会回退到默认 GPT 价格，费用字段会失真。

**这是合并后必须立即修的 P0：**

- 默认链改为：`显式参数 > CA_EVIDENCE_VERIFY_MODEL > CA_EVIDENCE_MODEL_ID > 原默认值`；
- 如果没有单独配置可用的 escalation 模型，默认关闭 escalation，至少不能在本地 DeepSeek-only 环境里自动切到 `gpt-6.1-sol`；
- 增加一条 mock 单测，锁定“没有显式 verify model 时必须使用 CA_EVIDENCE_MODEL_ID”；
- 若要保留 hybrid 路由，再显式配置兼容的 escalation 模型或让同一模型承担 escalation。

本地 `_worker_client()` 的调用点至少有：[tools/run_ca_engine_benchmark.py:124](../tools/run_ca_engine_benchmark.py#L124)、[tools/run_ca_benchmark.py:90](../tools/run_ca_benchmark.py#L90)、[tools/verify_ca_engine_gt_v2.py:27](../tools/verify_ca_engine_gt_v2.py#L27)。只改 CLI 入口不够，函数默认值也必须修。

---

## 5. 建议纳入的改动清单

### 5.1 P0：先合入并适配

| 内容 | 处理方式 |
|---|---|
| [d2d/ledger.py](https://github.com/Seanlxx256/FinAI/blob/65ff01e25c6ff70febe944274a57b37adfbdae46/d2d/ledger.py)、`tools/ca_ledger.py`、`tests/test_ledger.py`、`docs/ca-ledger-design.md` | 直接合入独立账本；之后把 `event_key`、phase 映射改成本地 11 类契约，不要保留硬编码的 4 类 completion/child 判断 |
| `tools/run_ca_agent.py` 的 LLM verifier 与本地 BUYBACK 逻辑 | 合入；保留本地 BUYBACK；同步修 4.4 模型默认值；跑本地 162 项回归 |
| 货币证据与 confidence cap（`65ff01e` 的规则） | **不要只复制远端测试**；必须移植到本地 `ca_resolution.py`、`ca_pilot.py`、`d2d/sources/ca_all_extract.py`、GT 和 evaluator |
| PIT phase 与 freeze/holdout 方法 | 采用“字段阶段 + 冻结 manifest + unseen holdout”方法；4 类旧映射作为参考，不覆盖本地 11 类 |
| `.gitignore` 的新增缓存目录 | 可合入；但远端没有忽略 `/runs`，仍需本地自行处理 0.94 GB 运行目录 |
| 必要的 `d2d/robots.py`、`d2d/sources/sec.py` 修复（IR registry 依赖） | 合入前确认与本地来源层兼容；Remote registry 工具会依赖它们 |

### 5.2 P1：需要改造后接入

1. **LLM 角色守门 / 混合路由**
   - 本地 CA engine 已经有 `ca_resolution.ca_verify_terms()` 的确定性 quote/span 校验；
   - 远端更强的是：规则值可被 LLM 解释性纠正、日期角色定义、role-consistent override guard、verdict 分类、升级路由；
   - 建议只吸收这些“守门 + verdict + 路由”模式，**不要用远端的全局 verifier 替代本地已有的确定性校验链**。

2. **IR registry**
   - 远端 46 家 JGLO registry、`ir_health.json`、`ir_review.json`、robots/Q4 探测，对本地召回缺口（非 Q4 官方 IR、ABBV 等）有直接价值；
   - 但本地 CA engine 的发行来源是 `data/security_master/us-official-origins.json`、`ca-open-origins-20261216.json` 等；
   - **应统一来源主数据**，至少不要形成两套互相不认的 issuer registry；
   - 可以把远端 builder/validator 的 provenance、robots 审计、revalidation 机制移植到本地来源表。

3. **每日 watcher**
   - `tools/ca_daily_watch.py` 的 checkpoint、incremental watermark、digest、ledger 写入值得复用；
   - 它目前 `import tools.run_ca_pit` 和 `tools.run_ca_agent`，属于旧 4 类/PIT 入口；
   - 本地应把“发现层”和“11 类 Agent”分开：
     - 发现层：ticker + as-of → SEC/Q4/IR 候选；
     - 调用层：候选（ticker + 日期）→ 本地 11 类 Agent；
   - 所以代码可以并入做参考/发现层，但**不能直接把 `run_daily_watch.sh` 当成本地 11 类生产入口**。

4. **Webapp / 导出 / 邮件 / ops**
   - `webapp/export.js`、CSV/XLSX/HTML、自动刷新和 `ca_ops_report.py` 可以直接复用；
   - 远端 webapp 的数据类型仍是 `CASH_DIVIDEND / STOCK_SPLIT / MERGER / SPIN_OFF / OTHER_CORPORATE_ACTION` 五类，本地 `ca_action_spec.py` 有 11 类；
   - 若要展示本地 engine，需要新增 mapping 和 row adapter；否则合入的只是旧流水线的 UI 改进；
   - `tools/final_regression.py` 的 80 行、36/40、19/19 等断言写死了远端快照数据，本地需要单独配置断言或改成参数化。

### 5.3 P2：暂缓 / 不进本次主干

1. **加拿大 40 条 + 25 市场 + AU/HK 试点**
   - 包括 `tools/market_registry.py`、`tools/run_canada_dividends.py`、`tools/english_market_evidence.py`、`tools/run_english_dividends.py`、`data/markets/`、Canada 相关 GT、market ledger 等；
   - 不属于当前 US 11 类 engine 范围，且增加大量来源/语言/币种分支；
   - 建议放独立分支/后续 phase，等 US Gate 稳定后再合并。

2. **大型运行快照**
   - `data/ca_ledger/snapshots`（63.04 MB）；
   - `data/market_ledger`（约 12.5 MB）；
   - 可保留 `data/ca_ledger/ledger.sqlite`、注册表、少量 freeze 记录；
   - 若没有重放需求，可以先不把这些 HTML/正文快照放入主开发分支，或放独立的 `research-data` 分支 / 对象存储。

3. **远端 webapp 的预览图片、历史报告与重复 ops 快照**
   - 可作为审计归档，但不需要进入本次代码合并的必需清单。

---

## 6. 建议的落地步骤

### 6.1 先锁存本地，不要直接 pull

```powershell
Set-Location E:\work\_UBS\combined-ca-1215

# 1) 查看当前状态（会显示很多 untracked，属正常）
git status --short --branch
git diff --stat

# 2) 只提交已跟踪修改（推荐），不要 `git add -A`
git add -u

# 3) 显式加入本地 CA 代码、测试、文档和关键数据；不要加入 runs/
git add d2d tests tools docs data

# 4) 确认没有把 .env、runs/、临时日志带入
git status --short | Select-Object -First 100
git commit -m "checkpoint: local CA engine before upstream sync"

# 5) 给备份打标签
git tag backup/ca-local-before-upstream-20261217
```

> 说明：`runs/` 约 0.95 GB，只应留在本地或放 artifact 存储；如果后续确实需要把部分 summary/evaluation 入库，用白名单方式单独加。

### 6.2 处理 Windows 换行符，避免远端冻结校验误报

本地仓库 `core.autocrlf=true`，而远端的 holdout / freeze 测试直接对工作树文件做字节级 SHA-256。已在临时预览中确认：

- Git 对象里的 `data/us-dividend-holdout-20-gt.json` SHA-256 与 freeze 中期望值一致（LF）；
- Windows 检出后的工作树文件变成 CRLF，哈希变为另一值，`test_freeze_matches_files` 失败。

合并前或合并后应立即做其中之一：

- 在仓库加 `.gitattributes`（如 `*.json text eol=lf`、`*.csv text eol=lf`、`*.sha256 text eol=lf`），重新检出相关文件；
- 或设置 `git config core.autocrlf false` 并重新 checkout 数据文件；
- 或在测试中先把待校验文件统一为 LF 再计算哈希。

这不是远端逻辑错误，而是 Windows 平台必须处理的工程细节。

### 6.3 合并远端

```powershell
git switch -c integrate/upstream-20261217
git fetch origin codex/combined-ca
git merge --no-ff origin/codex/combined-ca
```

在上述本地改动已提交的前提下，这次合并预计无冲突。若希望**不把 75 MB 快照和多市场资产带入主干**，可在 merge 后做一次单独清理提交，或改为按功能 cherry-pick；不要把“完整同步”和“控制仓库体积”混在同一次提交里。

### 6.4 合并后立即做的 P0 修改

1. `run_ca_agent` / `_worker_client` 模型回退链：加入 `CA_EVIDENCE_MODEL_ID`，默认不开 escalation；
2. `d2d/ca_resolution.py`、`d2d/ca_pilot.py`、`d2d/sources/ca_all_extract.py`：去掉盲设 USD，增加 `currency_basis`、`ex_date_basis`，同步 GT/评测；
3. 把远端 `field_phase` 方法扩展到 11 类，冻结开发集并建立 holdout；
4. 合入 ledger，但把 phase 和 event key 对到本地 11 类模型；
5. 增加并运行 P0 单元测试，修 `tests/test_no_answer_leak.py` 与本地 CA 测试的交叉引用。

### 6.5 验证门槛

至少要通过：

```powershell
$PY = "D:\still\anaconda3\python.exe"
$env:PYTHONUTF8 = "1"

& $PY -m unittest discover -s tests -p "test_ca_*.py" -q
& $PY -m unittest discover -s tests -p "test_research_*.py" -q
```

并另外验证：

- 新增模型默认值单测；
- 无证据时不产生 `currency`（或仅产生带 basis 的 derived）；
- holdout freeze 在 LF 下哈希一致；
- ledger 的追加、as-of、冲突保留、幂等；
- 若合入 webapp：`data.js` 与 `data.json` 一致、导出字段未被破坏；
- 全量回归在 Linux CI 或已适配 Windows 的环境中运行，而不是只看本地 162 项。

---

## 7. 需要业务签字 / 你拍板的 4 件事

1. **置信度枚举**：`DERIVED` 是否仍可 `HIGH`？还是按远端“derived 最高 4/5”的原则降档？这会影响历史分数和 Trading 准入，不能由工程自动决定。
2. **货币策略**：US 市场是否允许把 `$` 上下文算作 USD derived（合同口径），还是严格只认 explicit/XBRL（严格口径）？建议保留双口径；但需要确认。
3. **模型提供方**：是否继续全部用 DeepSeek，还是为 LLM verifier 接入 OpenAI 的 mini/sol？本地 `.env` 目前只配置了 DashScope/DeepSeek，直接合入会把默认模型切到 GPT。
4. **加拿大/25 市场**：是否现在就进入主干，还是等 US 11 类 Gate 稳定后再做？从当前文档看，本地明确是 US-only 阶段，建议暂缓。

---

## 8. 最终建议

- **不要把“75 个提交、812 个文件”当成全部都要立即吸收的功能**：大部分是旧流水线的迭代、验证数据和运行快照；
- **本地工作先锁存，再同步远端代码和测试**；
- **先做货币/置信度与模型默认值**，这是当前收益最大、又最容易被“代码能合”掩盖的两个问题；
- **把远端的 PIT/holdout 和 ledger 当作方法论与基础设施接收**，不要用它的 4 类映射覆盖本地 11 类契约；
- **IR registry、daily watcher、webapp/ops 作为下一批**；
- **加拿大/25 市场与大型快照放后续分支**。

这样既能吸收远端已经验证过的工程化成果，又不会把本地 11 类 CA engine 重新拉回旧的 4/5 类流水线口径。
