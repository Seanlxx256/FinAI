# 股息 40 题耗时优化（第一轮，2026-12-15）

## 瓶颈定位（旧 40 题权威跑 /tmp/full40final）
- 平均 149s/题：发现阶段 avg ~118s + 构建/研究 ~31s；模型延迟仅 27s（18%）。
- 发现阶段主要是**串行网络请求**（每题 17–41 次：SEC 文档/索引 + IR 页面 + Q4 feed），每次新开 TLS（~1s 握手）；另有少量 sleep/渲染。
- 长尾：MSFT 680s（研究 agent 44 actions / 92 次模型调用 / 600s 预算）、USB 335s（发现阶段撞 300s 上限）、AXP 233s。

## 已实施
1. **SEC 文档相关性过滤**（`d2d/sources/sec.py:score_document`）：
   - 非 99 号 exhibit（EX-10 合同、EX-4 债券、EX-5 法律意见、EX-21 子公司、EX-1 承销、EX-2 并购协议、EX-3 章程、EX-31/32 认证等）直接跳过，不再浪费请求；主报告、EX-99、press/release/earnings/dividend 文档保留。
   - 例：AAPL 发现阶段 exhibit 抓取 15→5（总请求 26→15）；USB 24→17（41→34）；AXP 14→11（34→30）；MSFT 4→2（17→14）。
2. **研究 agent 预算收紧**（`tools/run_incident_tasks.py`）：
   - `--research-actions 12`（原 40）、`--research-plans 16`（原 60）、`--research-seconds 180`（原 600）；仍可用 CLI 调回原值。
   - MSFT 单测（顺序跑）：**PASS 保持**，模型调用 92→21，耗时 680s→**235s**。
3. **批处理并发**：`tools/run_incident_tasks.py --jobs N`（1–4，默认 4；≤4 以遵守 SEC 10 req/s 上限），逐 case 子进程独立目录，结果顺序保持。

## A/B 验证（6 个代表 case：ABBV×2、AAPL、AXP、MSFT、USB）
- 命令：`--jobs 4 --only ABBV,AAPL,AXP,MSFT,USB --review-candidates 1 --step-critic 1 --llm-planner 1`
- 结果：**6/6 PASS**（与旧跑一致，全部 PASS）；批处理墙钟 **509s**，旧跑同 6 题合计 ~1529s（≈3× 快）。
- 说明：今天外网延迟约为 12-13 日的 ~2×（同一 ABBV 单题顺序重跑 93s vs 旧 64s，attempts 耗时 52s vs 24s），因此并发下逐题 span 数字变大（AAPL 168→263 等），但**请求数已实质下降**、MSFT 调用/耗时大幅下降；逐题平均值需以全量顺序/低并发重跑为准。

## 后续
- 全量 40 题重跑（`/tmp/full40opt`，`--jobs 3`）进行中；完成后复核 36/40 不回退，再更新 webapp 的 149s 与该批 artifacts。
- 可选下一轮：SEC/IR 请求并发 + TLS 连接复用（预计再降单题 30–50%）、IR/Q4 与 SEC 并行。
