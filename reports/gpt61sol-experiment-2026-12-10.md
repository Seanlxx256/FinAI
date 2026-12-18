# gpt-6.1-sol 失败票实验结论（2026-12-10）

## 配置
- 模型：gpt-6.1-sol（官方价 $2/M 输入、$0.10/M 缓存、$10/M 输出）
- 对照：gpt-4.1-mini（$0.40/$1.60）
- 样本：14 笔失败票

## 结果（12 笔有效，VTR/WFC/YUM 因工作区被外部删除而中断）
- AXP/BKR/BMY/ECL/LOW-08/META/SCHW/USB：缺 record+pay（与 mini 相同）
- DOV/MAR：缺 amount+record+pay（相同）
- MCD：仅缺 record（相同）
- LOW-11：PASS（本来就 PASS）
- **无任何新增 PASS，缺失字段与 mini 逐笔一致**

## 结论
1. 换更强推理模型没有带来字段级提升
2. 瓶颈是数据可得性（record 日期 SEC 穷尽审计 0/14；IR 被 WAF 拦），不是推理
3. 成本约 5-6 倍、耗时相近 → 当前任务下换模型性价比为负
4. 唯一可能受推理影响的是检索规划，但本批缺失值 SEC 中不存在，无从突破
