# 非股息 runner 输入修正：时点任务（ticker + 公告日）

## 修正后的任务契约（`tools/run_ca_pit.py`）
- **输入只有 ticker + 公告日**（GT 仅 `announcement_date` / `disclosure_date` 可用；缺失时用 `data/gt-announcement-overlay.json` 的公告日）。
- **时点窗口**：`[announcement - 14d, announcement + forward_days]`，默认 `forward_days=60`（与股息窗口同构）；不再给答案侧 anchor。
- **不传入 GT family**：在窗口文档中由规则信号推断事件类型 + 抽字段，再走 LLM 全局核实（4.1-mini 默认，关键日期/金额冲突升级 6.1-sol）。
- 评测同时给三档：`family_ok`、`full_pass`（全部 GT 字段）、`pit_pass`（只计公告日+窗口内可知字段）。

## 覆盖与首轮结果（forward_days=60）
- 任务：20 笔非股息；**19 可运行**（8 笔 GT 自带公告日 + 11 笔 overlay）；`EW-Autus` 缺公告日被跳过。
- `family_ok = 13/19`；`full_pass = 7/19`；`pit_pass = 9/19`
- 单题 avg **18.4s**，19 题墙钟 ~154s（4 workers），成本 **$0.254**，模型调用 26 次。
- 亮点：ANET/CRWD/TSLA/APH/GOOGL/AMZN split 全部 family 正确且 full_pass（其中 GOOGL/AMZN 的未来日期按 pit 口径计）；JNJ-Ollin MERGER；AVGO/ MSFT merger 检测正确（仅 completion 属未来字段）。

## 两个硬问题（下一步）
1. **规则 family 识别还不够稳（6/19 错）**：
   - AMZN–One Medical 被 10-Q 里的 "20-for-1 stock split" 干扰 → 判成 STOCK_SPLIT；
   - AVGO 拆股被判成 MERGER（Q4 8-K 同时提到 VMware 并购）；
   - JNJ/WDC 分拆被判成 MERGER；BURL/PLTR OTHER 被判成 MERGER。
   → 需要 **LLM family 分类**（或按 8-K item 1.01/2.01/8.01、425/S-4/10-12B 与事件标题做严格优先级），规则仅作先验。
2. **GT look-ahead（任务定义问题）**：
   - 以"公告日"为时点时，很多 GT 字段在公告当下尚未发生：拆股的 effective/record（GOOGL/AMZN/AVGO 在数月后）、并购/分拆的 completion（MSFT 633 天后、AVGO 545 天、MMM 615 天、JNJ 647 天、WDC 480 天）。
   - 因此 `full_pass` 天然偏低（7/19）；应把 PIT 基准限定为"公告时可知字段"，或明确采用 forward lookahead 窗口（如 +540/+720）并写入任务定义。

## 结论
- 原 non-div runner 的 17/20（输入含 family + 答案侧 anchor）**不是公平的时点任务结果**；改成 ticker+公告日后，首版规则发现=13/19 family、7/19 full、9/19 pit。
- 下一步：① LLM family 分类 + 8-K item 优先级；② 定义 PIT GT 字段集/窗口口径；③ 补 EW 公告日；④ 再跑 A/B 与 webapp 更新。
- 证据：`reports/non-dividend-pit-results.jsonl`、`data/gt-announcement-overlay.json`。

## 14:20 更新：LLM family 分类 + 8-K item 优先级 + PIT GT 口径

### 实现
1. **8-K item 优先级**：`ITEM_HINTS`（2.01/1.01→并购或分拆；2.02/8.01→拆股等）；family 检测先用事件类文件（8-K/425/S-4/10-12B），周期性报告只在事件文件无信号时回退；`documents_for` 现返回 `items`/`accession` 供分类使用。
2. **LLM family 分类**：`classify_family_llm()`（4.1-mini）；与规则先验冲突时升级 6.1-sol 仲裁；记录 `family_rule / family_llm / family_model / family_reason / family_quote`。
3. **PIT GT 口径**：见 `docs/ca-pit-gt-contract.md`；`PIT_FUTURE_FIELDS`：并购 completion_date、分拆 child_ticker+completion_date 属"后续确认"，不计入 pit_pass；拆股条款日期计公告时可知；另报 `late_evidence_fields`（证据全在公告日之后）与 confirmation 命中。

### 结果（19 可运行；EW 缺公告日）
| 指标 | 上一版 | 本版 |
|---|---|---|
| family 正确 | 13/19 | **17/19** |
| full PASS | 7/19 | 7/19 |
| PIT PASS（announced fields）| — | **10/17**（2 题 pit_na：AVGO/MSFT 仅有 completion）|
| 平均耗时 / 成本 | 18.4s / $0.254 | **30.4s / $0.195**（43 次调用，含分类与升级）|
- LLM 纠正了规则误判的 6 题：AZO（rule split→merger）、MMM（split→spin）、JNJ/WDC（merger→spin）、BURL/PLTR（merger→other）；AZO/WDC 触发 sol 仲裁。
- 仍错 2 题：**AMZN–One Medical**（rule+mini 均判 STOCK_SPLIT，被 10-Q 的 20-for-1 叙述干扰）、**AVGO 拆股**（rule MERGER；mini 判 OTHER，未命中 10-for-1 条款）。→ 下一步：分类器摘录改为**关键词命中片段**（split/merger/separation 句附近），而非文档前 1500 字；AVGO 拆股/AMZN 并购预计可修。
- 其他：AMD target/cash 证据来自公告后文件（late_evidence 标记）；JNJ parent 也有 late evidence；拆股/分拆 parent 大多 PIT pass；并购 target/cash 抽取仍偏弱（AMD/AZO/AMZN 0-1/2），与 early PIT 版一致，需加强 announce-time 文档选择。
