## 最新复测（第三轮，2026-12-22）

- 新抽样固定复测：18/18 = 100%（A8/B10/C0）。
- 固定回归：29/33 = 87.9%（A14/B15/C4）；其中2条GT待裁决，单列后29/31 = 93.5%。
- 合计原始结果47/51 = 92.2%；单列2条待裁决后47/49 = 95.9%。
- 相比上一轮：FGNX与DD从C恢复为A；已通过案例回退0条。79项相关检查通过，冻结GT101文件校验通过。
- 本轮未改模型提示、研究规划、停止条件、GT或评分；修改是常规分红无预测恢复、分拆表达识别、执行回购价格/比例规范化与阶段隔离。
- 剩余：ORI事件未检出、KLXE字段匹配、FLEX/CART GT待裁决。18条已用于调优，不是未使用holdout成绩；不属于daily测试成绩。
- [本轮完整报告](round3/README.md)及[机器可读结果](round3/result.json)。

以下保留上一轮报告，供历史对照。

---

# CA runtime 对齐进度（2026-12-22）

## 当前状态

- 已完成：对齐后的 33 条回归 `runs/r33v2`（27/33 = 81.8%）与 18 条新抽样 `runs/r18v2`（18/18 = 100%）。
- 合计 51 条 45/51 = 88.2%；剔除 2 条 GT `UNRESOLVED` 后 45/49 = 91.8%。
- 旧 200 条后处理评估覆盖的 46 条，旧 A/B 45 条、当前 A/B 45 条。
- 结果和剩余失败见 [README.md](README.md)。
- 已有的未对齐结果保留：`runs/r33v1`（25/33）、`runs/r18v1`（14/18）。
- holdout 未使用。

## 本轮已改什么

1. `d2d/ca_runtime_reextract.py`
   - 按旧离线工具的源文档排序和组合方式应用修复（不再逐文档调用后被后一份文档覆盖）。
   - 接入 `ca_regular_cash_reextract`：常规股息字段更新、DIS 两次分期拆分（保留第二个 installment 作为独立预测）。
   - 接入 `ca_prediction_repair`（M&A 空字段证据补齐）。
   - special cash 接入同日 `apply_special_cash_exdate` 和“regular + special 同句”金额消歧。
   - split 修复增加“生效日早于公告日则拒绝”的日期守卫。
   - 仍明确排除：授权比例冒充实际回购比例、用后续公告补较早公告、LARK/SITC 这类特定历史约定。
2. `d2d/sources/sec.py` + `d2d/ca_blind_router.py`
   - CA 发现允许读取同一份 SEC filing 中的通用数字 exhibit（如 `ex_646620.htm`、`ex_687213.htm`），默认其他流程行为不变。
3. `d2d/ca_source_reextract.py`
   - 同一句话同时披露 regular 与 special 股息时，若当前值是 regular 金额，则用明确的 special 金额覆盖。
4. `d2d/ca_followup_reextract.py`
   - 增加 `trade ex-dividend on <date>` 识别。
5. `tools/run_ca_blind_agent.py`
   - 改用 `repair_predictions_from_case`，接收常规股息拆分出的第二个预测。
6. 测试
   - `tests/test_ca_runtime_reextract.py`、`test_ca_source_reextract.py`、`test_ca_followup_reextract.py`、`test_core.py` 增加覆盖。

## 已验证

- 受影响的定向测试：236 项通过。
- 六个此前“旧 A/B、本次 C”的样本单独复跑均恢复通过：
  - PLSE 4/4、DIS 4/4、LEE 3/3、AREB 4/4、FIZZ 4/4、TCPC 3/3。
- 全量测试用 UTF-8 模式跑了 955 项；仍有 15 errors / 2 failures / 3 skipped，主要是 Windows 环境缺 `fcntl`/`pwd`、文件锁、macOS 证书路径等既有平台问题，不在本轮修改的 CA 修复路径上。
- 完整测试输出：`runs/full-tests-utf8.log`。

## 已完成

1. `r33v2` 已跑完：27/33 = 81.8%；剔除 2 条 `UNRESOLVED` 后 27/31 = 87.1%。
2. `r18v2` 已跑完：18/18 = 100%。
3. 已与 `r33v1`/`r18v1` 对比：PLSE、DIS、LEE、FIZZ、AREB、TCPC 六条恢复；旧 200 条覆盖的 46 条中，旧 A/B 45 条，当前 A/B 45 条。
4. 结果报告已写入 `reports/ca-runtime-alignment-20261222/README.md`。

## 仍未做

- 5 个 missed regular-cash 事件的“无 prediction”恢复尚未接入；
- 新增后续节点 ORI/FGNX/DD 仍未通过；FLEX/CART 仍为 GT 待裁决；
- LARK/SITC 的历史特定规则和 buyback 授权比例仍未接入（按当前合同不应作为一般字段逻辑）。

## 已保存的代码快照

`reports/ca-runtime-alignment-20261222/source-snapshot/` 保存了本轮修改过的源文件与测试文件，`manifest.json` 记录当时的 sha256。
