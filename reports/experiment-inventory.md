# 实验产物清单（清理前记录）
| 目录 | 大小 | 说明 |
|---|---|---|
| runs/model-local | 1.9G | 历史全量跑（多版本 v17-v22 等）|
| runs/ablation | 366M | 消融实验输出 |
| runs/hybrid | 344M | 混合来源实验 |
| runs/warm | 102M | 预热实验 |
| runs/measure | 102M | 计时测量 |
| runs/module-acceptance | 98M | 模块验收 |
| runs/train | 31M | 训练集跑 |
| runs/single | 6.5M | 单票调试 |
清理策略：删除可复跑的原始输出，保留本清单与 run 级汇总报表（reports/*.md/csv）。
