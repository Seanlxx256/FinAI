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
