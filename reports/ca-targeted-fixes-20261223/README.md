# CA配置对齐与分类修复验证

比较基准为第三轮r33v4+r18v4（原始47/51=92.16%），不是210条全量90%。同一51条在完整229批次仍为47/51，通过项回退0。

## 配置核对

- 相同模型deepseek-v4.1-flash、单例8次模型调用/20000 token、4动作/2规划/30秒研究、2个worker；冻结GT版本相同。
- 当前cli、计费表、pypdf依赖齐全，windows_curl传输已验证；初始抓取、研究循环、字段后处理及评分链路完整。
- 指纹不同的7个文件：run_ca_blind_agent、ca_runtime_reextract、ca_profiles、ca_blind_router、ca_resolution、ca_engine_benchmark、ca_completeness。差异主要为daily条件分支与停牌退市专用合同、预算及后处理；九类模型提示和研究核心未替换。
- 本轮未增加预算、放宽未来/无日期原文门禁、取消授权/执行隔离，未修改GT或评分规则。首次缺cli的210条尝试不作为验收成绩。

## 修复与验证

- 回购仅对execution阶段使用原文中明确的协议每股回购价，或发行人回购表明确给出的Total总计行均价；不会拿单月价格当季度均价，不自行计算缺失总均价。所有改值保留来源SHA、quote及审计。
- 56条固定原文回放42→45通过，0回退；4项新增边界检查与15项既有回归通过。回放不冒充新搜索。
- 在线复测从空缓存执行完整两类56条，每条仅一次：回购25/36→28/36；拆股17/20不变；合计45/56=80.36%。GT待裁决记录完整保留。
- 改善：[{'reference_id': 'CA-buyback_or_tender-12-later-20261105-10q', 'ticker': 'ONIT', 'date': '2026-11-05'}, {'reference_id': 'CA-buyback_or_tender-13-later-20261210', 'ticker': 'SFIX', 'date': '2026-12-10'}, {'reference_id': 'CA-buyback_or_tender-17-later-20261030', 'ticker': 'DINO', 'date': '2026-10-30'}]；通过项回退：[]。
- 模型回执：{'succeeded': 222, 'suppressed': 27, 'cache_hit': 1}；错误类型：{'none': 223, 'shared_budget_exhausted': 27}；内部研究异常0。

## 拆股日期合同冲突

NRIM原文明示法律生效日与拆股后交易日不同。统一切换为交易日虽然改善NRIM，却让YOSH、LRCX、TNFA、AEMD四条原通过案例回退，已撤回该改动。该差异不能通过ticker特判或篡改GT消除；保留原日期政策并单列待统一字段定义的样本。MFON原文与GT比例仍需复核，不注入GT比例。

## 剩余C类

- NRIM 2025-08-25：ex_date
- MFON 2025-08-05：split_ratio
- SGN 2024-11-18：ex_date
- ZYME 2025-11-18：buyback_ratio
- PRG 2026-11-02：GT待裁决 buyback_price,buyback_ratio,event_date
- CART 2026-02-26：GT待裁决 buyback_price,buyback_ratio,event_date
- RMBS 2024-05-02：GT待裁决 buyback_ratio,event_date
- MQ 2026-05-05：buyback_price
- PD 2026-08-27：buyback_price
- TW 2026-10-29：未发现事件
- OPY 2024-07-26：未发现事件

本轮仅两类定向测试，不将其与其他历史成绩合并声称229条新全量成绩。其他七类的失败明细仍保留在229条全量报告中。Webapp仍显示上一完整229批次，本轮不覆盖成混合批次。
原始在线产物：D:\Administrator\desktop\新建文件夹\ChatGPT\corporate action\outputs\ca-targeted-fixes-20261223\live56。配置逐条对比见configuration-audit.json，回放见replay-result.json，在线结果见result.json。
