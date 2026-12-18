# CoT / 决策链对比：gpt-4.1-mini vs gpt-6.1-sol（2026-12-10）

## 实验
- 样本：MCD、SCHW、MAR、AXP（4 笔典型失败票）
- 两组各跑同一管线（agent + review-candidates + step-critic + llm-planner）
- CoT 来源：`model-budget.sqlite` 的 `reservation.result`（保存了每次模型调用的完整响应：
  planner 提议、review/critic 判定与引用文本）+ `research.sqlite` 的 model 表（tokens/耗时）

## 量化对比
| 指标 | mini | sol | 变化 |
|---|---|---|---|
| 模型调用次数（4 票合计） | 22 | 22 | 相同 |
| 输入 token | 13,833 | 13,784 | 基本相同（同 prompt/选项）|
| 输出 token | 1,293 | 1,375 | +6%（sol 解释更长）|
| 平均延迟 | 2,931 ms | 4,143 ms | **+41%** |
| 错误数 | 0 | 0 | — |
| PASS | 0/4 | 0/4 | 相同 |

逐票调用数完全相同：AXP 8、MCD 5、SCHW 5、MAR 3。
典型单步差异：AXP 第 1 步 mini 2,452ms/12 tok vs sol 4,860ms/15 tok；
MCD 第 1 步 23→56 tok；MCD 第 5 步 45→106 tok（sol 写更长的理由）。

## CoT 内容对比（关键差异）
### SCHW（critic 反馈质量，sol 略好）
- mini 第 2 步：指出官方 IR 存档重定向导致旧 archive URL 失效（verdict=correct）
- mini 第 3 步：sitemap 不存在（on_track）
- sol 第 2 步：同样判 sitemap 失败，但给出更具体的下一步"用 search_archive 查重定向后的 newsroom"
- sol 第 3 步：明确纠正"Media Contacts 不是股息公告存档"
- **结果相同**：两者都没找到 record/pay（SEC 无此数据）

### AXP（两者都被风险因素段落误导）
- mini 引 "changes affecting the Company's plans regarding return of capital"（unclear）
- sol 引 "materially affect capital or liquidity requirements or limit the ability to return capital
  to shareholders or pay dividends"（unclear）
- 两者最后都落到同一段历史股息表（0.95/2.85/2.46），没有找到 record/pay（SEC 无）

### MCD（同样识别 1.93 与 payable Dec 15）
- mini：`kind=current` 引用 "payable on December 15, 2026"
- sol：引用同一句，但标为 `historical`
- 两者最终候选一致（amount+pay 有，record 无）

### MAR（都识别 0.73，都没拿到 record/pay）
- mini 第 2 步误判为 other_security（回购段）；sol 第 2 步为 shareholder-return 历史段
- 第 3 步两者都从 "Dividends ($0.73 per share)" 拿到金额

## 结论
1. **推理层确有差异**：sol 输出更长、critic 建议更具体（SCHW 的下一步指引更可执行）、延迟 +41%。
2. **但对结果无影响**：两模型每一步看到的 prompt/选项完全相同（输入 token 几乎一致），
   决策都收敛到同一批证据，**没有任何一步是 sol 找到了 mini 没找到的文档或字段**。
3. 数据层瓶颈未变：4 笔缺的都是 SEC 中不存在的 record/pay 日期（穷尽审计 0/14）。
4. 因此"换模型没帮助"的结论在 CoT/决策层也成立；提升空间在**检索/文档选择规则**与**数据来源**，不在模型推理。

## 局限
- 保存的是模型响应（提议/判定/引用），不是隐藏推理 token 全文；但决策与证据选择均已可见。
