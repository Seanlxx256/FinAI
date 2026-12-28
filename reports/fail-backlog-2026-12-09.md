# 失败清单与修复计划（2026-12-09）

HEAD: f9d96c3 · 全 40 组基线：v22 = 18/40 (45%)

## A. 有候选但缺金额（最可修）
| 票 | 缺 | 根因 | 修法 |
|---|---|---|---|
| LOW-2026-11-13 | amount | 金额表述未覆盖 / 需 XBRL | 接 XbrlAdapter 季度带金额 |
| LOW-2026-08-28 | amount, record, pay | 同上 + 日期 | 同上 + 8-K 正文日期 |

## B. SEC 有文档但 0/不完整候选（提取层）
| 票 | SEC 现状 | 修法 |
|---|---|---|
| MCD-2026-09-17 | 1 filing / 2 docs / 0 cand | 查该 10-Q 股息表提取；XBRL 金额兜底 |
| MAR-2026-11-05 | 1 filing / 2 docs / 1 partial cand | 同上 |
| ECL-2026-08-06 | 待查 | 同上 |

## C. filing 未匹配（发现层）
| 票 | 现象 | 修法 |
|---|---|---|
| META-2026-09-10 | SEC matching_filings=0 | 接 EDGAR 全文检索（efts.sec.gov）按 "dividend" 检索 |

## D. 回归（v22 曾 PASS）
| 票 | 现象 | 修法 |
|---|---|---|
| BAC-2026-10-21 | 0 候选 | 与新预算/发现层时限相关性待查；单跑复现 |

## E. WAF 硬拦截（需绕行，非提取问题）
AXP, BKR, BMY, DOV, JNJ → robots/内容 403。
修法：SEC 优先（XBRL+全文检索）+ Wayback 兜底；不改 robots 403 语义。

## 已确认的最高杠杆动作
1. 接 `d2d/sources/xbrl.py` 的 `XbrlAdapter`（已存在但全库未 import）
   - companyconcept: CommonStockDividendsPerShareDeclared
   - 保留 _PERIOD_BANDS 的季度带过滤（审计显示 24 笔 miss 是取到年度口径）
2. 接 EDGAR 全文检索补 filing 匹配
3. SEC 合规 UA（含邮箱）+ ≤10 req/s 节流
4. BAC 单跑复现

## 审计证据
`tools/sec_xbrl_audit.py` → runs/sec-xbrl-audit.json
40 笔：hit 4 / miss 24（均为整数倍周期口径）/ no-fact 6 / err 6

## XBRL 接线进展（2026-12-09 16:50, HEAD 待提交）
- 已在 `d2d/us_discovery.discover` 接入 `XbrlAdapter`（AMOUNT channel）
  - 有候选但缺 amount 时，把结构化金额挂到该候选（不新建 amount-only 候选，否则永远凑不齐 5 字段）
  - 候选数为 0 时才新建 XBRL 候选
  - manifest 记录 `sec.xbrl_facts` 便于审计
- 独立探针（/tmp/xbrl_probe.py）验证适配器本身可用：
  LOW 112 facts / rate_only=1.25（与 GT 1.25 一致）；MCD select=1.86（季度带正确）
- **未解决**：在 discover 内 `xbrl_facts=0`
  - cik 正常（LOW cik=60667）、status=examined
  - 怀疑 `data.sec.gov` 的 robots/UA 合规问题（SEC 要求 UA 含联系邮箱），
    或 `fetch_json` 在该 fetcher 的 robots 判定下被拦
  - 下一步：把 xbrl_docs 的 outcome 记录进 coverage，定位是 robots/cache/HTTP 哪一层
- 合规待办：UA 加联系邮箱、≤10 req/s 节流

## XBRL 定位结果（2026-12-09 17:15）
两个错误已定位（未提交，见下）：
1. `XbrlAdapter(sec)` → **AttributeError: SecAdapter 没有 fetch_json**
   正解：`XbrlAdapter(fetcher)`（discover 的第一个参数才是 Fetcher）
   验证：修正后 `xbrl_facts = 112`（LOW 抓到全部季度金额）
2. 修正后仍 FAIL，且 `tests/test_us_batch.py::test_snapshot_fallback_and_source_gap_are_independently_audited` 变红
   → 新增的 coverage 键（xbrl_facts/xbrl_error/xbrl_docs）或新候选影响了测试断言
   → 需：coverage 键改为可选/不参与断言；确认 attach 是否落到最终候选
3. LOW 单笔（offset 17 = LOW-08-28）最终候选只有 announcement_date，
   XBRL 金额未落在最终候选上 → 需查 attach 的时机（research 阶段会新增候选）

当前状态：us_discovery.py 已回滚到已提交版本（628596f），636 测试全绿。
下一步（下轮首选）：按上述 1→2→3 重新接线并逐笔验证 LOW-11-13。

## 06016b9 验证结果（2026-12-09 21:10）
`--only MCD,MAR,JNJ` → 0/3 PASS。
- 假定 XBRL accn → `sec.filing_documents(cik, {"accessionNumber": accn})` 能取到正文
- 实测未改善：需确认 (a) `_pick` 是否为 None（as_of/band），(b) 该最小 filing dict 是否被 filing_documents 接受
- 下一步：把 `_pick`、`_accn`、新增文档数写入 manifest 的 sec coverage，逐项确认后再调

## 第 8-9 轮结论（23:55）：瓶颈收敛到"研究阶段的文档不回流到候选"
已累计 26/40 = 65%（WDC、XOM、JNJ 新增）。剩余可攻：AXP/SCHW/WFC（只差日期）、MAR/ECL/BKR/LOW-08。
SCHW 实测证据：
- chosen = 8-K 2026-11-12 (items 8.01=股息声明) + 8-K 10-15 (2.02)
- 实际抓取：d82828dex42/51、XBRL JSON、10-Q schw-20260930.htm
- 10-Q 文本可提取 amount+pay（诊断已验证），但它是在**研究阶段**抓的，
  候选在 discover 阶段已构建完毕 → 新文档的字段没有回流
- 结论：不是正则问题，是架构缝：research 新增文档不重建候选
下一步：
1. 在 run_independent_discovery._work 研究结束后，用全部已捕获文档重建候选并重新 publish
2. 这样 AXP/SCHW/WFC 这类"日期在后续文档里"的票可自动补齐

## 第 13-15 轮结论（2026-12-10 00:00）：动作空间是最后的墙
实测（max-docs 8→12 无效）：
- AXP: 3 候选(amount 0.95 全对)，agent 动作 = 0
- WFC: 2 候选(amount 0.50)，动作 = 1
- SCHW: 1 候选(amount 0.32)，动作 = 2
agent 在 research 阶段几乎不动，因为菜单里没有"读该 CIK 窗口内未读文档"这个动作。
investigate 因此 stop='idle'，字段永远补不齐。

### 需要实现（下一优先，动作空间扩充）
1. `run_independent_discovery` 把 coverage['filings'] 里的每个未读文档 URL 传进 investigate
2. `research_agent._work` 的 menu 增加 `read_sec_document` 选项（source_type=REGULATOR，用已有 sec_fetcher）
3. planner 指令里说明：缺 record/pay 时优先读同一 filing 的其他 exhibit
4. 验收：AXP/SCHW/WFC 三笔应能补齐日期

### 天花板
SEC 覆盖 31/40；当前 26/40。剩 5 笔可攻 + 5 笔 SEC 例外(MCD/META/BMY/USB/VTR)。

## 第 18-20 轮：SEC 例外名单扩大到 7 笔（2026-12-10 00:15）
逐票实证（submissions + 文档正文）：
- AXP：09-28 附近只有 Form 4/13D；03 财报 release/10-Q 均无股息宣告 → SEC 无
- ECL：08-06 只有 10-Q（附注只有"Cash dividends declared"总额，无 record/pay）；
        8-K 07-28 是 earnings 2.02 → SEC 无宣告日期
- BMY / META / USB：窗口内 0 filing
- MCD / VTR：窗口内 1 个 filing，正文无股息段
- YUM：文档无 "December 11"（支付日不在已抓 SEC 文档）
=> SEC 例外合计 7-8 笔；SEC 可解上限相应降到 ~29-30/40
剩余可攻：SCHW、WFC、MAR、BKR、LOW-08（缺日期/金额，需正确 exhibit）
