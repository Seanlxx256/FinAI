# 非股息 PIT R13：20 题组合结果 PIT 18/18、full 12/20、family 20/20（2026-12-16）

## 为什么是"组合结果"
- 04:35–04:55 LLM provider 对 `gpt-4.1-mini` 与 `gpt-6.1-sol` 持续返回 **HTTP 429**，无法完成干净的全量重跑。
- 因此采用**可审计组合**（`tools/compose_pit_results.py`，manifest `reports/non-dividend-pit-composed-manifest.json`）：
  - **base**：R11 全量 19 题（LLM 可用时完成，`/tmp/pit_r11c.jsonl`；family 19/19、PIT 16/17、full 10/19）；
  - **override**：**EW–Autus** 单题（`reports` 目标运行；规则可判：family_rule MERGER、fields 全部规则；target Autus、cash $35.1M、completion 2026-02-06；PIT+full PASS）；
  - **rescore**：**NVDA** 用当前 `evaluate_pit` + `field_aliases`（effective_date→market_effective_date）重评：PIT+full PASS。
- 每行/ manifest 记录 composition 来源；未修改 R11 中 LLM 决策行。R13/R14 若配额恢复将用 `tools/run_ca_pit.py` 重跑并替换组合结果；否则最终报告保留此 provenance。

## 结果（20 runnable；forward=60d）
| 指标 | R11（19 题） | R13 组合（20 题） |
|---|---|---|
| family_ok | 19/19 | **20/20** |
| PIT pass / 可计分 | 16/17 | **18/18** |
| full pass | 10/19 | **12/20** |
| CLEAN（GT 自带公告日） | 7/8 | **8/8** |
| overlay 公告日 | 11/19 | 12/20 |
| pit_na（仅 completion） | 2 | 2（AVGO–VMware、MSFT–Activision）|

- 新增：EW（20 题）PIT+full 通过；NVDA 通过 alias 达成 PIT+full；AMZN/AZO cash 仍为 late-disclosed（移出 PIT、full 不计）。
- 剩余 full 未过：AMZN cash $3.9B（GT $3.5B late）、AZO cash（late）、AMD/AMZN/AZO completion（公告后）、MMM/JNJ/WDC child/completion（详见 R11）。
- Webapp：**80 行**（US 60 + CA 20）；overall **67/80** = 股息 36/40 + 非股息 full 12/20（PIT 18/18）+ 加拿大 19/19；非股息 verified 12 / indicative 8。
- 快照：`reports/run-snapshot-2026-12-16/` 更新（含组合 PIT 结果 + manifest）。
