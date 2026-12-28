# 非股息 PIT（时点）GT 与任务契约

## 1. 任务输入
- **只有 ticker + 公告日**（`announcement_date` / `disclosure_date`，取首次公开披露日；GT 缺失时用 `data/gt-announcement-overlay.json` 并标注来源）。
- **不传入 family**：事件类型须由系统在窗口文档中发现（8-K item 优先级 + 规则先验 + LLM 分类）。
- 发现窗口：`[公告日 - back_days, 公告日 + forward_days]`，默认 `back=14, forward=60`（与股息发现窗口同构）。

## 2. 什么是"公告时可知字段"（PIT GT 口径）
按 family 定义字段角色，**后续确认字段不计入 PIT 分数**：

| Family | PIT 计分（公告时可知）| 后续确认（另列，不计入 pit_pass）|
|---|---|---|
| STOCK_SPLIT | `new_per_old`, `record_date`, `effective_date`, `legal_effective_date`, `market_effective_date` | —（拆股比例与日期均属公告条款；若仅见于公告后的修订文件，则记入 `late_evidence_fields`）|
| MERGER | `target`, `cash_consideration` | `completion_date` |
| SPIN_OFF | `parent_ticker` | `child_ticker`, `completion_date` |
| OTHER_CORPORATE_ACTION | `description` | — |

- `pit_pass = family 正确 且 PIT 计分字段全部命中`；`pit_expected` 为空的交易（如 GT 仅有 completion_date 的 AVGO/MSFT 并购）记为 `pit_na`，不纳入 pit_pass 分母。
- `full_pass` 仍按全部 GT 字段计（含后续确认字段），仅作参考。
- `late_evidence_fields`：PIT 字段的证据全部来自公告日之后的文件时列出（提示该字段并非公告时可知）。
- `late_disclosed_fields`：GT 字段值本身**首次披露于公告后文件**时，该字段从 PIT 计分移到 late-disclosed（仍计入 full_pass）；每条 override 必须在 `data/pit-field-roles.json` 给出首次披露证据 URL/日期。当前两例：
  - `amzn-onem-20230222` `cash_consideration`：公告 2022-07-21 新闻稿为 ~$3.9B（含净债务）；GT "$3.5B net of cash acquired" 来自 FY2024 10-K（2025-02 披露）。
  - `azo-imc-20140927` `cash_consideration`：2014-09-02 8-K 新闻稿未披露价格；GT "$75.7M net of cash" 首次见于 2014-12-18 10-Q（Note K）。
- **公告时点 IR 线索**：非股息 PIT 支持 `data/non-dividend-ir-leads.json`（仅官方发行人页，搜索结果为导航线索，需 robots+内容校验）；当前 AMZN（2022-07-21 One Medical 新闻稿）、AMD（2024-07-10 Silo AI 新闻稿）用于公告时 target/cash 抽取。Q4 feed 仍自动探测。
- 评测产物需同时报告：family 正确率、pit_pass、full_pass、confirmation 命中（completion/child ticker）、late evidence。

## 3. 已知 GT 缺口（需要补）
- AVGO–VMware、MSFT–Activision 的 GT 只有 `completion_date`（无 target/cash），PIT 下无可计分公告字段 → `pit_na`；建议补 target / consideration。
- EW–Autus 公告日已补（R12）：首个公开披露为 **2026-05-06 Q1 2026 10-Q**（`ew-20260331.htm`；完成日 2026-02-06）；SEC FTS 'Autus' 无更早 8-K/新闻稿。overlay 已写入，EW 纳入 20 题。
- 拆股日期虽按公告条款处理，但若 GT 日期实际只在数月后的修订文件中出现（而非公告/招股/新闻稿），需在 GT 中标记 `disclosed_at`；当前以 `late_evidence_fields` 暴露（AVGO effective_date、JNJ-Kenvue parent_ticker）。
- **NVDA 拆股 effective_date 口径（已用 alias 解决）**：GT 用拆股调整后交易起始日 2024-06-10；8-K 给 legal/distribution 2024-06-07 + trading split-adjusted 2024-06-10。`data/pit-field-roles.json` 的 `field_aliases: {"effective_date": "market_effective_date"}` 让 PIT/full 用 market_effective_date 对 GT effective_date；NVDA 现 PIT+full 通过。
- **EW–Autus 公告时文档**：公告日为 10-Q 披露日（2026-05-06），8-K 无该交易；PIT 在事件类文档未给出 target+cash 时回退 10-Q/10-K 的 merger 字段（target Autus、cash $35.1M、acquisition date 2026-02-06）。

## 4. 发现侧优先级
1. 8-K items：`2.01`（完成收购/处置）→ MERGER/SPIN_OFF；`1.01`（重大协议）→ MERGER/SPIN_OFF；`8.01`/`2.02` → 拆股/其他；`425`/`S-4`/`10-12B` → MERGER/SPIN_OFF。
2. 规则签名：拆股 ratio；并购 target+cash；分拆 parent+child / separation 文本。
3. LLM family 分类（4.1-mini；与规则先验冲突时升级 6.1-sol 仲裁）。
4. 忽略 10-Q/10-K 中对历史交易的常规提及（仅当事件类文件无信号时回退）。
