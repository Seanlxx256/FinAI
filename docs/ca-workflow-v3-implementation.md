# CA 单日检索与持续追踪：实施与验收

本次新增独立的 v3 入口，旧脚本和历史分数保留为归档。原 200 条 GT 不改写；新候选集在 `temporal-followup-01` 修订后有 203 个公告节点，8 条已完成来源审核，175 条待审核，20 条退市/停牌继续排除。运行验证仍是 BGSF 的两条文本回放；6 条已审核公告和另外两个生命周期尚未执行，不能将 GT 审核当成 agent 通过。详见 [本轮 GT 修订](ca-gt-temporal-followup-revision-01.md)。

## 1. 已实施的边界

- `tools/run_ca_workflow.py announcement`：输入 ticker、公告日及独立来源配置，每次使用空事件账本。不能继承未来公告或旧事件字段。GT 仅由独立评分器读取。
- `daily`：按日执行，SQLite 保存检查回执、逐来源水位、原始预测、字段证据、拒绝原因、公告、事件版本、待补队列和延迟发现记录。新信息生成新版本；历史轮次保持不变。
- 仅接受 HTTPS SEC 或配置登记的发行人/交易所官方域名；重定向逐跳核验。保存正文、哈希、发布日期、首次发现时间及字段原文位置。镜像、未知日期、超截止时间的证据不能入账。
- 字段原文存在还不够：数值及日期角色也必须支持输出。推导需要白名单规则和独立登记输入。目前允许的推导是已登记美国发行人的美元币种规则；不自动推算除息日。
- 未获取值默认 `UNRESOLVED`。只有已解析公告中的具体字段经过检查，才能记录公告范围的 `NOT_DISCLOSED_AT_ANNOUNCEMENT`；当前自动缺失判断仅覆盖现金股息公告的除息日。其他字段保持待核验，不批量标记未披露。
- 同一经济事件靠业务日期等锚点关联。锚点缺失、同类型多事件或字段冲突进入复核；不会只凭金额合并。自动覆盖更正及复杂多事件匹配仍需后续扩展。

## 2. 两部分评分

单日检索使用已完成来源审核的公告节点：A=全部适用 required 字段正确；B=已找全当天可得 required 字段，其余有未披露依据；C=漏检、漏字段或取错；D=暂不评。展示正确率为 `(A+B)/(A+B+C)`，同时展示待审核数量，不能把待审核样本算通过。同日同类型多个候选暂按歧义失败并标注复核，禁止根据 GT 值挑选最高分候选。

持续追踪独立展示：初始完整数、窗口末完整数、具备补齐条件事件的补齐率、后续公告发现数、补回字段数和发现延迟。同一经济事件的多条公告不增加事件分母。生命周期 GT 应补充后续官方公告、发布日期及字段增量；原公告节点保持原样。

来源、窗口、翻页及解析完成，且无预算耗尽或待处理候选时，空结果仅表示“截至截止时间，在配置监控范围内未发现新增披露”。部分完成时保留失败来源待重试。“新增公告但字段无变化”单列。空结果保留旧值和待补状态，不结案。后来发现较早公告记录延迟；是否属于漏检还要复核当时来源范围、可用性和 SLA。

## 3. 可复现命令

在仓库根目录执行（`python` 为项目可用的 Python）：

```powershell
python -B -m unittest discover -s tests -p test_ca_workflow_v3.py
python -B tools/run_ca_workflow.py announcement --ticker BGSF --date 2025-09-11 --policy data/ca-workflow-v3/official-policy.example.json --replay data/ca-workflow-v3/fixtures/manifest.json --out runs/ca-workflow-v3/example-11
python -B tools/run_ca_workflow.py announcement --ticker BGSF --date 2025-09-16 --policy data/ca-workflow-v3/official-policy.example.json --replay data/ca-workflow-v3/fixtures/manifest.json --out runs/ca-workflow-v3/example-16
python -B tools/run_ca_workflow.py daily --ticker BGSF --start 2025-09-11 --end 2025-09-16 --policy data/ca-workflow-v3/official-policy.example.json --replay data/ca-workflow-v3/fixtures/manifest.json --out runs/ca-workflow-v3/example-daily
python -B tools/evaluate_ca_workflow.py --announcement-results runs/ca-workflow-v3/example-11/result.json runs/ca-workflow-v3/example-16/result.json --daily-result runs/ca-workflow-v3/example-daily/result.json --out reports/ca-workflow-v3/latest.json
python -B webapp/build_data.py
```

相同配置重跑同一目录保持幂等。更换实现或配置时换新输出目录，避免复用旧账本掩盖变化。现有 GT 不应重新生成；初始化脚本默认拒绝覆盖，以保护后续人工审核。

真实检索使用 `--live --user-agent "项目名称 联系邮箱"` 替代 `--replay`。先独立登记 CIK、来源和发行人资料；官方 RSS 需登记域名及地址。默认 `--model off`；可以显式选 `--model required --model-env 路径` 启用现有模型适配器及预算。模型输出仍须通过相同证据校验。

## 4. 本轮验收与限制

BGSF 9/11 单独核验为 B，9/16 为 A；9/11–9/16 日频回放为一个经济事件、两个字段版本，16 日补入除息日。12–15 日空结果保留待补状态。回放的 COMPLETE 只代表固定夹具检查完成。

9/11 夹具来自已有 HTTP 200 缓存，附原收据；9/16 为官方页面完整渲染文本，明确标注 `browser_extracted_fulltext`，其哈希不是原始 HTTP 正文哈希。本次直接下载 SEC 返回 403，因此本轮没有真实联网搜索通过的结论。

Webapp 英文展示新增 Part 1/Part 2，旧 177/180 标为经过后处理、混合日期证据待审的历史成绩，不作为新逻辑的通过率。

下一步依次进行：审核队列中高风险 GT → 逐公告核验其余 175 条 → 复核待补全事件的已搜到官方线索，补到首次完整节点即停止 → 联网来源覆盖及超时/预算试跑 → 固定新基线后再调优。每批报告须给出数据版本、A/B/C/D、失败归因、编造字段、来源覆盖和补齐率变化。退市、停牌保持本轮范围之外。
