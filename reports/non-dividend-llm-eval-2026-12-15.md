# 非股息统一 LLM runner 首轮评测（2026-12-15 00:15）

## 运行设置
- 工具：`tools/run_ca_agent.py --llm`（规则 + 单次 LLM 抽取，family task profile）
- 事件：GT 非股息 20 个；17 个可运行；3 个因 GT 无 anchor 日期跳过
  （`jnj-ollin-2026`、`googl-split-20220718`、`amzn-split-20220606`）
- 模型：gpt-6.1-sol；每笔 1 次调用；输入文档最多 4 篇 × 12k 字符
- 原始结果：`reports/non-dividend-llm-results.jsonl`；对比表：`reports/non-dividend-llm-vs-rule.csv`

## 结果
| 指标 | 规则基线 | LLM 统一 runner |
|---|---|---|
| 整题 PASS（20 事件口径）| 7/20 | 7/20（17 个已跑事件中 7 个 PASS）|
| 逐字段命中 | — | **26/47 = 55.3%** |
| 模型调用 | 0 | 17 |
| tokens（in/out）| 0 | 102,203 / 3,183 |
| 估算成本 | $0 | **$0.236**（≈$0.014/事件）|
| 平均墙钟/事件 | — | 132.2s（其中 LLM 仅 ~10s，SEC 抓取为主）|

## 分 family
| Family | 规则 PASS | LLM PASS | 备注 |
|---|---|---|---|
| STOCK_SPLIT (6) | 4 | 4 | CRWD/TSLA/AVGO/APH；ANET 1/4、NVDA 1/4 未改善 |
| MERGER (8) | 2 | 2 | AVGO-VMware、MSFT-Activision PASS；AMD/EW/AMZN/AZO 0-1/3 |
| SPIN_OFF (3) | 1 | 1 | MMM 3/3 PASS；JNJ 2/3、WDC 2/3（差 completion 口径）|
| OTHER (2) | 0 | 0 | GT 为自由文本描述，无法稳定判定 |

## 本轮修掉的回归
1. 拆股未传 anchor → TSLA 从规则 4/4 掉到 2/4；修复后 TSLA 恢复 4/4，且 LLM 补齐 market_effective_date
2. 分拆未复用规则后处理（parent/child ticker 解析）→ MMM 1/3、JNJ 0/3、WDC 0/3；修复后 MMM 3/3、JNJ 2/3、WDC 2/3
3. `cost_usd` 未写入 metrics → 已补

## 为什么 LLM 还没带来净增益（P0/P1 依据）
1. **GT 口径问题**：JNJ/WDC 的 completion_date 仍按 GT 约定（法律/分配日 vs 新闻稿日）对不上；OTHER 自由文本不可判；3 个无 anchor 事件未运行
2. **文档选择**：并购条款多在 EX-99.1 / S-4 / 425，runner 只取前 4 篇按 form 排序的 12k 截断 → 证据根本没进 prompt
3. **单轮抽取**：日期角色（record/effective/market）无法通过二次读取纠错 → 需要 P2 多轮 planner/critic
4. **规则边界**：ANET/NVDA 拆股的比例/日期对不上，需 P1 具体规则修复

## 下一步（下一轮）
1. P0：补齐 3 个无 anchor 事件；统一完成日口径（法律/分配日优先）；规范化比较（金额/比例/名称）；逐字段通过率进评测
2. P1：merger 文档选择（关键词 + EX-99.1/1.01/2.01/S-4）；拆股 ANET/NVDA；spins 完成日口径

## 00:10 更新：补齐 3 个无 anchor 事件（统一 anchor 解析）
- 新增 `anchor_date()`：兼容 announcement/disclosure/completion/effective/distribution/scheduled_trade_date
- 拆分派生的 GT 别名：distribution_date→effective_date，scheduled_trade_date→market_effective_date
- 3 个事件现已运行（20/20）：
  - `jnj-ollin-2026`：target="Ollin Biosciences, Inc." vs GT "Ollin Biosciences" → **名称口径未归一**；且模型给出的现金对价/公告日疑似错误文档，需 P1 核查
  - `googl-split-20220718`：`fields={}`、仅 1.78s、359 tokens → **文档选择为空**（待查 `documents_for` 窗口/表单过滤）
  - `amzn-split-20220606`：ratio 20-for-1 ✓，但 market_effective_date 抽成 2022-06-03（GT scheduled_trade_date=2022-06-06）→ **日期角色口径**
- 当前：规则 7/20 vs LLM 7/20；逐字段待重算（见 `reports/non-dividend-llm-vs-rule.csv`）

## P0 下一步
1. evaluate 增加规范化：公司名（去 Inc./Corp./Ltd.、别名）、金额（$665M/$665 million）、比例（N-for-M）
2. 排查 GOOGL 文档为空（anchor=2022-07-15 窗口内 FORMS 是否命中）
3. 明确 JNJ-Ollin 这类 pending deal 的 GT 字段期望

## 00:58 更新：防泄漏审计 + 时间优化后评测

### 防泄漏（不能背答案）
- P0 审计发现：原 20 题中有 **12 题 GT 没有 announcement/disclosure 日期**，之前把 completion/effective/scheduled/distribution 当 anchor → 等于用答案日期去检索、属于泄漏。
- 新增 `benchmark_anchor()`：仅 `announcement_date` / `disclosure_date` 视为任务已知输入；其余日期只作 fallback 并标记 `anchor_leaked=True`，从 clean 指标中剔除。
- LLM prompt 去标识：不再包含 event id（如 `crwd-split-20260701` 本身就泄露 effective date），只给 ticker、family、任务日期与一手文档。
- 缓存只存 SEC 原始文档（按 URL），不含 GT/抽取结果。
- **Clean 指标（n=8，anchor 为公告/披露日）**：规则 3/8、LLM 3/8（CRWD/TSLA/APH）；ALL(含 12 个泄漏题) 7/20 仅作参考，不作为泛化结论。
- P0 关键待办：为 12 个泄漏事件补 GT 的 announcement_date（来源 8-K 首报日）后重评，才能得到完整泛化基准。

### 时间优化后
| 运行 | 平均单事件 | 备注 |
|---|---|---|
| 优化前 | 123.4s | 顺序抓取 |
| 优化后 · 冷缓存全量(20) | **13.4s** | 并行抓取 + 节流 |
| 优化后 · 热缓存全量(20) | **3.6s** | 磁盘缓存命中（max 13.5s） |
- 20 事件：20 次 LLM 调用、113,348/4,079 tokens、$0.2675

## 01:10 更新：P0 评测规范化（公司名/金额/比例）

- `evaluate()` 新增 `_norm_name`（去 Inc./Corp./Ltd./Oy 等后缀，前缀包含匹配）、`_norm_money`（$665M ↔ $665 million ↔ $665,000,000，2% 容差）、`_norm_ratio`（10-for-1 / ten-for-one / 10:1）
- 规则基线用新评测重跑（缓存已热）→ **8/20**（原 7/20）；LLM 统一 runner → **8/20**（jnj-ollin target "Ollin Biosciences, Inc." 归一后 PASS）
- CLEAN（anchor 仅 announcement/disclosure，n=8）：规则 **4/8**、LLM **4/8**；12 个 GT 缺任务日期的事件仍标记 `anchor_leaked=True` 剔除
- 下一步：为 12 个事件补 GT announcement_date（来源 8-K 首报日）→ 全 20 题 clean 评测；然后 P1

## 01:25 更新：修复历史事件文档为空（GOOGL）
- 根因：`data.sec.gov/submissions` 的 `filings.recent` 只含最近 ~1000 条；2022 年的 10-Q/8-K 落在 additional `submissions-*.json` 文件里 → GOOGL 窗口 0 篇。
- 修复：`documents_for` 按 filingFrom/filingTo 读取覆盖窗口的 additional submissions 文件并合并。
- 结果：`googl-split-20220718` 文档 0 → 36 篇；抽取字段：20-for-1 / effective 2022-07-15 / market_effective 2022-07-18 → GT 3/3 PASS（耗时 3.76s，热缓存）。
- 汇总：ALL 规则 8/20 vs LLM **9/20**；CLEAN（n=8，公告/披露 anchor）规则 4/8、LLM 4/8。GOOGL 仍因 GT 缺公告日（anchor=distribution_date）标为 leaked，不计入 clean。

## 01:45 更新：逐字段通过率（P0 交付物）

`tools/compare_ca_agent.py` 新增逐字段统计 → `reports/non-dividend-field-stats.csv`：

| family | field | hits | rate |
|---|---|---|---|
| STOCK_SPLIT | legal_effective_date | 0/1 | 0% |
| MERGER | cash_consideration | 0/4 | 0% |
| OTHER | description | 0/2 | 0% |
| MERGER | completion_date | 2/6 | 33% |
| SPIN_OFF | completion_date | 1/3 | 33% |
| MERGER | target | 2/5 | 40% |
| STOCK_SPLIT | market_effective_date | 3/5 | 60% |
| STOCK_SPLIT | new_per_old | 6/8 | 75% |
| STOCK_SPLIT | record_date | 4/5 | 80% |
| STOCK_SPLIT | effective_date | 4/5 | 80% |
| STOCK_SPLIT | announcement_date | 5/5 | 100% |
| SPIN_OFF | parent_ticker | 3/3 | 100% |
| SPIN_OFF | child_ticker | 3/3 | 100% |

### 结论 → P1 优先级
1. **MERGER 最弱**：cash_consideration 0/4、target 2/5、completion 2/6 → 文档选择（EX-99.1/S-4/425）+ 对价/目标锚定是 P1 第一优先
2. **拆股**：new_per_old 6/8（ANET/NVDA 失败）、ANET legal_effective 缺失；market_effective 3/5
3. **分拆**：ticker 100%，completion 1/3 → 日期口径（JNJ/WDC）
4. **OTHER**：description 0/2 → GT 需结构化

## 02:10 更新：P1 并购文档选择 + 并购失败根因（GT 对照）

### 已改
- `documents_for` 过滤 EDGAR index/header 页面（减少无效下载）
- 统一 runner：MERGER/SPIN_OFF 回看窗口 180→365 天、max_filings 8→10；LLM prompt 文档数 4→6；MERGER 文档按 deal 关键词（acquire/merger/consideration/...）排序
- 实测耗时：并购事件热缓存 12-25s/事件

### 并购 GT vs 抽取（正确 vs 错误）
| 事件 | GT target | GT cash | 抽取（修正后）| 问题 |
|---|---|---|---|---|
| amd-silo | Silo AI Oy | $665 million | Silo AI Oy ✓ / **$346 million** ✗ | 金额锚定错（抓到别的句子）|
| ew-autus | Autus Valve Technologies, Inc. | $35.1 million cash; contingent consideration | **JenaValve** ✗ / $40.0 million ✗ | 抓到另一笔收购（JenaValve）|
| amzn-onem | 1Life Healthcare, Inc. (One Medical) | ~$3.5 billion net of cash | **MGM Holdings Inc.** ✗ / $55.4B ✗ | 抓到 2022 年 MGM 交易（旧交易）|
| azo-imc | Interamerican Motor Corporation | $75.7 million, net of cash | (target 缺失) / $9.5B ✗ | 金额抓错、target 正则没命中 |
| avgo/msft | acquirer/target_ticker | — | completion ✓ | PASS |

**根因**：
1. 泄漏 anchor（completion_date）导致窗口以完成日为中心；多笔交易并存时（AMZN-MGM、EW-JenaValve）模型/规则抓到旧交易
2. 金额抽取取窗口内首个 `$X million/billion`，缺少与 target/consideration 句的绑定
3. target 正则要求公司后缀，`Interamerican Motor Corporation` 可中但 `One Medical` 别名口径不匹配（GT 写 `1Life Healthcare, Inc. (One Medical)`）
4. 评估对 target 只做 `gt in agent`，未做 `agent in gt`（`1Life Healthcare, Inc.` ⊂ GT）

### 下一轮 P1 计划
1. `_field_matches(target)` 双向包含 + token 别名
2. target/cash 绑定：在含 target 的句子 ±300 字符内找 `$X (million|billion)` 与 "consideration/equity value"，优先匹配 "completed/acquired <target>" 的 8-K 2.01
3. 交易隔离：优先完成日 ±90 天内 8-K；排除含 "previously"/"prior year" 的旧交易；同一 target 多笔时取与 completion 同期的
4. GT 缺口：12 个事件补 announcement_date（8-K 首报日）→ clean 基准扩到 20

## 02:30 更新：P1 并购句子级绑定（anchor-aware）

### 已改
- `ca_extract.merger_fields(text, anchor)`：按句子绑定 target / cash / completion；anchor 已知时优先完成日最接近 anchor 的候选；过滤噪音 target（ALL CAPS 标题、assets/liabilities/goodwill 等）
- `evaluate` target 匹配改为双向包含（`1Life Healthcare, Inc.` ⊂ `1Life Healthcare, Inc. (One Medical)`）
- 规则路径与统一 runner 都传入 anchor
- 新单测：anchor 选择正确交易、噪音 target 过滤、1Life 别名匹配

### 实测（字段级）
- 并购字段命中变化：cash 0/4 → **1/4**（AMD $665M ✓）；target 2/5 → **3/5**（AZO Interamerican ✓）；completion 2/6（未变）
- 仍失败原因（下轮继续）：
  - AMD completion 抽到 2022-02-14（旧交易句），需在最终合并时优先"完成日距 anchor 最近"的文档→字段
  - EW / AMZN / AZO 仍抓到旧交易（JC Medical / MGM / 2012 IMC）→ 需要**按 8-K 2.01（完成公告）所在文档**限定抽取范围，而不是全文档扫描
  - AMZN 目标别名 `1Life Healthcare, Inc. (One Medical)` 归一化已支持，但抽取仍需取到正确公司
- 全量不变：ALL 规则 8/20、LLM 9/20；CLEAN 4/8 = 4/8（12 个 GT 缺 announcement 的题仍被排除）

## 02:50 更新：并购两阶段合并试验（已回退）+ 诊断

- 尝试"按完成日距 anchor 最近挑文档"的两阶段合并 → **回归**（AMD 变成 Xilinx/$5.3B、AZO 变成 AutoAnything），说明当正确交易的完成句未能从抓取文档中抽到时，按距离排序反而会选中错误的旧交易。**已回退到上一版**（保留 target 3/5、cash 1/4、completion 2/6 的版本）。
- 诊断发现（AMD）：
  - 10-Q 2024-07-31 正确给出 Silo AI Oy + $665 million（无 completion_date）
  - 8-K 2024-08-19 给的是 ZT Systems 交易（规则把金额解析成 $400 billion，明显错）
  - 正确完成公告（2024-08-09）的 completion 句未被现有文档/正则捕获
- 结论：并购提升需要 **显式定位 8-K item 2.01 完成公告文档（或 EX-99.1）**，而不是在全部 30+ 文档里靠句子打分。下轮实施：解析 filing 的 item 元数据（index/headers 中的 2.01）或在 8-K 文本中匹配 "Item 2.01" 段落后再抽 target/cash/completion。

## 03:10 更新：Item 2.01 定位 + 前向窗口扩展

- MERGER/SPIN_OFF 前向窗口 30→90 天（完成确认常出现在季报 Q3 10-Q，如 AMD 的 Silo AI 完成公告在 2024-10 季报中）
- `merger_fields` 优先扫描 8-K 的 **Item 2.01** 段落（无则回退全文）；`_valid_target` 过滤噪音
- 结果：**AMD–Silo 3/3 PASS**（Silo AI Oy / $665 million / completion 2024-08-09）
- 汇总：ALL LLM PASS **9→10/20**；并购 completion 2/6→**3/6**、cash 1/4、target 3/5；CLEAN 仍 4/8 = 4/8
- 仍失败：EW（JC Medical）、AMZN（MGM）、AZO（AutoAnything/2012）→ 文档中正确交易的完成句仍未被 2.01 定位到；下轮检查这些事件的 8-K 是否含 Item 2.01 及其覆盖文档

## 03:25 更新：EW / AMZN / AZO 并购诊断

- 抓取窗口 -365..+90 后各事件文档数：EW 27、AMZN 26、AZO 32
- 正确线索其实已在文档里：
  - **AMZN**：10-Q 2023-04-28 → target `1Life Healthcare, Inc` + `$3.5 billion`（正确）；但 10-K 2023-02-03 中的 MGM 交易更早出现在文档顺序里，被 setdefault 抢先
  - **EW**：仅 10-Q 2026-05-06 出现 Autus（target ✓），但金额/完成日抽错（$128.9M / 2025-12-31）且 2026-02 的 8-K/EX-99.1 未进入文档集
  - **AZO**：8-K 2014-09-22 只有 target（Interamerican ✓），cash/completion 未抽出；10-K/10-Q 含旧交易（AutoAnything、IMC 2014-08-30 等）
- 结论（下轮实施）：
  1. **完成确认优先**：当 anchor 是完成日时，优先采用 anchor 之后（+0..+90 天）的 10-Q/8-K 中含 "completed" 的候选（AMZN 10-Q 就会覆盖 10-K 的 MGM）
  2. **8-K 附件补齐**：EW 需要抓到完成公告的 EX-99.1（当前名字过滤/排名可能漏掉）
  3. **AZO 型句子**：检查 8-K newsrelease 的现金/完成句为何未进入候选（可能句子跨行/以 "on September 22, 2014" 结尾）

## 05:50 更新：拆股前向比例与 legal_effective 别名（P1）

- 根因：`SPLIT_RX` 要求比例后紧跟 "stock split"，遇到 "four-for-one **forward** stock split" 匹配失败 → ANET/NVDA 比例缺失
- 修复：比例与 split 之间允许 `forward/reverse/stock/share` 0-2 个词
- `evaluate`: `legal_effective_date` 期望在 agent 只给 `effective_date` 时也匹配（ANET 有效）
- 复用 `merger_fields` 的同一思路：拆分派生的 GT 别名仍按原规则
- 重跑结果：
  - ANET：ratio 4-for-1 ✓ / announcement 2024-11-07 ✓ / effective(legal) 2024-12-03 ✓ / record 缺失 / market_effective 缺失 → 2/4
  - NVDA：ratio 10-for-1 ✓ / announcement 2024-05-22 ✓ / market_effective 2024-06-10 ✓ / record 2024-06-28 ✗ / effective 2024-06-06 ✗ → 3/5
  - AMZN：ratio 20-for-1 ✓ / announcement ✗ / record 2022-05-27 ✓ / effective 2022-05-27 ✓ / market 2022-06-03 ✗ → 2/4
- 拆股字段：new_per_old **8/8 = 100%**（原 6/8）；legal_effective 1/1 = 100%；market 3/5；record 4/5；effective 4/5
- 汇总：ALL LLM PASS 13/20；CLEAN 4/8 = 4/8

## 06:15 更新：分拆完成日（JNJ/WDC 转 PASS）

- 新增 `pick_spin_completion(candidates, anchor)`：收集"完成确认"候选（完成句内日期、含 completion 的公告文档 filed 日期、`spin_fields` 的 completion_date），取距 task anchor 最近者
- 统一 runner 对 SPIN_OFF 先跨文档收集候选再选完成日，避免先被错误的 filed 日期抢占
- 结果：
  - JNJ–Kenvue：parent JNJ ✓ / child KVUE ✓ / completion 2023-08-23 ✓ → **3/3 PASS**
  - WDC–SanDisk：WDC ✓ / SNDK ✓ / completion 2025-02-21 ✓ → **3/3 PASS**
  - MMM–Solventum：保持 3/3 PASS
- 分拆字段：parent_ticker 3/3、child_ticker 3/3、completion_date **3/3 = 100%**
- 汇总：ALL LLM PASS **15/20**（规则 8/20）；CLEAN 4/8 = 4/8
- 剩余失败 5 题：ANET（缺 market_effective）、NVDA（record/effective）、AMZN 拆股（market）、OTHER×2

## 06:35 更新：拆股日期角色（ANET/AMZN 转 PASS）

- `split_fields` 增加跨窗口句子扫描：
  - `split-adjusted` 交易句 → market_effective_date（取距短语最近的日期）
  - `record holder ... as of the close of market` 句 → record_date（优先于分红 record date）
- 结果：
  - ANET：4-for-1 / 2024-11-07 / legal 2024-12-03 / market 2024-12-04 → **4/4 PASS**
  - AMZN：20-for-1 / market 2022-06-06 → **2/2 PASS**
  - NVDA：record 2024-06-06 ✓、market 2024-06-10 ✓、ratio ✓、announcement ✓，仅 effective（GT 6-10 vs 抽 6-06）仍差 → 3/4
  - TSLA/CRWD/AVGO/APH/GOOGL 保持 PASS
- 拆股字段：new_per_old 8/8、record 5/5、legal 1/1、market 5/5、effective 4/5
- **ALL LLM PASS 17/20（规则 8/20）；CLEAN 5/8**；剩余失败：NVDA effective、OTHER×2

## 07:20 更新：GT 公告日推导（EDGAR 全文检索，候选待审）

- 改用 SEC EDGAR FTS（efts.sec.gov，经 base.fetch 走合规 UA/证书）+ 发行人或目标公司 8-K/425 检索；输出 `data/gt-announcement-overlay.json`（**尚未接入 benchmark_anchor，待人工审阅**）
- 候选结果：
  - 可用：MSFT–ATVI 2022-01-18（ex99.1）、AVGO–VMware 2022-05-26（ex99.1）、GOOGL 拆股 2022-02-01（8-K）、AZO–IMC 2014-09-02（8-K newsrelease）、MMM 分拆 2022-07-26（8-K）、JNJ 2021-11-15（8-K pressrelease 11-12）、AMZN–One Medical 活动命中 1Life 自身 8-K **2022-07-22**（目标公司 8-K，可作公告日证据）
  - 需修正：AVGO 拆股（FTS 只命中 2024-06-12，实际公告 2023-12-07 的 8-K 未被索引/查询命中）、AMZN 拆股（"Amazon" 查询误中其他公司）、AMD–Silo（"Silo AI" 短语 tokenization 失败）、EW–Autus（无命中）、WDC（2022-06-08 是战略评估，实际分拆公告 2023-10-30 需再确认）
- 教训：FTS 对短语/连字符 tokenization 敏感；并购公告日可用**目标公司 8-K**（如 1Life 2022-07-22）作证据；下一轮逐题用更精确查询（如 `"1Life Healthcare"`、`"ten-for-one"`/`"10-for-1"` + 发行人名）并允许目标公司 CIK。

## 10:25 更新：性能优化（准确率 A/B 无回退）+ webapp 重建 + 证据 URL 修复

### 1) 优化 1/2/3（A/B 验证：准确率不变）
- 优化内容：① 事件级并发（ThreadPool 4 workers，thread-local 请求计数）② prompt 裁剪（MERGER 5 篇×9k、其余 4 篇×8k）③ 规则完备则跳过 LLM（CORE_FIELDS：split=ratio+announcement+有效日+record/market；merger=target+cash+completion；spin=parent+child+completion）
- A/B 结果（同一 20 题、同一评测）：
  | 指标 | 优化前（基线）| 优化后 |
  |---|---|---|
  | PASS | 17/20 | **17/20**（逐事件 0 差异）|
  | 逐字段 | 52/55 | **52/55**（diffs=[]）|
  | 全量墙钟 | 243s | **~37s**（6.5×）|
  | LLM 调用 | 20 | **2**（18 题规则完备跳过）|
  | tokens in/out | 210,640 / 3,975 | **11,195 / 419** |
  | 成本 | $0.461 | **$0.027**（−94%）|
  | 平均单事件 | 4.9s | 5.2s（含证据抽取）|
- 证据：`reports/non-dividend-llm-results-clean.jsonl`（含 `evidence` 与 `sources`）

### 2) webapp 之前为何没更新
- `webapp/data.json/data.js` 是 12-14 22:11 生成的旧数据；`build_data.py` 的非股息部分仍读取 `reports/other-ca-baseline.csv`（规则版 7/20、无 LLM 指标），没有接统一 LLM runner 的新结果；夜间改进完成后没有重跑 `build_data.py`，也没有再提交 data 文件。
- 已更新 `build_data.py`：
  - 非股息改读 `reports/non-dividend-llm-results-clean.jsonl`（17/20；CLEAN 5/8；LLM 指标；`field_comparison` 规范化逐字段对比；anchor 泄漏标注）
  - summary 增加 `non_dividend`（cases/pass/clean/avg duration/calls/cost）与 combined 数字
  - 重建 `data.json`/`data.js`，刷新 `?v=` 缓存哈希；页面 KPI/表格/详情可显示两类跑批结果（hero 53/60；非股息 17/20；CLEAN 5/8）

### 3) 证据为何是"文件列表"、已修复
- 股息：`case_evidence()` 原来用 `accession` 拼 EDGAR 目录 URL（`.../data/{cik}/{acc}/`）→ 点开就是 filing 文件列表。现改为从 `research.sqlite` occurrence + snapshots 元数据解析到**具体文档 URL**（如 `.../a8-kex991q4202609262026.htm`），并用 `parse_document` + span 抽取原始句子作为 quote；Q4 候选映射到发行人新闻稿 URL（无则回退 Q4 feed）。
- 非股息：旧版来自规则 baseline 的 `sources`（全部抓取文档，含 `index-headers.html`，field=all）。新版每个字段证据来自 LLM runner 的 `evidence`：**字段 → 匹配文档 URL + 命中句**（rule/llm 标注、form/filed、match_quality），过滤 index 页；无命中字段时展示 3 篇"Examined document"。
- 重建校验：63 行（40 股息 + 20 非股息 + 3 加拿大）、目录/index 证据 URL = 0、页面无 console error；截图 `webapp/preview-non-div.png`。

## 11:10 更新：「规则完备跳过 LLM」是不是背答案？——审计与收紧

### 1) 它是什么
`CORE_FIELDS` 是 **family 级 schema**（拆股：ratio+公告日+生效日+record+market；并购：target+cash+completion；分拆：parent+child+completion），不包含 event id、ticker、GT 值或逐题规则；`tests/test_no_answer_leak.py` 禁止抽取/Agent 代码硬编码 ticker/公司名。跳过只是省调用，不改变抽取值。

### 2) 收紧：拆股改为"全角色超集"才跳过
原 `record/market` 用 OR，可能在新题（GT 同时要两个日期角色）上提前跳过 LLM；现拆股要求 5 个角色全齐才跳过。重跑：LLM 调用 2→4（ANET、APH、OTHER×2），PASS **17/20**、逐字段 **52/55** 不变；耗时 41.6s、成本 $0.052。

### 3) 三方 A/B（同一 20 题、同一评测）
| 运行 | PASS | 逐字段 | LLM 调用 | 成本 |
|---|---|---|---|---|
| 纯规则（不调 LLM）| 17/20 | 52/55 | 0 | $0 |
| 默认（规则完备跳过 LLM，收紧版）| 17/20 | 52/55 | 4 | $0.052 |
| `--force-llm` 强制全量 LLM | 17/20 | 52/55 | 20 | $0.308 |
- **`force-llm` 相对纯规则改动字段数 = 0**；三种模式逐事件无差异。→ 在这 20 题上，跳过 LLM 没有藏起任何 LLM 贡献（LLM 目前对该 dev set 无增益）。
- 证据：`reports/non-dividend-llm-results-ruleonly.jsonl`、`-clean.jsonl`（默认）、`-forcellm.jsonl`。

### 4) 真正的泛化风险（不是"背答案"，但要承认）
- 规则抽取本身是**看着这 20 题失败样例迭代修出来的**（如 acronym 还原、cash vs total、acquired 日期绑定、Item 2.01），所以 17/20 是开发集成绩；CLEAN（公告日 anchor）仅 5/8 更接近泛化底线。
- 下一步泛化验证：在未参与调参的 holdout（新 US CA 事件 / 加拿大 20 例）上对比 rule-only vs LLM，确认"跳过条件"不会漏掉 LLM 能补的字段；保留 `--force-llm` 作为审计开关与 `llm_skipped` 标记。

## 11:40 更新：架构修正 —— LLM 改为「全局核实规则结果」（可确认/纠正/补缺/标不支持）

### 为什么之前 LLM 等于没起作用（两个 bug）
1. **system prompt 用错**：`task_profiles.prompt_for()` 是 research-agent 的规划器提示（强制 `{"reason","pick"}` 菜单 JSON），而 user prompt 要的是字段 JSON → 模型返回 planner 格式，解析得到空字段被静默忽略；随后"规则完备跳过"又让多数题根本不调模型。→ 实际 LLM 一直没在抽取/核实。
2. **合并逻辑 `got.setdefault`**：只补缺、不覆盖，即使 LLM 返回了纠正值也会被丢掉；且没有核实审计记录。

### 修复
- `_verify_system(profile)`：保留 profile 的目标与一手来源政策，去掉 `EACH STEP/OUTPUT/MENU` 规划段，改为核实契约。
- `llm_verify()`：把**规则全部候选字段 + 每条证据句/URL + 一手文档**交给 LLM；要求逐字段 `confirmed | corrected | added | unsupported`，纠正/新增必须带 quote+source。
- 合并：LLM 可**覆盖**规则值（需 quote；无 quote 的差异保留规则并记录 `difference_without_quote_kept_rule`）；确认字段标 `confirmed`，纠正/新增写入 `corrections`；输出 `verification` 审计（rule_fields/confirmed/corrections/verdicts）。
- 默认每次 `--llm` 都执行核实（不再按规则完备跳过）；`--rules-only` 仅作 A/B 基线；`--force-llm` 保留兼容。

### A/B（20 事件，同一评测）
| 模式 | PASS | 逐字段 | LLM 调用 | tokens in/out | 成本 | 墙钟 |
|---|---|---|---|---|---|---|
| 规则-only（`--rules-only`）| 17/20 | 52/55 | 0 | 0 | $0 | ~30s |
| LLM 全局核实（默认）| **17/20** | **52/55** | **20** | 144,227 / 18,349 | $0.472 | 130s（4 workers）|
- 无回退（PASS/字段相同）；核实记录：**confirmed 44 次、corrections/additions 12 条**。
- 校正示例：AMD target `Silo AI On August` → `Silo AI Oy (Silo AI)`；MSFT cash `$111.6 billion` → `$95.00 per share in cash`；NVDA effective `2024-06-06` → `2024-06-07`（GT 6-10 仍差，属 GT 口径）；ANET/AVGO legal_effective、AMD/AMZN/AZO/MSFT/JNJ-Ollin/BURL announcement_date、BURL description 由 LLM 补齐（其中 BURL description 与 GT 表述不同仍 FAIL，但字段已非空）。
- 证据：`reports/non-dividend-llm-results-verify.jsonl`、`-ruleonly.jsonl`；webapp 已按核实版重建（20 calls、$0.47、avg 21.9s/事件；证据 extractor 标 `rule+llm_confirmed` / `llm_verified`）。

## 11:45 更新：4.1-mini 优化（角色定义 + 覆盖护栏）→ 与 sol 持平

- 在 `_verify_system` 中增加严格的 DATE-ROLE 定义（announcement/record/effective/legal/market/completion 各角色语义；"announced today the completion" 属于公告日而非 completion_date）+ OVERRIDE DISCIPLINE（宁保留规则值不乱改）。
- 新增 `_role_quote_ok` 覆盖护栏：日期类字段的 LLM 覆盖必须 quote 与字段角色一致；completion_date 的"announced…completion"类句子若无显式 completed on / distribution date 证据则阻止覆盖并记 `override_blocked_role_mismatch`。
- 实测（20 事件，同 prompt/评测）：
  | 配置 | PASS | 字段 | 成本 | 墙钟 | avg | confirmed/corrections |
  |---|---|---|---|---|---|---|
  | sol + guard | 17/20 | 52/55 | $0.481 | 130s | 22.2s | 46 / 15 |
  | **mini + guard** | **17/20** | **52/55** | **$0.075** | **70s** | **11.6s** | 61 / 23（护栏拦下 WDC completion 1 次）|
- 无护栏时 mini 为 16/20（WDC completion 被改成 2-24）；护栏后 WDC 保持 2025-02-21，与 sol 持平。
- 证据：`reports/non-dividend-llm-results-mini-verify.jsonl`、`-verify.jsonl`。
- 注意：mini 仍会多改一些**非计分字段**（announcement/legal_effective 等，个别与 GT 不符），需在 CLEAN/holdout 上复核；当前 dev 20 题 PASS/字段与 sol 持平、成本约 1/6.4、耗时约 1/2。

## 12:00 更新：混合路由（4.1-mini 默认 + 6.1-sol 冲突升级）+ webapp 模型列

### 路由策略（`tools/run_ca_agent.py`）
- 默认：`--verify-model gpt-4.1-mini` 对规则全部字段做核验；`--escalate-model gpt-6.1-sol`。
- 升级条件（任一）：主模型想**覆盖**关键字段（announcement/record/effective/legal_effective/market_effective/completion/cash_consideration/new_per_old）的规则值；或把关键字段标 unsupported；或主模型没返回任何字段。
- 升级时由 sol 对同一输入重做核验，最终采用 sol 结果，记录两者用量与 `escalation_reason`；可 `--no-escalate` 关闭升级，`--rules-only` 纯规则基线。
- 计价按 `data/model-prices.json` 分模型计算（mini $0.40/$1.60，sol $2/$10）。

### A/B（20 事件）
| 配置 | PASS | 字段 | 调用 | 成本 | 墙钟 | 升级 |
|---|---|---|---|---|---|---|
| sol+guard | 17/20 | 52/55 | 20 | $0.481 | 130s | — |
| mini+guard | 17/20 | 52/55 | 20 | $0.075 | 70s | — |
| **hybrid（mini→sol）** | **17/20** | **52/55** | **24**（20 mini + 4 sol）| **$0.186** | **95s** | 4/20 |

升级的 4 笔：NVDA（effective 06-06→06-07）、WDC（completion 02-21→02-23）、AVGO–VMware（cash 改 per-share）、MSFT–ATVI（cash 改 per-share）；WDC 经 sol 复核后保留 2025-02-21 → PASS 不掉。成本约 sol 的 39%、耗时约 73%；相比纯 mini 多花 $0.11 换关键日期/金额的二次把关。

### webapp
- 主表新增 **Model** 列：`4.1-mini` / `6.1-sol` / `4.1-mini → 6.1-sol` / `rules-only`（股息行读 `protocol.json.live_model_id`；加拿大/无模型行 rules-only）。
- 详情页新增 **Model(s) used**（每模型 calls、tokens in/out、成本）与 **Escalated to stronger model: <reason>**；KPI 非股息卡显示 "4.1-mini default + 6.1-sol escalation on 4/20"；CSV 增加 Model 列。
- 截图：`webapp/preview-hybrid-model.png`；证据：`reports/non-dividend-llm-results-hybrid.jsonl`。
