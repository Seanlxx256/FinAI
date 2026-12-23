> 当前实现与实测以[Daily原链路运行与验收](ca-daily-original-chain-20261222.md)为准。下文strict-v4提示与门禁是已撤回的历史实验描述，不代表当前默认单日或daily行为。

# 原完整 Agent 链路复用与 Daily 外层管理

## 架构与变更范围

单日独立搜索和daily live均调用`SharedSearchCore.search(ticker, start, cutoff, out_dir)`。核心复用原`tools/run_ca_blind_agent.py::_run_one_task`的四阶段：`blind_initial_capture → route_ca_families → investigate → build_ca_case`。不是用新SEC/RSS扫描器替代原发现能力。单日不继承事件答案；daily在外层维护水位线、重叠回扫、证据快照、事件关联、字段版本和待补队列。

核心输出：已读文档、逐字段证据绑定的候选、独立来源检查、缺字段、停止原因、请求使用量和原研究轨迹。运行时输入不含GT、预设CA类型、未来公告日期或答案URL。

| 能力 | 原链路 | 原v3 live | 当前接法 |
|---|---|---|---|
| SEC发现、正文和附件 | 有 | 有，独立实现 | 复用原采集及原研究的SEC工具 |
| 发行人入口自动核验 | 有身份/官网确认工具 | 主要依赖预配置RSS | 从SEC身份及官方确认工具发现，按CIK保存复用 |
| Q4及非Q4官方IR | 有，但Q4成功会跳过后者 | 未完整接入 | 共用模式两者都查，统一窗口 |
| Agent web研究 | 原工具已有 | 未接通完整研究循环 | 接入原investigate的web_model，最终仍回到官方正文 |
| 当前required停止口径 | 部分现金分红沿用旧行为 | 主要固定扫描 | strict profile反馈当前缺项，不用隐式ex_date提前结束 |
| 字段证据和时间门禁 | 有旧版本规则与默认值 | 有新门禁 | 原输出候选化，统一经新门禁复验 |
| 连续管理 | 依赖外部运行 | 有账本雏形 | 外层共用核心、快照、关联、版本、队列 |

## 逐项改了什么

1. 新增`d2d/ca_search_core.py`作为共用接口；live两种模式接入相同类。保留原SEC、Q4、非Q4 IR及Agent研究工具，不改变成固定RSS列表。原批量盲测入口默认兼容旧行为，新接口显式开启strict模式。
2. 共用模式下Q4成功后仍读取其他官方IR页面；Q4/IR检查实际窗口，不再只看锚点附近一天。未知公开日期不再用任务日充当日期。SEC窗口和研究窗口统一限制到截止日，禁用lookahead；目前接口支持日级截止，明确拒绝不能保证的日内截止，而不是静默降级。
3. 缺发行人入口时复用原SEC身份快照中的官网核验和原研究工具的官网发现。新增按ticker/CIK持久化已核验来源注册表；自动发现失败保留覆盖缺口，不要求人工逐一填写RSS。注册表只有来源身份，不保存事件答案。CIK变化需复核。
4. 原解析/模型输出只视为候选。共用边界重新读取SHA256绑定的原文，逐字段验证官方来源、截止时间、摘录/span、字段角色及推导规则。搜索摘要、旧默认USD/日期及空值默认NOT_DISCLOSED不能绕过门禁。strict路径暂停旧XBRL rate-only自动回填：报告期汇总和日期绑定未经新门禁验证不能直接入事件。
5. 跨文档字段分别绑定真实文档，在同一截止时间统一校验；补充公告使用最新证据文档作为观察主文档，避免因首次公告已处理而漏掉新增字段。找不到/读取失败/预算耗尽保留UNRESOLVED，只有受限、可审计的全文未披露检查可以产生文档级未披露。
6. daily仍在外层进行事件关联；每轮保存`events_as_of`历史快照。同URL不同内容有独立文档ID和`document_revision`记录；保留公开时间、首次观察时间和本轮known_at。当前不同字段值仍进入待复核，不按新文件更晚就覆盖；未扩展估计值框架。
7. 已读合格发行人URL自动进入缓存中的active-urls列表，daily重访时绕过该页的新鲜缓存。发现内容变化后再进入同一完整分类、研究、抽取链路；不能证明在历史截止前已存在的新版不会回填历史。重访预算最多50个URL/轮且与其他来源共用请求预算，超限/失败必须保留覆盖缺口。该列表不是GT提供的未来URL。
8. 新增统一停止原因`REQUIRED_COMPLETE / SEARCH_SCOPE_COMPLETED_WITH_UNRESOLVED_FIELDS / SOURCE_BLOCKED / BUDGET_EXHAUSTED / PENDING_REVIEW`。当前未实现一般化的“所有公告字段均已证明未披露”，不会仅依据模型not_disclosed输出`ANNOUNCEMENT_REVIEW_COMPLETE_WITH_UNDISCLOSED_FIELDS`。
9. 保留两部分评测：单日A/B/C/D及(A+B)/(A+B+C)，daily按事件与截止快照核验后续字段、恢复和延迟。固定文档回放独立标记，不当作live检索能力。冻结GT及历史预测不覆盖。

## 重点：模型相关变化

**模型型号、供应商、抽取返回格式不变；但研究规划行为有变化。**

- strict profile在既有规划提示后增加CURRENT REQUIRED CONTRACT、当前required字段、官方原文、时间边界、失败不等于未披露的要求。
- 现金分红在strict模式进入统一CA required研究分支；record_date不再隐式满足ex_date，单个公告/模型称未披露不再自动结束后续研究。
- 原Agent的web研究能力显式接通`web_model`，而不是仅把模型传给规划器。可能增加web搜索调用及token，仍受原SharedClient的调用/token配额和研究行动数限制。
- 字段不完整会增加原有研究循环的行动机会；没有添加新的独立模型Agent。最终字段始终通过原文证据门禁，不能因为模型认为合理而放行。
- **未声称完整复用后覆盖率必然提高**：更严格的门禁可能暴露旧隐式值，导致部分旧“成功”变为缺字段；须用同版本GT、相同预算的在线对比衡量。

## 来源覆盖和限制

原采集器的`examined`不等于窗口/翻页已完整，新接口不会自动将其升级为完整来源覆盖。缺少明确窗口与翻页完成证据时，本轮保持PARTIAL/PENDING_REVIEW，不推进相应水位线，也不输出无条件“当天没有公告”。这意味着部分旧来源适配器还需补齐明确的完成回执，才能在生产中报告COMPLETE；当前不能宣称所有官方来源都已穷尽。

请求配额计量的是应用层抓取调用（包括缓存读取尝试），不是严格的TCP请求数；底层robots、重试也有原有独立限制。重试通过原访问策略与下一轮窗口重跑实现，不绕过403/WAF。仍须为生产任务配置独立证券身份和模型凭据；发行人URL不要求人工逐家登记。

## 测试和验收顺序

1. 无网络单元/回归：Q4成功后继续IR；严格required；预算耗尽；自动入口注册与复用；旧日期不能证明新版正文；跨公告证据与历史快照。
2. 固定官方文档回放：BGSF 9/11为B、9/16独立为A，daily关联同一事件补ex_date，早期快照不变。此回放不证明自主发现后续公告。
3. 使用事件隔离的development/regression/holdout清单进行单日live小批对比；结果记录代码指纹、冻结GT指纹、模型ID、预算、费用、耗时和C类原因。
4. 单独进行daily连续live验收。不得提供未来日期、答案URL、未来摘录；记录已检查来源、失败和未完成范围。
5. 大问题修复后再跑全量210公告范围。合同未解决、未运行和歧义必须单列，不能当通过；210是原始公告数，不能假设等于210次独立搜索。

固定划分已写入`data/ca-test-splits/frozen-v1/manifest.json`：development为137事件/167公告；其中小回归为27事件/33公告；holdout为34事件/43公告；全量171事件/210公告对应207个ticker/date搜索任务。daily小集12个事件仅来自development，与holdout不交叉。任务运行清单只含ticker/date，不含GT值、CA类别或答案URL。

独立检验默认按公告记录计分；`--evaluation-unit event_day`仅用于明确选择的同事件同日合并诊断，不能暗中改变主分母。冻结版中的UNRESOLVED/BLOCKED或未定义required仍列为GT待裁决，不计入A/B/C，也不冒充D。原始210记录范围、可评、未运行和待裁决数量会同时报告。

运行示例（需合法的来源身份和模型配置）：

```powershell
python tools/run_ca_workflow.py announcement --ticker BGSF --date 2025-09-11 --policy data/ca-workflow-v3/official-policy.example.json --live --model required --out runs/shared-search/bgsf-0911
python tools/run_ca_workflow.py daily --ticker BGSF --start 2025-09-11 --end 2025-09-16 --policy data/ca-workflow-v3/official-policy.example.json --live --model required --out runs/shared-daily/bgsf
python tools/validate_ca_shared_core.py --out reports/ca-workflow-v4/shared-core-validation.json
```

历史live示例需要当时内容可得性的官方证据；当前网页内容不能无条件证明历史版本。源码审查和固定回放通过不等于完成了以上第3/4/5步。

## 本轮实际验证结果

`reports/ca-workflow-v4/shared-core-validation.json`：131项测试中130项执行通过、1项因Windows无符号链接权限（WinError 1314）跳过；无失败或错误。参考文件和其他运行SQLite隔离另有无需该权限的测试覆盖。BGSF两次独立文档回放为B/A，持续回放检出一次补充披露，早期快照保持不变。模型调用及token均为0。

当前工作区既没有完整CA_EVIDENCE_MODEL_*环境配置，也没有`.env.ca-evidence`，因此尚未执行带真实模型的live独立搜索和连续daily。此结果不能解释为原链路和新共用入口在线覆盖/准确率相同或提高；在线成本与回退对比仍待在相同预算、模型配置及日期窗口下执行。冻结GT的101个文件校验通过；本轮没有改冻结内容、覆盖历史成绩或发布网页。
