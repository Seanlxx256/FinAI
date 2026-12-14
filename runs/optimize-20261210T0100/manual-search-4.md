# 四条定位失败题：人工检索路径与 Agent 改造建议

日期：2026-12-10。目标：只定位公告，不把转载稿当证据。

## 通用搜索思路

```text
公司法定名 + 公告日 + dividend
  → 官方 IR / 主站 / 官方新闻稿平台
  → 若被 robots/WAF/JS 挡住
  → 改查 SEC 8-K / 6-K exhibit
  → 同一公告含多期派息时，按 installment 拆事件
```

---

## 1. DIS · 2027-06-11

目标参考事件：$1.00，record 2027-06-11，pay 2027-07-13。

实际官方承载页是 SEC exhibit：

<https://www.sec.gov/Archives/edgar/data/1744489/000174448926000065/fy2026_q4xerxex991.htm>

原文关键句：

```text
dividend of $2.00 per share, payable in two installments of $1.00 per share
on January 22, 2027 (record date December 16, 2026)
and on July 13, 2027 (record date June 11, 2027)
```

结论：

- 两笔参考事件来自**同一份公告的两个 installment**；
- 当前抽取把 `$2.00` 当成单笔金额，导致第一笔金额错误、第二笔未定位；
- 需要 `installment_count=2`，拆成两个事件，每个 `$1.00`。

检索要点：

```text
"Walt Disney" dividend "two installments" "June 11, 2027"
site:sec.gov "two installments" "July 13, 2027"
```

---

## 2. DOV · 2026-11-30

官方主站公告：

<https://www.dovercorporation.com/news/corporate-and-financial-news/post/2026/11/06/dover-declares-regular-quarterly-cash-dividend>

搜索结果摘要已能确认：

```text
$0.525 per share
payable December 15, 2026
record November 30, 2026
declared November 6, 2026
```

但该页对当前出口 IP 返回 **WAF 403**；IR 子域 `investors.dovercorporation.com` 又是 robots 401/403。

结论：

- 主站页确实存在，但直接抓取被 WAF 拒绝；
- 不能靠重试解决；
- 应改走 SEC 8-K / exhibit，或使用已授权的官方新闻稿平台；
- WAF 403 与 robots 要分开记录，不能把整条路径判死。

检索要点：

```text
Dover declares regular quarterly cash dividend November 6 2026
site:sec.gov Dover 8-K dividend November 2026
```

---

## 3. MCD · 2026-12-01

官方新闻稿平台页面（可读，HTTP 200）：

<https://mcdonalds.mediaroom.com/2026-09-17-McDONALDS-MARKS-50-CONSECUTIVE-YEARS-OF-DIVIDEND-INCREASES,-JOINING-THE-RANKS-OF-DIVIDEND-KINGS>

核对：

```text
Sep 17, 2026
$1.93 per share
payable December 15, 2026
record December 1, 2026
SOURCE McDonald's Corporation
```

结论：

- 这是发行人官方新闻稿托管页，不是普通转载；
- 当前 `source_tier`/origin 规则只认 `mcdonalds.com`，把 `mcdonalds.mediaroom.com` 拒了；
- 应按页面 `SOURCE`、公司名、ticker、官方链接确认，而不是只按 host 白名单。

检索要点：

```text
McDonald's dividend December 1 2026
McDonald's marks 50 consecutive years dividend increases
```

---

## 4. BAC · 2026-12-04

官方 newsroom 页面：

<https://newsroom.bankofamerica.com/content/newsroom/press-releases/2026/10/bank-of-america-declares-fourth-quarter-2026-stock-dividends.html>

当前抓取只得到标题/空壳，正文未稳定返回；但 Agent 的 `attributed_release_leads` 已经有：

```text
$0.32
record 2026-12-04
pay 2026-12-24
```

结论：

- 不是“找不到信息”，而是“有 attributed release 但没有升级成 candidate”；
- 需要把已取到完整字段的 attributed release 提升为 `candidate_event`；
- 若正文仍为空，走 SEC 8-K。

检索要点：

```text
Bank of America declares fourth quarter 2026 stock dividends
site:sec.gov Bank of America 8-K October 2026 dividend
```

---

## Agent 工作流改造建议

### 1. 官方来源分类要扩展

当前：

```text
exact registered host -> official
```

应改为：

```text
SEC / issuer main domain / issuer IR
/ issuer-controlled press-release platform (SOURCE + company + ticker)
```

`mediaroom.com` 这类平台必须做发行人归属校验，不能整域放行。

### 2. 来源失败要分级

```text
WAF 403        -> 不重试，改 SEC
robots 401/403 -> 不重试，改 SEC/主站
301 same-origin -> 跟随，最多 3 跳
timeout        -> 重试 1 次或换 1 worker
404            -> 换入口
```

当前把 301 当 `HTTP_ERROR`，把 WAF 403 和 robots 混在一起，导致恢复路径被过早关闭。

### 3. attributed release 升级为 candidate

BAC 已经有完整字段，但只进入 lead 列表。应在字段完整、来源归属确认后直接生成 candidate event，仍走原有 evidence 校验。

### 4. installment 拆事件

DIS 的 `$2.00 payable in two installments of $1.00` 应生成两个事件：

```text
event 1: amount=1.00, record=2026-12-16, pay=2027-01-22
event 2: amount=1.00, record=2027-06-11, pay=2027-07-13
```

不能把 `$2.00` 当作单期金额。

### 5. 搜索排序

优先：

```text
SEC exhibit
issuer main-domain newsroom
issuer IR
issuer-controlled press platform
wire copy (lead only)
```

搜索 query 要包含：

```text
公司法定名 + 公告日 + dividend
"two installments" / "record date" 等原文短语
site:sec.gov
```

### 6. 只影响失败分支

以上都应在 IR/主路径失败后触发；成功路径不增加搜索、模型调用或 prompt token。
