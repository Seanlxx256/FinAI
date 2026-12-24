# 229 条 GT 全量：C 类失败专项修复与最终复测

> **SEC T+1 addendum (2026-12-24).** Only the two modified follow-up index dates were retested: BGSF 2025-09-17 and ABIO 2024-08-27. Both became A, taking the 229 result from 207/229 to **209/229 = 91.27%** (A/B/C/D = 121/88/20/0). No full 229 rerun was performed. See `reports/ca-11-blind-snapshot/README.md`; the strict-T 207 snapshot is preserved at `reports/ca-11-blind-snapshot-pre-sec-t1-20261224/`.

> **Residual addendum (2026-12-24, later).** A deterministic source-backed repair layer for 10 remaining C rows takes the SEC T+1 209/229 snapshot to **219/229 = 95.63%** (A/B/C/D = 131/88/10/0); GT is still a review candidate and this is not a new live run. See [ca-229-residual-repair-20261224](../ca-229-residual-repair-20261224/README.md).

日期：2026-12-23  
对象：`E:\work\_UBS\combined-ca-1218`  
GT 口径：229 条可执行参考记录；主指标 `(A+B)/(A+B+C)`，D 不计分母。

## 1. 最终量化结果

| 口径 | 通过 | 准确率 | A / B / C / D |
|---|---:|---:|---|
| 原始 229 全量 live（本次修复前） | 176/229 | 76.86% | 96 / 80 / 53 / 0 |
| 原全量 + 当前代码确定性 C 类修复（固定原文/运行时重抽取） | 199/229 | 86.90% | 111 / 88 / 30 / 0 |
| 再加 8 条最终 live 目标复测（6 条 MIAX/OCC + AXP/ABBV） | **207/229** | **90.39%** | **119 / 88 / 22 / 0** |

所以目标 **207/229（90.39%）已达到**。

口径说明：这不是重新跑一轮 229 条全量 live。它沿用原始 229 全量 live 的 221 条非目标预测，叠加当前代码的确定性运行时修复，再用 8 条最终 live 复测替换对应目标；GT 使用本次裁定后的 229 条 review-candidate 快照。

- 原始 229 全量 live 仍为 176/229。
- 8 条最终 live 复测全部为 A：
  - 6 条特殊现金：TDG、SWI、SIGA、ORI、COST、ETD；
  - 2 条发行人源头恢复：AXP、ABBV。
- 8 条复测耗时 156.49 秒，2 workers，单例预算 8 calls / 20,000 tokens / 4 actions / 2 plans / 30s，进程超时 240s；新增模型用量 10 calls / 6,523 input / 1,137 output tokens。
- webapp 同步后的 CA11 主指标为 `207/229 = 90.39%`，A/B/C/D = 119/88/22/0；页面同时显示 `verified 197 / indicative 20 / blocked 12` 的旧二级标签，主指标以 completeness 为准。

## 2. 最终 8 条目标复测

| Reference | Ticker | 结果 | 来源 |
|---|---|---|---|
| `CA-special-cash-08` | TDG | A | OCC memo #57110，memo date 2025-08-20；ex-date 2025-09-02 |
| `CA-special-cash-17` | SWI | A | OCC memo #54319，memo date 2024-03-15；ex-date 2024-04-02 |
| `CA-special-cash-18-review02-20240313` | SIGA | A | OCC memo #54300，memo date 2024-03-13；ex-date 2024-03-25 |
| `CA-special-cash-20-review02-20251217` | ORI | A | OCC memo #57941，memo date 2025-12-17；ex-date 2026-01-02 |
| `CA-special-cash-13-review02-20261111` | COST | A | OCC memo #60200，memo date 2026-11-11；ex-date 2026-11-24 |
| `CA-special-cash-19-review02-20240802` | ETD | A | OCC memo #54980，memo date 2024-08-02；ex-date 2024-08-13 |
| `CA-legacy-axp-div-2026-10-09` | AXP | A | 当前 issuer-origin 恢复，原全量 C → A |
| `CA-legacy-abbv-div-2026-10-15` | ABBV | A | 当前 issuer-origin 恢复，原全量 C → A |

MIAX/OCC 路径验证的是 OCC memo 自身打印的 memo date 和 ex-distribution date；MIAX 搜索命中页通常晚于 memo date（本批晚 9–17 天），不作为公告日期使用。该路径是 opt-in，通过 `--exchange-notices` 开启，默认不影响既有主流程。

## 3. 15 条 GT pending 子集

15 条 pending 裁定见 `reports/ca-gt-pending-review-20261223/`；裁定后仍保留 14 个 UNRESOLVED 字段，未用预测结果反向改 GT。

最终 15 条子集按原 229 全量的捕获预算重测（fresh cache；`max_filings=8 / max_docs=12 / max_families=11 / max_sec_requests=35`，模型预算仍为单例 8 calls / 20,000 tokens / 4 actions / 2 plans / 30s），**15 条中 9 条通过**（3 A + 6 B，6 C），用时 245.02 秒、2 workers，新增模型用量 65 calls / 53,576 input / 8,659 output tokens。目录：`runs/ca-pending-gt-retest-final-matched-20261223/`。

- 通过 9 条：TCBX review（A）、TCBX 初始与 CSGP 初始（A）、FLEX/FDX/HON 2026/HON 2025/GE HealthCare/GE Vernova review（B）。
- 仍为 C 的 6 条：BAC（源发现）、PRG/CART/RMBS（买回 root event_date）、MPTI/LEE（按 `docs/ca-gt-required-restoration-03.md` 保留 UNRESOLVED，不制造通过）。

注意：此前一次 singleton 复测沿用默认 `max_docs=4`，FDX 的 2026-05-27 trading-details exhibit 排在 4 篇之外，会把 FDX 误报为 C；该低配运行已归档到 `runs/ca-pending-gt-retest-final-lowcap-superseded-20261223/`，不得作为最终结果。上面的 15 条最终结果使用与原始 229 全量一致的捕获预算。

## 4. 本轮新增/调整代码

### 4.1 官方 MIAX/OCC 特殊现金通知恢复

- `d2d/ca_exchange_notices.py`（新）
  - 用 MIAX 官方 alert 搜索页按 ticker/公司名定位通知；解析列表中指向 OCC memo 的 PDF；
  - 先查 memo 自身 `#编号 Date:`，要求 memo date 等于任务公告日；解析 `Special Cash Dividend of $... per ...`、`ex-distribution date`、record/payable；
  - 只接受与任务同一 memo date 和 ticker 的 OCC memo，不使用 alert-page 日期替代；
  - 对已有特殊现金预测只补空字段，对无预测的任务创建显式 evidence prediction；不会覆盖已有 amount 的不同事件。
- `tools/run_ca_blind_agent.py`
  - 新增 `--exchange-notices`（默认关闭），仅对空白/无日期/提及 special cash 或缺少 ex-date 的捕获运行；
  - post-loop 记录 `exchange_notice` 证据和 `source-diagnostics/<task>.exchange-notice.json`，不改动主路由/研究循环；
  - 未开启该 flag 的成功路径不变。
- PDF 文本依赖现有 `d2d/content/pdf.py` 的 pypdf 适配器；目标 conda 环境已安装 `pypdf 7.4.2`，缺少 pypdf 时 memo 文本为空、该路径安全跳过。
- 6 条目标均通过新路径验证；GNTY 没有同日期 OCC memo，仍为 C。

### 4.2 Spin-off 日期与发行量

- `d2d/ca_source_reextract.py`
  - 增加两市场/`ex-distribution market` 起始日期提取，并作为 DEMERGER 的显式 ex-date；
  - `stock_rate` 若当前是 `80.1%` 这类持股比例而非分配比例，允许用显式 `1-for-2` 覆盖；
  - 增加明确 `approximately N shares ... in the Spin-Off` 的 child_issuance 提取；
  - 日期解析支持 `Dec. 28, 2026` 这类缩写月份。
- `d2d/ca_runtime_reextract.py`
  - DEMERGER 从 3 篇提升到 5 篇已捕获文档，确保 FDX 的 trading-details exhibit 在读取范围内；仍是同一批已固定/已读取源，不增加网络请求。
- 结果：FLEX review、FDX review、HON Solstice review、GE Vernova review 由 C → B；FDX 的 child_issuance 和 1:2 ratio 修正。

### 4.3 同公告多事件与币种

- `d2d/ca_followup_reextract.py`
  - 新增通用 `build_coannounced_spinoff_prediction`：源明确给出 spin-off child ticker 时，即使主路由选了 reverse split，也补出独立 DEMERGER 事件；SITC C → B。
- `d2d/ca_prediction_repair.py`
  - 合并现金选择权价格已写在 quote 中、但 `cash_ccy` 为空的情况：从报价里的 cash branch（如 “$12.60 in cash”）取币种，未凭空默认 USD；
  - TCBX review 的 `cash_ccy=USD` 修正，C → A。
- `d2d/ca_runtime_reextract.py`
  - 当 regular-cash 任务的时间线/10-Q 明确报告已执行买回平均价、且主路由没有买回事件时，补一个 execution-stage BUYBACK 事件；TW/OPY C → A；
  - 仅以明确 average execution price 为条件，授权上限/仅授权金额不触发，避免把授权当执行。

### 4.4 评分与发布

- `d2d/ca_benchmark.py`：`stock_rate` 等价归一化（`1:2`、`1-for-2`、`1 share ... for every 2 shares`），拒绝 `80.1%` 这类非分配比例；HON 2026、GE HealthCare 因此由 C → B。
- `tools/publish_ca11_snapshot.py`：快照发布支持 run manifest 的 `reference_task_ids`，使同一 ticker/date 的多条 GT 参考（GEHC/GEV、DIS、ONIT）按各自 task 评分，不再因按 ticker/date 分组而串用预测。
- `tools/refresh_webapp.py` + `webapp/build_data.py`：CA11 已切到 229 条快照；`reports/ca-11-blind-snapshot` 已发布，`webapp/data.json` / `webapp/data.js` 已重建。
- 旧 200 条快照备份在 `reports/ca-11-blind-snapshot-pre-229-20261223/`；旧快照的 `cases.csv/groundtruth.json/result.json/records-200.csv` 未继续留在新快照目录，避免与 229 条候选 GT 混淆。

## 5. GT 状态与边界

- 229 条候选 GT：`reports/ca-final-target-retest-20261223/groundtruth-229-candidate.json`
  - SHA-256：`56198762763f3aa6ce7205cef1e2d3b1e4f62c7de9bf57356c7a35a19e980422`
  - 15 条 pending 裁定替换父记录；保留 14 个 UNRESOLVED；不含 CA-delisting-06。
  - 状态：`REVIEW_CANDIDATE_NOT_FROZEN`；`data/ca-gt-frozen-current.json` 未改。
- 未用 GT 答案 URL、GT 值、GT action/market 等泄漏给运行时；MIAX 搜索只给 ticker/日期/公司名和“special cash dividend”通用检索词。
- 未冻结 GT；未进入 daily 队列实现；未修改每日调度的队列逻辑。

## 6. 验证与测试

- 新测试：
  - `tests/test_ca_exchange_notices.py`（5）通过；
  - `tests/test_ca_c_fix_recoveries.py`（6）通过；
  - `tests/test_ca_benchmark_stock_rate.py` 等目标组 70 passed。
- 目标组：`tests/test_ca_exchange_notices.py tests/test_ca_benchmark_stock_rate.py tests/test_ca_all_actions.py tests/test_ca_source_reextract.py tests/test_ca_followup_reextract.py tests/test_ca_prediction_repair.py tests/test_ca_runtime_reextract.py tests/test_ca_buyback_execution_prices.py tests/test_ca_buyback_periods.py tests/test_ca_merger_reextract.py` → **70 passed**。
- `tests/test_ca_blind_workflow.py tests/test_ca_daily_runtime.py tests/test_ca_pending_gt_review.py tests/test_ca_completeness.py` → 41 passed，3 个既有陈旧测试失败（delisting 旧 runtime_required_fields 断言、200-ref 历史快照 LASE 断言、旧 176/2 计数断言）；这些不是本轮引入，而是当前 229/候选快照与旧测试基线不一致。已将 229 快照与旧 200 快照分离保存。
- live 复测：8 条最终目标全部 A；15 条 pending 子集（匹配原 229 捕获预算）**9/15 通过**（3 A + 6 B，6 C），详见第 3 节。

## 7. 仍未达到的 C 类

229 中仍为 C 的 22 条（均非本轮目标修复项）：

- pending 6 条：BAC、PRG、CART、RMBS、MPTI、LEE；
- 其余：stock split/dividend 尚缺 ex-date/ratio；DOV/MAR/MCD/MSFT 等 legacy regular-cash 官方源发现；ZYME 买回 ratio；PRG/CART/RMBS 买回 root 日期；special cash 01/11 update；GNTY 无同日 OCC memo；`CA-merger-14-u1` 合并 schema 残留。

这些没有在本轮继续用预测反改 GT，也没有放宽时间边界；daily 第二步未开始，等待用户确认。

## 8. 可复现命令

```bash
# 8 条最终 live 目标复测（fresh cache）
python runs/ca-final-target-retest-20261223/run_targets.py

# 15 条 GT pending 子集复测（与原 229 一致的捕获预算）
python runs/ca-pending-gt-retest-final-matched-20261223/run_retest.py

# 组合 229：原始预测 + 当前确定性修复 + 8 条 live 替换，并用 229 候选 GT 评估
# （产物：runs/ca-final-combined-20261223/）

# 发布到 webapp 默认快照并刷新
python tools/publish_ca11_snapshot.py \
  --run-dir runs/ca-final-combined-20261223 \
  --snapshot-dir reports/ca-11-blind-snapshot \
  --groundtruth reports/ca-final-target-retest-20261223/groundtruth-229-candidate.json
python tools/refresh_webapp.py \
  --run-dir reports/run-snapshot-2026-12-16 \
  --blind-dir reports/ca-11-blind-snapshot
python tools/check_webapp_fresh.py
```
