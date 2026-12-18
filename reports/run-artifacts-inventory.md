# runs 产物清单（删除前提炼）
| 目录 | 大小 |
|---|---|
| /Users/slxx256/Desktop/QIS/runs/ablation.json | 4.0K |
| /Users/slxx256/Desktop/QIS/runs/consistency.json | 4.0K |
| /Users/slxx256/Desktop/QIS/runs/sentinel-check.json | 4.0K |
| /Users/slxx256/Desktop/QIS/runs/warm.log | 4.0K |
| /Users/slxx256/Desktop/QIS/runs/warm2.log | 4.0K |
| /Users/slxx256/Desktop/QIS/runs/warm3.log | 4.0K |
| /Users/slxx256/Desktop/QIS/runs/warm4.log | 4.0K |
| /Users/slxx256/Desktop/QIS/runs/robots.json | 8.0K |
| /Users/slxx256/Desktop/QIS/runs/freeze-v3.1.json | 12K |
| /Users/slxx256/Desktop/QIS/runs/freeze-v3.2.json | 12K |
| /Users/slxx256/Desktop/QIS/runs/freeze-v3.3.json | 12K |
| /Users/slxx256/Desktop/QIS/runs/corroboration | 16K |
| /Users/slxx256/Desktop/QIS/runs/review_queue.csv | 16K |
| /Users/slxx256/Desktop/QIS/runs/report.md | 36K |
| /Users/slxx256/Desktop/QIS/runs/comparison.json | 144K |
| /Users/slxx256/Desktop/QIS/runs/traces | 144K |
| /Users/slxx256/Desktop/QIS/runs/review_dossier.md | 180K |
| /Users/slxx256/Desktop/QIS/runs/single | 6.5M |
| /Users/slxx256/Desktop/QIS/runs/train | 31M |
| /Users/slxx256/Desktop/QIS/runs/module-acceptance | 98M |
| /Users/slxx256/Desktop/QIS/runs/measure | 102M |
| /Users/slxx256/Desktop/QIS/runs/warm | 102M |
| /Users/slxx256/Desktop/QIS/runs/hybrid | 344M |
| /Users/slxx256/Desktop/QIS/runs/ablation | 366M |
| /Users/slxx256/Desktop/QIS/runs/model-local | 6.2G |

## runs/model-local 历史产物（删除前清单）
| 条目 | 大小 | 类型 |
|---|---|---|
| research50-paired-corpus | 322M | dir |
| jglo-dividend-46-report-check | 267M | dir |
| prerun-repair-final-46 | 254M | dir |
| prerun-repair-checked-46 | 254M | dir |
| prerun-repair-audited-46 | 254M | dir |
| prerun-repair-46-replay | 254M | dir |
| preflight-readiness-46-final | 254M | dir |
| gap-feedback-46-rules | 254M | dir |
| research50-ticker-replay | 253M | dir |
| research50-reference-fix-rules | 253M | dir |
| research50-reference-fix-final | 253M | dir |
| preflight-readiness-46-offline | 253M | dir |
| evidence-binding-46 | 253M | dir |
| combined-ca | 227M | dir |
| us-hour-20261203 | 226M | dir |
| research50-supplement-agent | 202M | dir |
| research50-paired-rules | 185M | dir |
| research50-paired-agent | 184M | dir |
| benchmark-sol-20261203T084931Z | 179M | dir |
| benchmark-qwen-fixed | 179M | dir |
| research50-agent-live | 147M | dir |
| jglo-us-46 | 146M | dir |
| us-batch-20261201 | 145M | dir |
| research50-supplement-rules-fixed | 111M | dir |
| research50-base | 111M | dir |
| jglo-independent-cold-v1 | 111M | dir |
| jglo-dividend-46-20261203T102447Z | 100M | dir |
| research50-supplement-input | 74M | dir |
| jglo-paired-repair-v2 | 63M | dir |
| jglo-paired-repair-v1 | 63M | dir |

## 清理结果（2026-12-10 18:45）
- `/Users/slxx256/Desktop/QIS/runs/` 历史产物（约 6.2G）已删除，仅保留本项目 `combined-ca` 与成本账本
- `/tmp` 下全部实验输出（final40/final40b/final40c/sec-cache/sec-diag-cache/fails45/run35/speed5/sol14/batch6 等约 6G）已删除
- 磁盘可用空间：2.6G → **9.0G**
- 刻意保留：`data/snapshots`（205M，证据快照/回放用）、`data/ledger/llm-usage.sqlite`（成本账）、全部源码/测试/报告
