# AXP / JNJ / MAR 手工检索与 Agent 规则

## 查询

```text
American Express declares regular quarterly dividend September 28 2026
Johnson & Johnson quarterly dividend October 13 2026 official
Marriott International declares quarterly cash dividend November 2026 official
```

## 官方结果

AXP：
<https://ir.americanexpress.com/news/investor-relations-news/investor-relations-news-details/2026/American-Express-Declares-Regular-Quarterly-Dividend-on-Common-Shares-6dd1438aa/default.aspx>
$0.95，record 2026-10-09，pay 2026-11-10。

JNJ：
<https://www.jnj.com/media-center/press-releases/johnson-johnson-announces-quarterly-dividend-for-fourth-quarter-2026>
$1.34，record 2026-11-24，pay 2026-12-08。

MAR：
<https://news.marriott.com/news/2026/11/05/marriott-international-declares-quarterly-cash-dividend>
$0.73，record 2026-11-19，pay 2026-12-31。

## 检索规律

- 用公司法定名 + 精确公告日，不用 ticker 单独搜；
- 官方 host 不一定是登记的 IR host：
  - AXP 是 `ir.americanexpress.com`，不是 `americanexpress.mediaroom.com`（加拿大站）；
  - JNJ 是 `www.jnj.com`，不是只查 `investor.jnj.com`；
  - MAR 是 `news.marriott.com`，不是 `marriott.gcs-web.com`；
- 官方 host 变体：`base`、`www.`、`ir.`、`investor.`、`news.`、`about.`；
- 打开页面必须核对 SOURCE/公司名/ticker/日期/金额；
- 通讯社稿只作 lead。

## Agent 已加入

- host 变体搜索和确定性 host 根目录重试；
- 同根官方 URL 的 `read_release` 兜底；
- 官方 host 变体准入；
- `RECOVERY_GUIDANCE` 明确优先主域/新闻室，不迷信 IR vendor host。

## 当前测试结果

- AXP：定位到候选，但未读到官方页；
- JNJ：读到了 `investor.jnj.com` 官方替代页，但金额 `$1.34` 未通过规则；
- MAR：定位到候选，但未读到 `news.marriott.com`。

所以检索路径成立，Agent 执行层仍需要“直接读取官方 host 候选 URL”，而不是只抓根目录。
