# gpt-6.1-sol 失败票实验结论（2026-12-10）

## 配置
- 模型：gpt-6.1-sol（官方价 $2/M 输入、$0.10/M 缓存、$10/M 输出）
- 对照组：同批票用 gpt-4.1-mini（$0.40/$1.60）
- 样本：14 笔失败票（AXP/BKR/BMY/DOV/ECL/LOW-08/MAR/MCD/META/SCHW/USB/VTR/WFC/YUM）

## 结果（12 笔有效；VTR/WFC/YUM 因工作区被外部删除而无效）
| 票 | sol 缺失 | mini 缺失 |
|---|---|---|
| AXP/BKR/BMY/ECL/LOW-08/SCHW/USB/META | record+pay | 相同 |
| DOV/MAR | amount+record+pay | 相同 |
| MCD | 仅 record | 相同 |
| LOW-11 | PASS（本来就 PASS）| 相同 |

**11 笔失败票全部仍失败，缺失字段与 mini 逐笔一致；无新增 PASS。**

## 判读
1. 换更强推理模型没有带来任何字段级提升
2. 原因：缺失的 record/pay 日期在 SEC 全量提交文本中不存在（穷尽审计 0/14），IR 被 WAF 拦截
3. 成本：约 5-6 倍（$2/$10 vs $0.40/$1.60），耗时相近（3-4 分钟/票）
4. 结论：**瓶颈是数据可得性，不是推理能力**；当前任务下换模型性价比为负
5. 唯一可能受推理影响的是"检索规划"（主动找 10-Q 附注/8-K exhibit/issuer 页），但本批缺失值 SEC 里没有，无从突破
