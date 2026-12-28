# 四个阻塞点复测（2026-12-10 20:00，实测）

## 1. SEC 无 record/pay 日期 —— 仍然存在
方法：公告日→PIT(2026-12-09) 之间所有非持股 filing 的完整提交 .txt，年份锚定搜 GT 日期 + 股息上下文。
- AXP：11 份 filing 全部扫描 → 无命中
- MCD：命中 "December 15, 2026"（pay，来自 10-Q）；record(December 1) 无
- SCHW：4 份 filing 扫描 → 无命中
（与先前 −365 天全量审计一致：record 0/14、pay 仅 MCD）

## 2. IR 被 WAF —— 部分变化，但仍不可用
- MCD corporate.mcdonalds.com：**HTTP 403**（仍被拦）
- AXP americanexpress.mediaroom.com：**HTTP 403**（仍被拦）
- SCHW pressroom.aboutschwab.com：HTTP 200，但页面含 `challenge-platform`（Cloudflare 挑战页）→ 实际不可读
- **WFC newsroom.wf.com：HTTP 200、65KB 真实页面（Q4 Inc. 平台）—— 这是新变化**
  但：新闻列表为 JS 渲染（静态 HTML 无 release 链接、0 处 dividend）
  Q4 API `feed/PressRelease.svc/GetPressReleaseList` 返回空数组
  sitemap.xml / feed 均报错 → **仍拿不到公告文章**

## 3. Wayback 存档无效 —— 仍然存在
CDX 查询宣告窗口内 captures：
- WFC newsroom.wf.com：0 条
- SCHW pressroom.aboutschwab.com：0 条
- MCD corporate.mcdonalds.com：0 条
（此前看到的 capture 内容也以挑战页/CSS 为主）

## 4. PIT 时点问题 —— 仍然存在
YUM 2026-11-13 宣告 → 到 PIT 2026-12-09 之间 **0 份 filing**（下一份 10-Q 在 2027-02），
支付日 2026-12-11 在任务时点不可能出现在任何 SEC 文件里。

## 结论
四条中 3 条完全成立；第 2 条（IR）对 WFC 有局部松动（首页可达），
但文章仍是 JS/CMS 渲染 + API 空，数据不可得。当前可执行的改进：
- 继续尝试 WFC 的 Q4 平台数据端点（需要从 JS bundle 里找 widget 参数）
- MCD/AXP 需要不同出口/代理，当前环境不可行
