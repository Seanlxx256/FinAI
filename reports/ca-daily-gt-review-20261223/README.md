# Daily GT 证据补充（2026-12-23）

## 结论

在当前冻结基线上，新增了 6 条可从 `gap_fields_reviewed` 升级为完整 `source_reviewed` 生命周期的证据事件：

- SIGA `CA-special-cash-18`
- ORI `CA-special-cash-20`
- GNTY `CA-special-cash-06`
- COST `CA-special-cash-13`
- ETD `CA-special-cash-19`
- LQR `CA-stock-dividend-18`

这 6 条初始公告的 required 字段，以及它们后续 review02 节点已经复核的 `ex_date` 缺口，现已合并为完整生命周期字段。候选 lifecycle 中 `source_reviewed` 从 3 条增加到 **9 条**；announcement 中 source-reviewed 节点从 14 个增加到 **20 个**。

## 候选数据

- 候选公告 GT：`data/ca-announcement-groundtruth-v3.4-daily-support-01.json`
- 候选生命周期 GT：`data/ca-lifecycle-groundtruth-v1.4-daily-support-01.json`
- 复核证据：`outputs/daily-gt-review-20261223/review-evidence.json`
- 构建脚本：`tools/build_ca_daily_gt_support.py`
- 离线测试：`tests/test_ca_daily_gt_support.py`
- 原始 SEC 文档：`outputs/daily-gt-review-20261223/sources/`

候选文件标记为 `review_candidate_not_frozen`，**没有** 替换或改写 `ca-gt-freeze-20261221-v3.3`，也**没有**改变 `data/ca-gt-frozen-current.json`。主流程代码、提示、运行参数和 229 条主流程目录均未改动。

## 新增的 6 条事件

| 事件 | 初始公告 | 后续 reviewed 节点 | 业务键 | 最终 required ex_date |
|---|---|---|---|---|
| SIGA `CA-special-cash-18` | 2024-03-12 SEC 8-K/earnings release | 2024-03-13 OCC | record 2024-03-26、payment 2024-04-11 | 2024-03-25 |
| ORI `CA-special-cash-20` | 2025-12-12 SEC 8-K/PR | 2025-12-17 OCC | record 2026-01-02、payment 2026-01-14 | 2026-01-02 |
| GNTY `CA-special-cash-06` | 2025-09-17 SEC 8-K | 2025-09-18 OCC | record 2025-09-19、payment 2025-09-23 | 2025-09-19 |
| COST `CA-special-cash-13` | 2026-11-10 SEC 8-K/PR | 2026-11-11 OCC | record 2026-11-24、payment 2026-12-04 | 2026-11-24 |
| ETD `CA-special-cash-19` | 2024-07-31 SEC 8-K/PR | 2024-08-02 MIAX | record 2024-08-13、payment 2024-08-29 | 2024-08-13 |
| LQR `CA-stock-dividend-18` | 2024-02-02 SEC 8-K/PR | 2024-02-12 issuer release | record 2024-02-12 | 2024-03-04 |

全部初始源文档的 SHA256、引文和字段值在复核证据 JSON 中；`tests/test_ca_daily_gt_support.py` 会再次验证引文确实存在于保存的官方文本。

## 需要特别说明的来源

- 这 6 条初始公告都没有披露 ex_date；其中 5 条 special cash 初始公告披露了 record date / payment date，LQR 初始公告只披露 record date。对应的后续节点已被旧 review 标记为 `source_reviewed`，补的是 ex_date 字段。
- **SIGA 的 record/payment 日期**：初始 2024-03-12 earnings release 只有 `$0.60` 分红金额，没有 record/payment；旧数据实际来自 2024-05-07 的 10-Q。本次保留这两个日期，但明确标记为**后期官方文件、仅作业务键**，不能当作 2024-03-12 当天披露字段。其它 5 条的 record/payment 均直接来自初始公告。
- **LQR 的业务键**目前只有 record_date（2024-02-12）；reviewed 的初始和后续来源没有给出可复核的 payment/distribution date，本次不补造该字段。
- 所有初始 required 字段的 `ex_date` 仍保留为 `NOT_DISCLOSED_AT_ANNOUNCEMENT`，source review 通过；缺口由后续节点闭合。这是正常的两阶段生命周期，不是把后期值回填到初始节点。

## 未升级的事件

本轮只升级了最接近完成的 6 条。原先 9 条“已有 gap 闭合”的候选中还剩：

- **CSGP (`CA-merger-14`)**：初始 `stock_term` 仍需要字段合同/单位裁定；后续节点还有多项字段未复核。
- **FGNX (`CA-buyback_or_tender-02`)**：初始 buyback price/ratio 缺失，后续节点仍有 event_date 等缺口。
- **ZYME (`CA-buyback_or_tender-07`)**：buyback price/ratio 与 event_date 仍不完整。

其余 22 条 `gap_fields_reviewed` 未完成缺口闭合，22 条 `requires_adjudication` 仍需人工裁定。这些事件本次没有因为“有人工值”或“主流程能跑”而被标成完整 GT。

## 当前接入状态

- 默认 daily 评分器仍读取 v3.3，仍只对 BGSF/FF/ABIO 三条运行；这是为了不改变现有评分口径，也不触碰正在运行的主流程。
- 新 candidate 文件已具备 source_reviewed 数据，但**尚未接入当前 daily 评分器、尚未切换到 daily 默认 GT，也没有新增 daily 运行 jobs**。
- 下一步如要把这 6 条投入 daily 验证，需要做三件事：
  1. 接受候选并生成新的冻结版本；
  2. 把 daily 的 lifecycle/announcement GT 指向新版本（建议独立于主流程）；
  3. 为 6 条事件增加 daily 日期窗口和配置，然后才跑 live daily。

## 验证

- `tests/test_ca_daily_gt_support.py` + `tests.test_ca_daily_preflight`：12 项测试通过。
- 候选数据：230 个 announcement refs、56 个 lifecycle events；9 个 source_reviewed lifecycle、20 个 source-reviewed announcement nodes。
- v3.3 冻结目录未改写；默认冻结指针仍为 `ca-gt-freeze-20261221-v3.3`。
- 本次没有启动 daily live、没有调用模型、没有修改主流程代码或 229 条运行输出。
