# FinAI CA 项目 · 7h 定时任务总结（2026-12-15 00:45–07:40）

## 1. 成绩对比（同一评测口径，含防泄漏审查）

| 指标 | 00:45 起点 | 07:40 结束 | 变化 |
|---|---|---|---|
| 股息 | 36/40 = 90% | 36/40 = 90% | 不变 |
| 非股息 ALL（规则基线）| 7/20 | 8/20 | +1（评测规范化）|
| 非股息 ALL（LLM 统一 runner）| 7/20 | **17/20 = 85%** | **+10** |
| 非股息 CLEAN（anchor=公告/披露日，n=8）| 3/8 | **5/8** | +2（且新增 12 题候选公告日待审）|
| 平均单事件耗时（全量 20）| 123.4s | 冷 13.4s / 热 3.6s | ~9× / ~34× |
| LLM 成本（20 事件）| $0.264 | $0.267 | 持平 |
| 测试 | 全绿 | 全绿（新增约 20 个单测）| — |

## 2. 逐 family 字段通过率（LLM 统一 runner，20 题）
- 并购 MERGER：target **5/5**、cash_consideration **4/4**、completion_date **6/6** → 全 100%
- 分拆 SPIN_OFF：parent_ticker **3/3**、child_ticker **3/3**、completion_date **3/3** → 全 100%
- 拆股 STOCK_SPLIT：new_per_old **8/8**、record_date **5/5**、legal_effective **1/1**、market_effective **5/5**、effective_date 4/5（仅 NVDA 口径差异）
- OTHER：description 0/2（GT 为自由文本）

## 3. 关键工程改动（按时间）
1. **评测规范化**：公司名（去 Inc./Corp./Oy、双向包含）、金额（$665M↔$665 million，2% 容差）、比例（N-for-M/ten-for-one/10:1）、拆股 GT 别名（distribution_date→effective_date、scheduled_trade_date→market_effective_date、legal_effective↔effective）
2. **防泄漏（不能背答案）**：`benchmark_anchor` 只认 announcement/disclosure；12 个答案侧 anchor 事件标 leaked 并从 CLEAN 剔除；prompt 去 event id；缓存只存 SEC 原文；`tests/test_no_answer_leak.py` 禁止抽取代码硬编码 GT ticker/公司名
3. **性能**：SEC 文档并行抓取（6 workers、~7.5 req/s 节流）、磁盘缓存、EDGAR index 页过滤、旧 submissions 文件支持（修复 2022 历史窗口为空）
4. **并购**：句子级 target/cash/completion 绑定、Item 2.01 段落优先、跨文档确认候选（`pick_merger`）、"completed/acquired on DATE" 绑定、acronym→全称（IMC）、"cash consideration" 优先于 total consideration、abbreviation-safe 断句、噪音过滤
5. **拆股**：forward/reverse 比例、"split-adjusted" 交易句→market effective、record holder 句→record date
6. **分拆**：跨文档完成日选择（`pick_spin_completion`）
7. **基准建设**：`tools/compare_ca_agent.py`（规则 vs LLM、逐字段统计）、`tools/derive_announcement_dates.py`（EDGAR 全文检索求公告日，候选）

## 4. 剩余缺口
- NVDA 拆股 effective_date：GT 用交易首日（6-10），而 TSLA/CRWD 用分配日 → GT 口径不一致，需统一约定
- OTHER ×2：GT 仅自由文本 description，需结构化或不计分
- CLEAN 基准仅 8 题：12 个事件缺 announcement_date。EDGAR FTS 已给出约 7 题候选证据（MSFT 2022-01-18、AVGO-VMware 2022-05-26、GOOGL 2022-02-01、AMZN 拆股 2022-03-09、AZO 2014-09-02、MMM 2022-07-26、JNJ 2021-11-15），AMD/EW/AMZN-One Medical/AVGO 拆股/WDC 5 题待人工确认
- 公告 anchor 下 MERGER/SPIN 需把前向窗口扩到 +540 天（完成日可能晚 1–2 年），随后重跑 clean 20 题

## 5. 后续路线（P2/P3）
- P2：task_profile 接 research_agent planner/critic 多轮 + 无进展止损（MSFT 92 次调用）；Q4 缓存/并发；股息 40 题回归确保 36/40 不回退
- P3：非股息接 Q4/IR 恢复；加拿大 20 例 GT 与 Q4 接入
- 数据/展示：紧凑 run 快照入仓（<2MB）；webapp 刷新 cache-bust；非股息行展示 LLM 指标
- 邮件：按用户指示暂停，代码保留

## 6. 提交与推送
- 本 7h 窗口新增约 20 个本地提交；本地领先 origin **28 个提交**（push 由用户执行）
- 命令：`git push origin codex/combined-ca`
