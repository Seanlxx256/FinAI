# 美国现金派息第一轮修复与复验

本页对应[首轮验收的六项发现](06-round-one-results.md)。复验使用本地快照、隔离数据库和已有审计批次。未调用付费模型，未代替独立审核人签署真实窗口。

| 问题 | 实际行为与复验边界 |
|---|---|
| F1 业务入口 | ticker 与规范化申报均在核验前启用严格时点和相同的风险路由。同一 AAPL 高风险输入在两个隔离日志中均进入人工复核。旧身份已有冻结时，在同库切换为供应商稳定 ID 仍须先核对身份。历史案例独立输出到 runs/case-replay，不向业务日志发布。此次没有追溯重签旧版本。 |
| F2 参考答案 | 完整窗口签核需要在纽约当地窗口最后一天结束后取得 SEC 目录，并提供目录列出的、与窗口重叠的历史分页。过早快照、缺页均无法作为完整窗口签核；补齐后可签。可以如实登记来源缺口，旧版完整窗口参考需重新签署才能评分。 |
| F3 发现评分 | 每个窗口独立记录参考答案和实际执行情况。未开始、部分完成、缺来源、未提供运行结果分别列出；仅完成发现且有合格独立签核的窗口进入评分。评分衡量找到预期公告的能力，事件条款准确性另行测量。 |
| F4 审核路由策略 | 新激活须有不同于提案样本且相互不同的正反例原件；逐一复算 SHA-256，核对快照伴随 JSON 的 URL、摘要和内容类型，并重放策略。相同字节或伪换域名均被拒绝；两份独立样本按预期匹配可激活。已有策略版本保留历史；运营方可按新门槛重新提审。 |
| F5 证券池 | 守护进程每轮重读清单。移出的证券暂停发现和研究调度，保留游标、积压、已用预算和清单变动记录。重新加入可续跑，包含暂停期间应补的日期。 |
| F6 更正范围 | 已签官方事件的单项修订登记事件范围。只有同原件、能由引文与金额唯一对应到未变更组成的申报才能豁免冻结；无法区分时进入人工复核。后到的发布任务也遵守更正记录。显式整份原件撤回冻结全部关联申报。旧冻结不会因本次升级自动解冻。 |

## 复跑与数据

从仓库根目录运行：

```sh
python3 -m unittest discover -s tests -p test_round_one_repairs.py -v
python3 -m unittest discover -s tests -v
python3 runs/module-acceptance/d0b8844/round-1/probe_scope.py
python3 cli.py us-coverage --db runs/us-monitor/reference.sqlite score \
  --batch runs/model-local/us-forward-discovery/audited/early.sqlite \
  --batch runs/model-local/us-forward-discovery/audited/late.sqlite
```

[七项针对性回归和全套结果](../../runs/module-acceptance/round-1-fixes/regression-summary.txt)；[同公告两笔派息的版本变化](../../runs/module-acceptance/round-1-fixes/scope.json)；[逐窗口评分](../../runs/module-acceptance/round-1-fixes/coverage.json)。

下一阶段先补官方目录、分页和公告快照，按固定证券池重跑；再由独立审核人签参考答案，发布已评分窗口占比、缺口分布和公告发现召回率。此次复评分的 72 个窗口均缺源且未签，召回率为空。上述修复未扩展市场或公司行动类型。
