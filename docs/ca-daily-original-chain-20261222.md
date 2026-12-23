# Daily原链路运行与验收

当前实现复用原完整搜索链路，在外层管理增量窗口、文档版本、事件关联和字段历史；模型、提示及单日默认输出不变。

Daily默认可运行，不需要启用已经撤回的strict-v4提示实验。`--experimental-v4`仍是独立公告实验门禁选项，不应当用来证明生产daily已经通过。

运行小集（配置不含GT答案，凭据文件只读，不复制）：

```powershell
python tools/run_ca_daily_small.py --run-name daily-my-check --model-env ../combined-ca-1215/.env.ca-evidence
python tools/evaluate_ca_daily_small.py --run-name daily-my-check --out reports/daily-my-check
```

小集运行器按runtime-settings配置使用Windows原生TLS、同一模型，单检查8次模型调用/20000 token、4次研究行动/2次规划/30秒研究预算。日间字段只能通过账本累计，独立公告不会继承答案。

单证券持续运行示例：

```powershell
$env:CA_EVIDENCE_MODEL_TRANSPORT='windows_curl'
python tools/run_ca_workflow.py daily --ticker BGSF --start 2025-09-11 --end 2025-09-16 --policy config/ca-daily-small-v1/policy.json --live --model required --model-env ../combined-ca-1215/.env.ca-evidence --max-model-calls 8 --max-model-tokens 20000 --max-research-actions 4 --max-research-plans 2 --max-research-seconds 30 --out runs/my-bgsf-daily
```

保持其余配置、起始日和输出目录不变，可以将end向后延长；已有轮次从检查点恢复，新轮次正常调用原链路。修改实现、来源政策、模型或传输配置需要新目录；不要覆盖旧成绩。

来源覆盖不完整时只记录已检查范围内未发现，不关闭缺字段事件。正文抓取或模型失败单列；记录完整性不等于已穷尽所有公告。

当前小集与限制见[实际测试报告](../reports/ca-daily-live-20261222/final/README.md)。此设计替代旧共用架构文档中strict提示、清空旧字段及默认隔离daily的历史描述。停牌、退市与完整估计值框架本轮未扩展。
