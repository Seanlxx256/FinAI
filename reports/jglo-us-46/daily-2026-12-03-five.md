# 五股派息测试日报 · 2026-12-03

**测试目标：考察 Agent 只拿到股票代码时，能不能从 SEC、公司官网和公告历史页里找到最近一次普通股现金派息（时间范围为截至 2026-12-03 的前 180 天），并拿到可核验的原文。**

**做法**

从 JGLO 固定的 46 只美股票池中，按原名单顺序选了前五家公司的股票。[JGLO 持仓页](https://abc-invest.com/fund/JGLO/holdings)

Codex 先独立调研了 46 只股票，约 **23 分钟**整理出答案。Agent 自己查这五只股票，跑完后才拿 Codex 的答案对照。[Codex 原调研结果](/Users/slxx256/Desktop/QIS/reports/jglo-us-46/latest-2026-12-03/results.json)

- **单只调研时间太长。** 5 只股票中三只股票各花了近 8 分钟。微软的大量搜索动作停在站点地图，Mastercard 最后一轮还在访问十多年前的公告。
- **漏查有两种情况。** 微软和 Alphabet 没走到正确的公告或派息页面。Mastercard 已经找到对的公告网址，但抓到的页面没有正文。
- **找到派息后还有证据要补。** NVIDIA 的金额、登记日和支付日都对，币种仍待核。亚马逊在原答案里也没有同期派息参考，无法判定这次有没有漏查。
- **下一轮先修搜索和取证。** 优先查窗口内的官方公告，补上发行人的其他官方入口，遇到没有正文的页面就继续找官方替代原文。修完后换五只股票复测。

表中得分按 4 只拥有官方参考的股票计算。用时和 token 来自 Agent 实跑，费用为估算。启动连通性检查单独计量，Codex 原调研也没有按这五只单独计量。[本轮运行与用量记录](/Users/slxx256/Desktop/QIS/runs/model-local/jglo-dividend-daily-five-20261203/daily-audit.json)

| 股票 | Codex 找到的最近一次派息 | Agent 实际结果 | 核验状态 | 用时 | API 次数 · 输入 / 输出 token | 预估费用 |
|---|---|---|---|---:|---:|---:|
| **NVDA** | 2026-11-17 公告，**0.25 USD/股**。2026-12-02 登记，12-23 支付。[公告](https://nvidianews.nvidia.com/news/nvidia-announces-financial-results-for-third-quarter-fiscal-2027) | 找到同一公告，金额和两个日期一致，币种待核 | 需人工复核 | 1:48 | 3 · 2,014 / 44 | $0.004468 |
| **MSFT** | 2026-12-02 公告，**0.98 USD/股**。2027-02-18 除息及登记，03-11 支付。[公告](https://news.microsoft.com/source/2026/12/02/microsoft-announces-quarterly-dividend-30/) | 漏查最新派息公告 | 待取证 | 2:14 | 1 · 582 / 8 | $0.001244 |
| **AMZN** | 窗口内无同期派息参考 | 未找到，无法评分 | 待取证 | 7:56 | 3 · 1,911 / 70 | $0.004522 |
| **GOOGL** | 2026-10-28 公告，**0.22 USD/股**。2026-12-07 登记，12-14 支付。[官方派息资料](https://abc.xyz/investor/faqs-and-general-information/default.aspx) | 正确排除优先股公告，漏查普通股派息 | 待取证 | 8:15 | 2 · 1,742 / 48 | $0.003964 |
| **MA** | 2026-12-01 公告，**1.00 USD/股**。2027-01-08 登记，02-09 支付。[公告](https://investor.mastercard.com/investor-news/investor-news-details/2026/Mastercard-Board-of-Directors-Announces-Quarterly-Dividend-and-16-Billion-Share-Repurchase-Program/default.aspx) | 找到正确网址，未取得正文 | 待取证 | 7:55 | 2 · 1,737 / 16 | $0.003634 |
| **合计** | **4 只有参考，1 只未知** | 金额和两个日期一致 **1/4（25%）**，加上币种后 **0/4** | **Verified 0、Indicative 0、Blocked 0** | **28:07** | **11 · 7,986 / 186，共 8,172** | **$0.017832** |
