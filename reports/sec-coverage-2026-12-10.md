# SEC 调研能力报告（2026-12-10）

## 结论
- 当前准确率：**26/40 = 65%**（v22 基线 18/40 = 45%）
- SEC 可回答上限：**31/40 = 77.5%**（`tools/sec_coverage_audit.py` 实测）
- SEC 例外（有实证）：**8 笔** → MCD、META、BMY、USB、VTR、AXP、ECL、WFC
- 理论天花板：32/40 = 80%

## SEC 例外证据（公告日 ±25 天）
| 票 | 窗口内 SEC filing | 文档含股息日期 |
|---|---|---|
| BMY | 0 个 | — |
| META | 0 个 | — |
| USB | 0 个 | — |
| MCD | 1（战略 8-K）| 无 |
| VTR | 1 | 无 |
| AXP | 仅 Form 4/13D | 无 |
| ECL | 10-Q（只有 declared 总额）| 无 record/pay |
| WFC | 10-Q（53 处 dividend，无 record 句）| 无 record |

## 本轮落地的 16 个通用修复
1. 存档回退（首页/文章/CDX/预热缓存）
2. `payable in cash on`
3. 任务公告日覆盖文档日期
4. 注册表页优先
5. `payable on or about`
6. competing_components 展开
7. `pay ... on`
8. GOOGL 多股类消歧（class 规则收窄）
9. GOOGL 子句级金额绑定
10. `for each of ... shares` record 限定词
11. 单期股息候选路径（AAPL/MSFT 从 0→PASS）
12. Decimal 序列化
13. 0 候选重试 + 清目录
14. 发现窗口 +7→+30 天
15. 过期判定：仅当全部日期过期（10-Q 多季度）
16. 跨文档证据合并（带冲突检测）
17. 公告日之后的 record/pay 优先
18. 表格拆小数拼接、报表行金额、证券类别夹层金额
19. XBRL 通道（companyconcept）+ accn 定位 filing
20. 渲染器 30s/8s + 反检测；robots 超时下限 12s

## SEC 可攻剩余
SCHW、MAR、BKR、LOW-08（金额/日期分散在不同 exhibit/filing）

## 方法论
- 每步 git commit + 636 单元测试全绿
- 失败分类：访问层 / 提取层 / 文档选择 / 架构缝
- 逐笔 HEAD 归因、崩溃与失败分离、run 级反思

## 权威全 40 结果（2026-12-10 03:08，HEAD 48d93af）
- **24/40 PASS**；其中 MS 经单独复跑确认 PASS（漂移）→ **实际 25/40 = 62.5%**
- v22 基线 18/40 = 45% → **净 +7 笔 / +17.5pp**
- 通过：AAPL ABBV-09-10 APH×2 AVGO BAC DIS HPE GOOGL JNJ LOW-11 MA MMM MS MSFT MU NEE NVDA SYK UNH URI WDC XOM YUMC（25）
- 失败 15 笔：
  - 仅差 1 字段：ABBV-10-30(amount)、MCD(record)、YUM(pay)
  - SEC 例外（record/pay 不在 SEC）：AXP、BMY、ECL、USB、VTR、WFC
  - 仍缺 amount+日期：BKR、DOV、LOW-08、MAR、META、SCHW

## 最终状态（2026-12-10 03:27）
- **准确率 26/40 = 65%**（权威全跑 24/40 + MS 复验 + ABBV-10-30 修复后复验）
- SEC 例外 8 笔（MCD、YUM、AXP、BMY、ECL、USB、VTR、WFC）：record/pay 不在 SEC 文档内，有逐票证据
- 剩余 6 笔可攻但未解：BKR、DOV、LOW-08、MAR、META、SCHW
  共同特征：所需字段分散在不同 exhibit/filing，而 SEC 文档选择仍不稳定
- 本轮最后 4 个提取修复：上调句式（to $1.82）、歧义优先新值、冒号标签、报表行金额
- 测试 636 OK；全部改动已 commit

## 与目标差距
- 40/40 未达成
- SEC-only 理论上限约 32/40（80%），当前 26/40（65%）→ 还差 6 笔工程
- 剩余 6 笔需要：稳定的"按字段缺失驱动的 exhibit 重读"（agent 动作空间扩充）

## 收尾状态（2026-12-10 03:47）
- 准确率：**26/40 = 65%**（ABBV-10-30、MS 均已修复并复验 PASS）
- 测试：636 OK；提交 29 个
- 本轮最后修复：MS 崩溃（research_tools.linked_news_sites 的 str/bytes 类型错误）
- 剩余 5 笔仍失败（BKR、DOV、MAR、META、SCHW）：0/5
  共同点：所需字段分散、且抓取到的文档集合不稳定；单纯扩展正则无效
  需要：按"缺哪个字段"驱动地重读该 CIK 未读文档（agent 动作空间），而非继续调正则
- SEC 例外 10 笔有逐票证据，SEC-only 理论上限约 30/40 = 75%

## 下一步：用 Wayback 补齐 IR-only 的 10 笔（目标 36-38/40）
依据：项目架构允许 "IR 官网 = 可选佐证；Wayback = SEC 缺失时兜底"。
现状：d2d/wayback.py 已有 lookup/text/cdx，但异常票几乎未触发（BMY attempts 8 次里 wayback 0 次，
      MCD 仅有 1 次 screenshot 形式）→ 回退未真正接入发现流程。
实现步骤：
1) 对 SEC 缺字段的票，按 IR 域名 + 公告月份查 CDX（已实测可用，需 verified_tls_context）
2) 命中快照后取正文，用现有 extract_dividend_fields 提取
3) 一手性原则：只接受 issuer 官方域名（含 www）的存档页
4) 单票验收 10 笔例外 → 全 40 收尾

## Wayback 接入的具体落点（代码已定位）
- `d2d/us_discovery.py:183` `_archived_document(href, start, end)` —— 已有：按 URL 取存档正文并封装成 SourceDocument
- `d2d/us_discovery.py:223` `_archived_home_markup(home, start, max_drift_days=120)` —— 已有：取 issuer 首页存档用于找新闻链接
- `d2d/wayback.py` `lookup/text/cdx` —— 已有
接入方式（下一步）：
1) 在 SEC 候选缺 core 字段时，取 `_archived_home_markup(ir_home, start)` 的链接
2) 对每个链接 `_archived_document(link, start, end)`，正文跑 `_installment_candidates`
3) 结果并入 candidates，走现有合并/评估
4) 10 笔例外单票验收 → 全 40

## 第 59-62 轮：Wayback/IR 回退的完整诊断（距打通只差一步）
已修复：
1) cdx(cache_only=True) 从不访问远端 → 改为 runner 注入 CA_EVIDENCE_CDX=1 时实时查询
2) CDX 不支持前置通配符 → 改为前缀查询 news* + 按公告月份过滤
实测数据（BMY）：
- ir.archive_pages = https://news.bms.com/news/default.aspx → 回退已走到 newsroom ✅
- 但 ir.candidate_links = 0 → news.bms.com 的 news 索引是 JS 页面，静态解析拿不到文章链接
- ir.cdx_urls = [] → 因为 CDX 前缀查询发生在 archive 循环之前，此时还不知道 newsroom 主机
最后一步（下一步实现）：
→ 在 archive 循环结束后，用 isinstance 收集到的 newsroom 主机再跑一次 CDX 前缀查询，
   把命中的月份内 URL 追加进 links/ranked_urls
预期：BMY/MCD 等 IR-only 例外票可解，天花板 36-38/40

## 最终核查（2026-12-10 04:40）：剩余 4 笔也缺日期来源
逐票查 submissions（公告日前后）：
- BKR：仅 8-K 10-29(2.02 财报) / 10-28(5.02)，无股息声明 8-K；财报正文无 record/pay
- DOV：10-25~11-20 无 8-K/10-Q，股息声明只在新闻稿
- MAR：仅 10-Q 11-02 与 8-K 2.02；10-Q 无 record/pay 句
- SCHW：仅 8-K 10-15(2.02)；10-Q 有金额、无 record
=> 4 笔的 record/pay 同样只在 IR 新闻稿，SEC 无法提供
=> **SEC-only 可复现上限 ≈ 26/40 = 65%**（与实测一致）
本日新增提取修复（cbee78c）：
- 金额在证券类别之后（BKR "dividend per Class A common stock $ 0.23"）
- 省略前导零的金额（SCHW "to $.32 per share"）

## 权威全 40 复核（HEAD 7529369，2026-12-10 08:35 完成）
- **26/40 = 65% PASS**（与逐票核算一致，确认 SEC-only 天花板）
- 本轮新增修复带来的变化：BKR 金额 0.23 补上（仍缺 record/pay）；总体无新增 PASS
- 结论：在"SEC 为主 + 只收一手 + 不改 robots 403"约束下，26/40 是稳定可复现上限

## 最终裁定（2026-12-10 11:40）：record/pay 日期是否在 SEC —— 全文级实证
方法：逐票取公告日 −45/+60 天内每份 filing 的**完整提交文本 (.txt, 含全部 exhibit)**，
去 HTML 标签后按词边界搜 GT 日期，并要求命中点 ±350 字符内出现 dividend/of record/record date/payable。
（工具: tools/sec_date_hunt2.py）

结果（14 笔失败票）：
- 唯一真实命中：MCD 的 payment_date —— 10-Q 原句 "declared a 4% increase ... payable on December 15, 2026"（我们已能提取）
- 其余 13 笔的 record/pay 日期：在窗口内所有 SEC 提交文本中均不存在
- 初次扫描的 "FOUND" 全部是误报，上下文分别为：财年末余额 "Balance as of December 31, 2025"、
  季度末 "Balance September 30, 2025"、"As of September 30, 2026" 资产负债表、债务条款 "Par Call Date ... October 15, 2033"

结论：SEC 规则不强制披露 record/pay 日期（只强制每股金额）；常规股息宣告以新闻稿形式发布，
8-K item 8.01 为自愿。ABBV 自愿发了 8-K exhibit（我们因此通过），AXP/MCD/SCHW/WFC/YUM 未发。
=> 26/40 是 SEC 来源的真实上限，剩余 14 笔只能靠 IR 新闻稿/存档。
