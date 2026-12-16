# 美股 20 只未见发行人 · 无 IR 注册表 · rules-only holdout（2026-12-16）

> 目的：回答“如果这个 agent 真的从没见过这个股票 / 没有预置注册表，还能不能保持 90% 和这么快？”
> 做法：冻结当前规则（HEAD `34d714300`），新建 20 只 **JGLO-46 之外、此前所有 watchlist/开发文件均未出现** 的美股股息发行人，**不提供任何 IR home / Q4 feed / IR lead**（仅有通用 EDGAR CIK 主数据），rules-only 跑同一 core6 任务。
> 结果一句话：**announcement / amount / currency 20/20 全对；record / pay / ex-date 只有 5/20；core6 通过 5/20 = 25%**。而且跑得很快（~2 分钟墙钟），**快是因为没去 IR、只读 SEC**，不是泛化好。

## 0. 结论
| 指标 | 40 题基准（JGLO-46，有 IR 注册表） | **20 题 holdout（未见发行人，无注册表）** |
|---|---|---|
| core6 通过 | 36/40 = **90.0%** | **5/20 = 25.0%** |
| announcement_date | 40/40 | **20/20** |
| amount_per_share | 39/40 | **20/20** |
| currency | 40/40 | **20/20** |
| record_date | 36/40 | **5/20** |
| payment_date | 37/40 | **5/20** |
| ex_date（T+1 推导） | 36/40 | **5/20** |
| 墙钟时间（4 并发，rules-only） | ~30 分钟（15:43–16:13；含 IR/Q4/CDX 抓取） | **~2.0 分钟**（17:52:58–17:54:59；仅 SEC） |
| 模型调用 / 成本 | 0 / $0 | 0 / $0 |
| 失败形态 | 4 题：DOV、LOW-2026-08-28、MAR、MCD | **15 题全部只缺 record_date / payment_date / ex_date** |

**核心结论**：
1. **没有注册表时，SEC 路径能把“公告日 + 金额 + 币种”做到 20/20**；瓶颈是 **record / payment（以及由 record 推导的 ex-date）**。
2. **15 个失败全部是同一个形态**：`['record_date','payment_date','ex_date']`。抓取到的 SEC 文档中，这 15 题没有出现股息语境下的 record/pay 日期；这些日期通常在发行人 IR 新闻稿里——无 IR 路由时读不到。5 个通过题（ABT、BAX、CPB、GS、HLT）恰好是 SEC 文件本身包含完整声明信息的案例。
3. **40 题的 90% 不能直接外推**：那 40 题在 JGLO-46 注册表里，且规则围绕这批文档迭代过；40 题通过中 **13 题带 IR/T3 证据**，23 题仅 SEC 证据（4 个失败均仅 SEC）；剔除 IR 后 40 题的 SEC-only 子集是 23/27 = 85%，而未见发行人无注册表是 5/20 = 25%。
4. **速度也是假象**：holdout 快是因为 `_links` 直接 `not_configured`，跳过了 IR/Q4/CDX/wayback；40 题慢主要慢在 IR 路由与抓取。**快和全来自 IR 注册表；只看速度会高估泛化。**

## 1. 队列与协议（先冻结，再跑）
- **20 只发行人**：ABT、TXN、QCOM、CAT、MO、GIS、CPB、TJX、HLT、ETN、PCAR、BAX、SO、GS、BLK、UPS、TGT、UNP、LMT、MDT。
- **排除**：不在 JGLO-46 universe；不在任何既有 holdout/acceptance/feedback/research50/evidence-binding watchlist；选前在 `reports/`、`tools/`、`d2d/`、`tests/` 中 **零 ticker 命中**。
- **选择偏差（必须说明）**：先从股息支付池筛选，再优先保留 **SEC 有 2026 股息披露** 的名字（便于用 SEC/发行人第一方来源建 GT）。因此这不是随机 S&P 样本，偏向 SEC 可披露的发行人（比纯 IR-only 发行人容易）。
- **窗口**：`2025-12-01 .. 2026-12-07`（与 40 题相同）；每只取窗口内**最后一次普通股现金股息声明**（按 declaration/publication date）。窗口外的后续声明（ABT 2026-12-11、PCAR 2026-12-08、TJX 2026-12-08 等）不计入。
- **注册表条件**：20 只均不在 `data/watchlists/jglo-us-46/`（无 `ir_home`、无 Q4 feed、无 `ir_leads`）；`reference_data` 只从通用 EDGAR 身份主数据（`data/security_master/us-identities.json`，10,400 symbols）拿到 CIK；每个 case 的 `issuer-registry.json` 均为空对象 `{}`。因此发现路径是 **SEC EDGAR + XBRL**，`_links` 为 `not_configured`。
- **GT 口径**：core6 = announcement / amount / record / payment / ex_date / currency；`ex_date` 按 US T+1 合约规则推导（20 条 record 均为交易日 → ex=record）；currency=USD；本批 20 条无 optional 字段（预期 0 项）。
- **GT 来源**：17 条发行人官方新闻稿 + 3 条 SEC 文件（HLT、BAX、GS）；每条在 `data/us-dividend-holdout-20-gt.json` 记录 URL、原文 quote、source_kind、note。少数官方页对自动抓取返回 403，quote 取自官方发布索引/SEC 原始文件并交叉核对。
- **冻结**：`data/us-dividend-holdout-20-freeze.json`（protocol/universe/GT json/csv/sqlite SHA-256）；运行 HEAD=`34d714300`；结果 20 题 `runner_ok=true`。

## 2. GT 事件表（20 条）
| Ticker | 公告日 | 金额/股 | Ex-date(=Record) | Payment | 来源 |
|---|---|---|---|---|---|
| ABT | 2026-09-17 | 0.63 | 2026-10-15 | 2026-11-16 | 发行人 PR |
| TXN | 2026-10-15 | 1.52 | 2026-10-30 | 2026-11-10 | 发行人 PR |
| QCOM | 2026-10-21 | 0.92 | 2026-12-03 | 2026-12-17 | 发行人 PR |
| CAT | 2026-10-14 | 1.63 | 2026-10-26 | 2026-11-19 | 发行人 PR |
| MO | 2026-08-27 | 1.11 | 2026-09-15 | 2026-10-09 | 发行人 PR |
| GIS | 2026-11-16 | 0.61 | 2027-01-11 | 2027-02-01 | 发行人 PR |
| CPB | 2026-11-17 | 0.25 | 2027-01-14 | 2027-02-08 | 发行人 PR |
| TJX | 2026-09-16 | 0.48 | 2026-11-12 | 2026-12-03 | 发行人 PR |
| HLT | 2026-10-27 | 0.15 | 2026-12-01 | 2026-12-29 | SEC 8-K |
| ETN | 2026-10-27 | 1.10 | 2026-11-10 | 2026-11-27 | 发行人 PR |
| PCAR | 2026-09-17 | 0.35 | 2026-11-11 | 2026-12-02 | 发行人 PR |
| BAX | 2026-10-28 | 0.01 | 2026-11-27 | 2027-01-04 | SEC 8-K |
| SO | 2026-10-20 | 0.76 | 2026-11-16 | 2026-12-07 | 发行人 PR |
| GS | 2026-10-12 | 5.00 | 2026-12-02 | 2026-12-30 | SEC 8-K |
| BLK | 2026-11-18 | 5.73 | 2026-12-08 | 2026-12-22 | 发行人 PR |
| UPS | 2026-11-04 | 1.64 | 2026-11-16 | 2026-12-03 | 发行人 PR |
| TGT | 2026-09-23 | 1.16 | 2026-11-11 | 2026-12-01 | 发行人 PR |
| UNP | 2026-11-23 | 1.42 | 2026-12-04 | 2026-12-30 | 发行人 PR |
| LMT | 2026-10-09 | 3.60 | 2026-12-01 | 2026-12-31 | 发行人 PR |
| MDT | 2026-12-03 | 0.72 | 2026-12-23 | 2027-01-15 | 发行人 PR |

完整 URL/quote 见 `data/us-dividend-holdout-20-gt.csv`。

## 3. 运行
```bash
python3 tools/build_us_dividend_holdout_20.py   # 建 GT/protocol/freeze（运行前）
python3 tools/run_incident_tasks.py \
  --db data/us-dividend-holdout-20.sqlite --start 2025-12-01 --end 2026-12-07 \
  --research-policy rules --model off --jobs 4 --no-retry --no-refresh-webapp \
  --out runs/model-local/us-dividend-holdout20-rules-2026-12-16
```
- 4 并发；20/20 均产出候选并完成评估；无重试；无 LLM（429），0 calls；墙钟 ~2.0 分钟。
- 结果副本：`reports/us-dividend-holdout-20-results.json`、`reports/us-dividend-holdout-20-reflection.json`、`data/us-dividend-holdout-20-summary.json`。

## 4. 逐题结果与失败诊断
- **通过 5/20**：ABT、BAX、CPB、GS、HLT。
- **失败 15/20**：BLK、CAT、ETN、GIS、LMT、MDT、MO、PCAR、QCOM、SO、TGT、TJX、TXN、UNP、UPS。
- **15/15 失败都只缺** `record_date`、`payment_date`、`ex_date`；`announcement_date`、`amount_per_share`、`currency` 均为 **20/20**（至少一个候选变体匹配）。
- **原因归类**：
  - 对 15 个失败 case，已抓取的 SEC 文档（10–54 份/题）中，GT 的 record/pay 日期 **没有出现在股息语境**；这些日期主要在 IR 新闻稿/股息页，无 IR 路由读不到。
  - 5 个通过 case 的 SEC 文档本身包含完整声明信息：ABT（2026-10-21 8-K 内含 9/17 声明）、BAX（10/29 8-K）、CPB（12/09 8-K 含 11/17 声明）、GS（Q3 earnings exhibit）、HLT（10/27 8-K）。
  - 所有 20 题的候选都是 `SEC/T1`（`event_flags` 无 ISSUER_Q4；`issuer-registry.json` 为 `{}`），即 **没有 IR/T3 证据**。
  - 候选存在金额歧义（如 BLK 出现 17.19、MO 3.23、SO 0.72、LMT 3.45 等错误变体），但 evaluate 的多样本口径下金额最终均能匹配；不影响上面的字段级结论。
- **速度对照**：holdout ~2.0 min / 20 题 ≈ 6s/题吞吐（4 并发）；40 题有注册表 run ~30 min / 40 题 ≈ 45s/题吞吐。holdout 快是因为**少做了 IR/Q4/CDX 抓取**；40 题历史 LLM agent 约 173s/题。不能拿 holdout 的“快”证明泛化好。

## 5. 为什么 40 题 90% 不能直接推广
- 40 题：36/40 通过；其中 **13 个通过带 IR/T3 证据**，23 个通过仅 SEC；4 个失败仅 SEC。→ 注册表/IR 路由至少直接贡献了 13 个通过；且 40 题是规则开发集（in-sample）。
- holdout：**0 个 IR 证据**（无注册表）；SEC-only 情况下 core6 仅 5/20；即使只看 40 题的 SEC-only 子集也有 23/27（85%）——这个对比同时包含“未见发行人 + 无 IR 路由 + 文档类型不同”三个因素，不能全归因于规则记忆。
- 换句话说：**“SEC 能找到金额/公告” ≠ “SEC 能找到 record/pay”**；股息日期的第一手来源经常只在 IR 新闻稿/股息页，当前 SEC-only 规则没有替代路径（或未从 10-Q/8-K 表格中恢复）。
- 对“没见过的股票还能不能这么快”的回答：
  - **快**：能（甚至更快），但只是因为跳过了 IR，并把任务降级为 SEC-only；
  - **准**：不能；core6 从 90% 掉到 25%，缺口集中在 record/pay/ex（日期三元组）；
  - **公平竞争前提**：若给 holdout 配官方 IR 路由（注册表/自动发现），或增加 SEC 10-Q/8-K 表格解析，才谈得上与 40 题同条件对比。

## 6. 边界与下一步
**边界**：
- 20 题小样本、每发行人 1 个事件、仅普通现金股息、无 optional 字段；不是随机抽样（见 §1 选择偏差）。
- GT 由人工/官方发布整理；ex_date 为 T+1 推导而非逐条原文 quote（与 40 题同口径）；currency=USD。
- 无注册表条件下无法区分“未见发行人”与“缺少 IR 路由/IR 站点反爬”的各自贡献；需要补 **registry-on ablation**。
- 429 导致无 LLM 对照；本结果只针对 rules-only 管线。

**下一步（建议按顺序）**：
1. **registry-on 消融**：同一 20 题补上官方 IR home（可用本次研究得到的 URL）重跑，测“路由贡献”；再决定 25%→? 里多少来自 IR 路由、多少来自 IR 页面 403/WAF。
2. **自动 bootstrap 注册表**：EDGAR 公司搜索 + 年报/官网链接自动发现 IR home + 内容验证；把“预置名单”变成可自动构建的流程。
3. **补 SEC 日期解析**：10-Q/10-K 股息表与 subsequent events、8-K exhibit 表格中 record/pay 列；当前 holdout 的 15 个失败里若有日期出现在 SEC 表格但没被股息语境收录，可提升这部分。
4. 扩大并去偏 holdout（随机 S&P/中盘、含 IR-only 发行人、多事件/特别股息、时间 holdout 下一季度）；再做 LLM agent + core6 对照。

## 7. 产物
- GT：`data/us-dividend-holdout-20-gt.json` / `.csv` / `.sqlite`、`data/us-dividend-holdout-20-freeze.json`、`data/us-dividend-holdout-20-summary.json`
- 队列协议：`data/watchlists/us-dividend-holdout-20-2026-12-16/{universe.txt,protocol.json,README.md}`
- 构建脚本：`tools/build_us_dividend_holdout_20.py`
- 结果/反思：`reports/us-dividend-holdout-20-results.json`、`reports/us-dividend-holdout-20-reflection.json`
- 测试：`tests/test_us_dividend_holdout20.py`；final regression 新增 holdout 检查。
