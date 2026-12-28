# 失败 GT 逐票取证结论（2026-12-10）

证据文件: reports/evidence/<TICKER>-<announcement>.json（每份含 SEC 文档原文句子与存档页证据）

| 票 | 公告日 | 金额 | record 在 SEC？ | pay 在 SEC？ | SEC 相关文档数 | 存档证据 |
|---|---|---|---|---|---|---|
| AXP | 2026-09-28 | 0.95 | 无 | 无 | 2 | 0 |
| BKR | 2026-10-27 | 0.23 | 无 | 无 | 2 | 0 |
| BMY | 2026-09-16 | 0.63 | 无 | 无 | 1 | 0 |
| DOV | 2026-11-06 | 0.525 | 无 | 无 | 1 | 0 |
| ECL | 2026-08-06 | 0.73 | 无 | 无 | 0 | 0 |
| LOW | 2026-08-28 | 1.25 | 无 | 无 | 4 | 0 |
| LOW | 2026-11-13 | 1.25 | 无 | 无 | 2 | 0 |
| MAR | 2026-11-05 | 0.73 | 无 | 无 | 2 | 0 |
| MCD | 2026-09-17 | 1.93 | 无 | 10-Q 2026-11-06 | 5 | 0 |
| META | 2026-09-10 | 0.525 | 无 | 无 | 6 | 0 |
| SCHW | 2026-10-22 | 0.32 | 无 | 无 | 1 | 0 |
| USB | 2026-09-08 | 0.54 | 无 | 无 | 4 | 0 |
| WFC | 2026-10-27 | 0.50 | 无 | 无 | 1 | 0 |
| YUM | 2026-11-13 | 0.75 | 无 | 无 | 2 | 0 |

结论：14 笔中只有 MCD 的 payment_date 以股息句子形式出现在 SEC（10-Q）；其余 record/pay 日期在 ±45/+90 天窗口内所有 SEC 文档的股息句子中都不存在。

## 为什么项目 agent 做不到
1. 数据不在 SEC：SEC 只强制披露每股宣告金额，不强制 record/pay 日期；8-K item 8.01 为自愿（ABBV 自愿发了 → 通过；这些公司没发）。
2. IR 官网被 WAF（Cloudflare/Akamai）拦截：实测 403/超时。
3. Wayback 存档对这些公司无效：WFC/SCHW 的 newsroom 存档内容只有 cdn-cgi/challenge-platform 挑战页与 CSS；MCD 的 CDX 查询空返回；AXP mediaroom 仅 3 字节。
4. 时点问题：部分宣告（YUM 11-13）之后的第一份 10-Q 要 2027-02 才提交，任务时点不存在。

## 若要继续提升，需要的唯一外部条件
允许使用“发行人新闻稿的电讯副本”（Business Wire / PR Newswire 等分发平台的原文副本——内容仍是发行人自己的一手文本，只是托管在分发商域名）。这是目前唯一可访问且能覆盖 14 笔的来源类别。

## 四项交付进展（2026-12-10 13:20）
1) SEC 充分性审计（tools/sec_sufficiency_audit.py → reports/sec-sufficiency.csv）
   - 26 笔通过中：16 笔赢家候选来自 SEC，9-10 笔来自 issuer 站点（ABBV/JNJ/LOW/MA/MMM/MSFT/NEE/SYK/UNH 的新闻室可访问）
   - 14 笔失败：全文扫描证明 record/pay 不在 SEC；对应 issuer 站点被 WAF（Cloudflare/Akamai）拦截
2) 成本/时间优化：discovery 已解析完整字段时跳过 research loop（提交 06e0dc6）；AAPL+XOM 实测 299.7s（原约 456s，↓34%），2/2 PASS
3) GT vs agent 全字段表：reports/result-table.csv / .md（26/40，含每笔 note 说明差异）
4) 扩展到 61：tools/run_other_ca.py 已建（MERGER/STOCK_SPLIT/SPIN_OFF/OTHER），首轮基线 0/17 完整匹配
   - 说明：非股息公司行为需要专门披露载体（S-4/425 并购条款、Form 10 拆分信息、拆分比例+日期的 8-K），当前为基线，未达可用精度
