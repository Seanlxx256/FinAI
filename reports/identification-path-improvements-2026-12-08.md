# CA 识别路径改进说明（基于 2026-12-08 全量 81 题复盘）

结论先说：**字段提取已经不是瓶颈（111/115 通过），瓶颈全部在"线索→可读原文"和"原文→被承认的事件"这两段。** 其中至少 10 条引用是"证据已经拿到、系统自己验证过、但没有被导出成事件"的静默丢失——这部分改动成本最低、收益最确定。

---

## 1. 现状漏斗（数字取自 `runs/ca-dividend-full-20261208-132555/summary.json` 的 `overall`）

| 段落 | 数量 | 通过率 | 说明 |
|---|---|---|---|
| 任务 | 81（完成 79） | — | LOW 两题退出码 1，崩溃点已修，见 §4 |
| 计分引用 | 80 | — | |
| 公告线索命中 located | 69 | 86.3% | 含"只找到第三方转载链接"的情形 |
| 原文可读 read | 48 | 60.0% | 69→48，丢失 21 |
| 识别出事件 found | 38 | 47.5% | 48→38，丢失 10 |
| 已知字段 | 111/115 通过 | 96.5% | 仅 4 个缺失（AVGO 记录日 2 次、HPE 派付日、JNJ 除息日） |

也就是说：**识别阶段的召回每提高 10 条，就等于字段准确率再优化一年的收益**。下面按可挽回量排序。

---

## 2. 五个断点

### P0-1 句子切分把声明句整段吞掉（静默、连 trace 都没有）

机制三处叠加：

- `textutil.py:17` 已按块级标签（`p/div/li/tr/h*`）插入换行，但 `textutil.py:25` 最后一行 `re.sub(r"\s+", " ", s)` 把所有换行折叠成单空格，块结构被抹掉；
- `ai/references.py:57` 的 `_BOUNDARIES` 只认 `[.!?]` 后接空白，导航/标签这种不带句号的文本会把整段粘成一句；
- `ai/references.py:167` 对 `len(sentence) > 720` 直接 `continue`，这一句被丢掉，而且不留任何痕迹。

已复现（缓存 sha 与运行记录一致，`e68bb1c7…`）：

| 页面 | chunk | 产出的段落 | 规则事件 | trace |
|---|---|---|---|---|
| SCHW 公告 | (0,1200) + (1501,4101) | 2 段（88 字标题、117 字日期句） | 0 | 空 |
| MA 公告 | 长句 990 字 | 1 段，不含声明句 | 0 | 空 |
| BKR 公告 | 长句 753 字 | 1 段，不含声明句 | 0 | 空 |

SCHW 的声明句（"The Board of Directors … declared a regular quarterly cash dividend of $0.32 per common share."）被并进了 935 字的导航串里，超过 720 字阈值后整句跳过。发现层用另一套逻辑（`extract.declaration_windows`）同一份字节拿到了 amount/currency/pay/record 四个字段——所以问题不在网页，在切分。

改法（两步，先做便宜的）：

1. **长句不丢**：`len(sentence) > 720` 时不再跳过，改为围绕 rate / dividend 锚点开 ≤600 字窗口，offset 仍指向原文；
2. **结构修复**：解析层保留块边界（新增 `blocks` 数组，或把 `\n` 作为段落分隔并在 `_BOUNDARIES` 中认 `\n+`），同步 bump `PARSER_VERSION`，因为证据 offset 契约会变。

### P0-2 已验证的模型识别只被降级为 issue，不进入事件

`research_resolution.py:388-395`：当 context review 返回 `kind=current` 而规则层为空时，只执行 `issues.add('model_found_event_missing_from_rules')`，`proposed_terms`（已带 quote / span / alignment）被丢弃；而评分只认 `rule_events` 与 `model_events`（`score_full_audit.py:161`）。结果是"识别成功但计分为 0"。

本批数据：22 篇 context=`grounded_proposal`/`current`，其中 13 篇规则事件为 0；**7 篇规则为 0、批处理模型也为 0，但 terms 齐全（SYK 3 篇、NEE、…）**——这些是纯粹导出问题。

改法：把 grounded current proposal 升级为一等公民事件（`origin=model_context`，字段直接取 `proposed_terms` 的 value/quote/span），与 rule 事件并列进入 `build_cases`。与规则冲突时仍保留 `rule_model_conflict` 走人工复核，但不再"有证据却不计分"。

### P0-3 两层规则提取器互不认账

- 发现层：`us_discovery.py:309-327` `_candidate` → `extract_from_document`，对 SCHW / SYK / MA / BKR 都产出 3–4 个带 quote/span 的字段；
- 批处理层：`us_batch.py:425` `rule_reference_reviews`，对同一 sha256 产出 0 个事件；
- 而批处理层是唯一能产出"被承认事件"的路径（`build_cases` 只读 `rules_by_publication_date`）。

改法：统一为一个提取器。最省事的做法是——批处理结果为 0、而发现层字段齐（amount+record+pay）、日期顺序合理时，把发现层 `field_suggestions` 作为 rule 事件的回退种子（quote/span 现成，证据链不降级）。

### P1-1 robots 状态机把瞬态故障升级为整站/整批禁用

三处叠加：

- `robots.py:176-182`：只有 401/403 判 `denied`、404/410 判 `absent`，**302、TLS EOF、RemoteDisconnected、超时全部落在 `unreachable`**；
- `net.py:396-399`：`denied / unreachable / not_a_policy` 一律 `whole_host=True` hold；`:420-421` 超时与 5xx 也整站 hold 45 秒；
- `research_agent.py:377-381`：sec.gov 只要出现"非 path-disallowed"的 robots 失败就 `sec_denied`，连带禁用 `disclosure_option` 并把 www.sec.gov 拉黑。

本批 30 次 issuer 侧失败的实际构成：

| 原因 | 次数 | 性质 |
|---|---|---|
| 401/403 | 12 | 合规，不可绕 |
| 200 + HTML（not_a_policy） | 8 | 站方无 robots 页，判"不可假定许可" |
| http_302（robots 重定向） | 4 | **确定性误判**，重定向不是不可达 |
| TLS EOF / RemoteDisconnected / 超时 | 8 | 瞬态 |
| SEC 侧同上 | 2 | 瞬态，但被升级成 `sec_denied` |

另有 **37 次 nasdaq 兜底失败**（全部 `unreachable` / connection_deadline），因为 `www.nasdaq.com` 同时承担两个角色：公告兜底（`publisher_fetcher`）与**身份证明**（`issuer_origin.EXCHANGES` 用它证明未登记来源属于发行人）。它一挂，两件事同时归零。

改法：

1. robots 抓取用专用 opener 跟随**同主机** 3xx（≤3 跳）后再分类，302 不再等于不可达；
2. 状态与决策分离：`policy_unavailable`（瞬态）→ 有限重试（2 次，1s/4s 退避），未恢复才短 hold（≤60s），且**不跨题**；只有拿到 policy 且路径被禁才做路径级判定；
3. `sec_denied` 只在"确定被禁"时成立；瞬态失败只禁当前 URL，下次动作前自动重探（15:13 的 `sec-yumc-robots-recheck` 已经证明 sec.gov 本身是可读的）；
4. 兜底多源化：身份确认首选 SEC 的 `data.sec.gov`（ticker/exchange 与申报首页；本批所有可核对的题 `sec.status` 都是 `examined`），交易所页降为可选；公告兜底至少登记两条官方路径（IR 新闻页 + SEC 8-K 附件）。

合规边界（重要）：`not_a_policy` 的站点我**不建议默认放行**——代码注释里"public visibility is not permission"是对的。这部分应改为**回退到 SEC 原文/官方存档**，而不是放宽 robots。

### P1-2 复核预算与输出契约

100 次 context review 的结果分布：`grounded_proposal` 42、`shared_budget_exhausted` 42、`invalid_or_unanchored_context` 9、`incomplete_response` 6、`tls_error` 1。也就是说**一半的复核根本没跑**，另有 15 次死在契约上。

- `research_resolution.py:113` `max_output_tokens=300`，而 JSON 里还要塞 450 字以内的 quote → 6 次被截断；
- `:122` 要求 quote 长度 10–450；`:124` 要求 `s.count(q)==1` 的**精确子串**——模型把破折号/引号/空白改写一下就整条作废（9 次）；
- 每案预算 6 calls / 48k tokens（`run_full_audit.py:93-94`），先被文档级复核吃掉，轮到高价值的 context review 时已经 `shared_budget_exhausted`。

改法：

1. 输出上限提到 700–800，或拆两步（先 `kind+passage`，再 `terms`）；
2. 锚定前做规范化（NFKC、破折号/引号折叠、空白折叠），用规范化偏移映射回原文 span；
3. 锚定失败不要整条作废，保留 `kind` 作为弱信号进人工复核队列；
4. 每案为 context review 预留固定额度（当前 `reserved_document_calls=3` 只覆盖文档复核）。

---

## 3. 低成本项（不单独排期）

- 公告题 `start=end=当日`，而 IR 归档只翻 3 页 / 5 个链接，覆盖不到就很正常；建议"找链接"允许 ±1 天，评分仍按当日。
- `us_discovery.py:330-339` 对 6-K（无 `items`）的排序没有区分度，应按标题/展品名含 dividend 优先。
- 可观测性缺口：`unresolved_rules_by_publication_date` 只在有 trace 时写，SCHW 这类**切分失败完全无痕**；`_candidate` 返回 None 的文档也没有计数。建议新增三个计数器：`paragraphs_yielded`、`declaration_anchored`、`candidate_dropped(no_distribution_content)`，并让 `assess_candidate` 的 `traces` 无条件落到 case 结果里。
- 批次对 `exit_code=1` 没有熔断：LOW 崩溃那次仍然生成了完整报告，分数被静默拖低。建议非零退出即在该题标记 `execution_failed` 并从计分中单列。

---

## 4. 建议顺序与预期（保守估算，非承诺）

- **Step 1（P0-1 长句窗口 + P0-2 事件导出 + P0-3 回退种子）**：48 条可读中预计恢复 6–8 条 → found 约 44–46（47.5%→55–57%）。改动集中在一个文件内，可当天验证。
- **Step 2（P1-1 robots 重试/回退 + 多源兜底）**：69→read 段预计 +6～10 条 → found 约 52–56（65–70%）。
- **Step 3（P1-2 预算与契约）**：再 +3～5 条，主要吃掉 `invalid_or_unanchored` 与 `incomplete_response`。

---

## 5. 回归验证清单

1. 单点复现（不需要重跑全量）：对 SCHW / MA / BKR 三个 URL 依次调用 `select_chunks → prepare_reference_input → rule_reference_reviews`，断言段落数 > 0、包含声明句、且 `diagnostics` 非空。现状是 2 / 1 / 1 个段落、trace 全部为空，可作为回归基线。
2. 题目级：`ann/pay-schw`、`ann/pay-syk`、`ann/pay-ma`、`ann-bkr`、`pay-nee`、`ann-abbv-2026-10-30`（这 8 题本批都是"读到没认对"）。
3. 指标：`located/read/found` 三段都要报，字段 111/115 不能回退；新增 `paragraphs_yielded`、`declaration_anchored` 两个计数用于监控静默丢失。
4. 合规回归：401/403 站点命中数不应因改动上升；`not_a_policy` 不应出现"被放行"的记录。

## 6. 不建议动的

- 不要为了提高分数把 `human_review_required` 改成自动通过；本次 38 条已识别结果全部带引用，门槛是对的。
- 不要放宽 robots 的 401/403 与 `not_a_policy`，也不要为了让 quote 通过而放弃"quote 必须能在原文唯一定位"——这两条是这套系统可信度的地基。P1-2 的建议是**规范化后再锚定**，不是放弃锚定。
