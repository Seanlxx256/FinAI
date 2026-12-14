# Look Forward 公告日 Agent 修复说明

日期：2026-12-11  
范围：Look Forward 公告日 40 题 / 41 笔参考事件  
目标：用 `ticker + announcement date` 联网定位官方公告、读取原文、匹配参考事件并核对字段；参考答案只用于运行后评分。

---

## 1. 结论摘要

最初专用基线：

```text
定位 18/41，读到 18/41，认对 16/41，字段全通过 16/41
```

最终完整 41 题（受免费额度 403 限制）：

```text
定位 32/41，读到 29/41，认对 27/41，字段全通过 26/41
```

相对最初基线：

```text
定位 +14，读到 +11，认对 +11，字段 +10
```

历史最好阶段并集（跨全量、定向、单题运行，不代表单次成绩）：

```text
定位 40/41，读到 37/41，认对 34/41，字段全通过 32/41
```

最后一轮完整运行有 52 次 `http_403`（百炼免费额度耗尽），因此 **27/41 不是额度充足时的上限**。

---

## 2. 原来的问题

### 2.1 Qwen Turbo 返回伪造 URL

Agent 原来使用 Chat Completions 的 `qwen_chat_turbo`。它虽然触发了搜索，但返回的是模型正文里的 `results`，不是搜索后端返回的结构化来源。

BMY 的实际审计记录：

```text
查询：
BMY BRISTOL MYERS SQUIBB dividend September 16 2026 official release

Qwen 返回：
rank 1: https://news.bms.com/press-releases/detail/1234/bristol-myers-squibb-announces-dividend
rank 2: https://www.businesswire.com/...
```

`detail/1234` 是模型拼出来的假路径，实际 301 后 404。

真正官方页：

```text
https://investors.bms.com/iframes/press-releases/press-release-details/2026/
Bristol-Myers-Squibb-Announces-Dividend-5570c91dc/default.aspx
```

### 2.2 搜索结果不能直接当官方证据

搜索会返回：

- 发行人官方页；
- IR 托管商页面（`gcs-web.com`、`mediaroom.com`、Q4）；
- 通讯社/聚合站（PRNewswire、Yahoo、Morningstar 等）。

原逻辑只按“已登记 host”或单一根域判断，导致：

- `news.marriott.com` 这类官方新闻室被拒；
- `mcdonalds.mediaroom.com` 被拒；
- `www.jnj.com` 与 `investor.jnj.com` 被视为不同来源；
- `ir.americanexpress.com` 没有被尝试。

### 2.3 官方 IR 不可读后没有换官方 host

典型错误：

```text
marriott.gcs-web.com       robots 401/403
investors.dovercorporation.com  robots 401/403
www.dovercorporation.com   WAF 403
corporate.mcdonalds.com    robots 全站禁止
```

原来的恢复路径容易在同一个 host 或同一类 URL 上重复，没有系统性地尝试：

```text
www.<root>
ir.<root>
investor.<root>
news.<root>
about.<root>
```

### 2.4 日期与期次混淆

SYK 的搜索会同时命中：

- 2026-02-04 同标题旧稿；
- 2026-08-05 目标稿。

如果查询只有 ticker 或没有精确日期，就会读错期次。  
必须用公告日、登记日、付款日排除旧稿。

### 2.5 上下文模型已经读到事件，但没有进入候选

NEE 的页面正文里已经有：

```text
dividend of $0.6232 per share
record Nov. 27, 2026
pay Dec. 15, 2026
```

但上下文复核结果只被记为“线索”，没有转成 `model_event`，所以不参与评分。

### 2.6 金额写法不全

已发现两类漏解析：

1. `one dollar and 25 cents ($1.25) per share`（文字+数字混写）；
2. `cash dividend for the fourth quarter of 2026 of $1.34 per share`（季度描述夹在中间）。

旧正则分别漏掉这两类，导致 LOW、JNJ 无法生成完整事件。

### 2.7 两期派息被当成一笔

DIS 原文：

```text
dividend of $2.00 per share, payable in two installments of $1.00 per share
on January 22, 2027 (record date December 16, 2026)
and on July 13, 2027 (record date June 11, 2027)
```

旧逻辑把 `$2.00` 当成单期金额，导致：

- 第一笔金额错误；
- 第二笔事件没有生成。

### 2.8 已取得的 attributed release 没有升级为候选

BAC 已经取到：

```text
$0.32
record 2026-12-04
pay 2026-12-24
```

但只进入 `attributed_release_leads`，没有进入 `candidate_event`，所以不算“认对”。

### 2.9 预算被分页耗尽

Mediaroom 新闻目录有大量分页：

```text
/news-releases?l=10&o=10
/news-releases?l=10&o=20
/news-releases?l=10&o=30
...
```

每次翻页都是一次 `search_archive` action。  
AXP 曾出现：

```text
72 页目录
→ action_budget 用完
→ ir.americanexpress.com 还没尝试
```

---

## 3. 修复总览

| 问题 | 修复 | 主要文件 |
|---|---|---|
| 模型伪造 URL | 改用 Responses `web_search` 的结构化 sources | `d2d/ai/client.py` |
| 搜索 query 只有 ticker | 法定名 + 精确公告日 + dividend | `d2d/research_agent.py` |
| 官方 host 不完整 | 增加 `www/ir/investor/news/about` 变体 | `d2d/research_agent.py` |
| 已登记 host 不接受 | 同根域、官方 host 变体、官方新闻平台准入 | `d2d/research_agent.py` |
| NEE 上下文事件丢失 | 上下文提案转候选事件 | `d2d/research_resolution.py` |
| LOW 文字金额 | 支持 words + digits 混合金额 | `d2d/ai/dividend_terms.py` |
| JNJ 季度金额 | 新增 `dividend for the fourth quarter of YYYY of $X per share` | `d2d/ai/dividend_terms.py` |
| DIS 两期派息 | installment 拆分 | `d2d/research_resolution.py` |
| BAC attributed release 未用 | 升级为 candidate | `d2d/research_resolution.py` |
| 分页耗尽预算 | 同一 host archive 最多 1 页 | `d2d/research_agent.py` |
| 找到 link 但读不到 | 额外 read-only 预算，host 打开后强制读文章 | `d2d/research_agent.py` |

---

## 4. 一步步修复过程

### Step 1：先确认“搜索是否真的返回了 URL”

BMY 的审计日志显示：

- query 正确；
- Qwen 触发了 web search；
- 但返回的 `detail/1234` 实际 404。

因此第一步不是改 query，而是改“URL 来源”：

- 不再信任 Chat Completions 的模型正文；
- 优先读取 provider 的 `search_info.search_results`；
- 如果使用 Responses，读取 `web_search_call.action.sources`。

### Step 2：切换 Responses 搜索

使用：

```json
{
  "tools": [{"type": "web_search"}]
}
```

并解析：

```text
output[].type == "web_search_call"
output[].action.sources[].url
```

BMY 的 Responses 探针返回了真实官方 URL：

```text
https://news.bms.com/news/corporate-financial/2026/
Bristol-Myers-Squibb-Announces-Dividend-b1c83a522/default.aspx
```

同时包含：

```text
https://investors.bms.com/iframes/press-releases/...
```

这说明 provider 能返回真实来源，问题在解析链路。

### Step 3：把 query 改成“法定名 + 日期”

从：

```text
BMY dividend
```

改为：

```text
BRISTOL MYERS SQUIBB dividend September 16 2026 official release
```

这样才避免只命中 BusinessWire 或旧期次。

### Step 4：建立失败后的换路逻辑

正常路径：

```text
IR / SEC / 官方 archive
```

失败后才进入：

```text
1. 同一发行人的官方 host 变体
2. 官方新闻平台
3. site:sec.gov
4. 通讯社 lead 反查
```

这段逻辑只在 `not known` / 主路径失败后执行，避免影响成功路径。

### Step 5：补上下文事件

`context_proposal_event()`：

- 只接受 `kind=current`；
- 金额 + 登记日/付款日；
- 每个字段必须有 quote + span；
- 通过原有 span 校验；
- 生成 research candidate，不直接给 VERIFIED。

NEE 修复后：

```text
1/1 事件，3/3 字段
```

### Step 6：补文字金额和季度金额

#### LOW

原文：

```text
one dollar and 25 cents ($1.25) per share
```

修复：

- `_DUAL_RATE` 允许数字混在 words 中；
- `_written_dollars()` 支持 `one dollar and 25 cents` 这类写法；
- 仍要求文字金额与括号内数字一致。

#### JNJ

原文：

```text
cash dividend for the fourth quarter of 2026 of $1.34 per share
```

原 `AMOUNT_RX` 不能跨过 `for the fourth quarter of 2026`。  
新增 `_PERIOD_RATE` 后：

```text
scan_rates rates = 1
amount = 1.34
```

JNJ 修复后：

```text
定位 1/1，读到 1/1，认对 1/1，字段 4/4
```

### Step 7：拆 installment

`context_proposal_events()` 识别：

```text
two installments of $1.00
on DATE (record date DATE)
and on DATE (record date DATE)
```

DIS 现在生成两个事件：

实际字段：

```text
event 1: amount=1.00, record=2026-12-16, pay=2027-01-22
event 2: amount=1.00, record=2027-06-11, pay=2027-07-13
```

两笔均通过。

### Step 8：升级 attributed release

BAC 的 `attributed_release_leads` 已经有完整字段。  
`build_cases()` 现在会把字段完整、来源归属明确的 attributed release 转成 candidate document，再走原有 evidence 校验。

BAC 修复后：

```text
3/3 字段通过
```

### Step 9：控制预算

已加入：

- 同一 host `search_archive` 最多 1 页；
- host 候选 rank 提高；
- `max_actions` 用完后允许最多 2 次额外 read；
- host 根目录返回文章后，强制直接 `read_release`。

目的：避免：

```text
找到 link
→ 分页 / 菜单 / 预算
→ 文章没读
```

---

## 5. 关键案例

### BMY：伪造 URL

错误路径：

```text
news.bms.com/press-releases/detail/1234/...
```

真实路径：

```text
investors.bms.com/iframes/press-releases/.../5570c91dc/...
```

修复后 BMY 通过。

### SYK：旧期次

搜索可能返回 2026-02-04 同标题旧稿。  
使用法定名 + `August 5 2026` 后拿到：

```text
investors.stryker.com/press-releases/news-details/2026/
Stryker-declares-an-0-88-per-share-quarterly-dividend-cabaf911d/default.aspx
```

修复后通过。

### WFC / YUM：IR 可读

官方页：

```text
newsroom.wf.com/.../Wells-Fargo--Company-Announces-Common-Stock-Dividend...
investors.yum.com/.../Yum-Brands-Inc--Declares-Quarterly-Dividend-of-0-75-Per-Share...
```

两题在定向运行中字段 3/3 通过。

### DIS：两期派息

同一公告拆成两个事件，两笔字段全通过。

### MCD：官方新闻平台

原逻辑只认 `mcdonalds.com`，拒绝：

```text
mcdonalds.mediaroom.com/2026-09-17-McDONALDS-MARKS-50-CONSECUTIVE...
```

该页带：

```text
SOURCE McDonald's Corporation
Sep 17, 2026
$1.93
record Dec 1
pay Dec 15
```

加入官方新闻平台准入后通过。

### BAC：attributed release

完整字段已有，但原来只在 lead 列表。  
升级为 candidate 后通过。

### JNJ：季度金额

`$1.34 for the fourth quarter of 2026` 修复后通过。

### NEE：上下文事件

上下文模型已读到的字段原被丢成提示；转为候选后通过。

---

## 6. 当前仍未解决

### AXP

手工找到可读官方页：

```text
https://ir.americanexpress.com/news/investor-relations-news/
investor-relations-news-details/2026/American-Express-Declares-Regular-Quarterly-Dividend...
```

Agent 仍在 `americanexpress.mediaroom.com` 或错误 host 上打转，`ir.americanexpress.com` 没有真正执行。

### MAR

手工找到可读官方页：

```text
https://news.marriott.com/news/2026/11/05/
marriott-international-declares-quarterly-cash-dividend
```

Agent 搜索结果主要返回：

```text
marriott.gcs-web.com  → robots 401/403
```

`news.marriott.com` 没有进入执行。

### DOV

官方主站：

```text
dovercorporation.com
```

被 WAF 403；IR 子域 robots 401/403；没有 11-06 的 SEC 8-K；只有 PRNewswire 转载稿，不能作为官方证据。

### 额度 403

最终完整运行出现 52 次：

```text
AllocationQuota.FreeTierOnly
```

这不是代码错误，是百炼免费额度耗尽。  
需要充值、关闭“仅免费额度”，或换有额度的模型/账号。

---

## 7. 运行方式

### 完整 41 题

```powershell
python runs/optimize-20261210T0100/run41.py `
  --name iter-final `
  --models qwen3.8-27b,deepseek-v4.1-flash `
  --workers 2 `
  --profile qwen_chat `
  --transport windows_curl `
  --web-search openai `
  --max-model-calls 6 `
  --max-model-tokens 40000 `
  --planner-max-calls 2 `
  --planner-max-tokens 22000 `
  --max-actions 18 `
  --max-seconds 300 `
  --rounds 2
```

### 单题诊断

```powershell
--only ann-jnj-2026-10-13
```

### 注意

- 不要使用 `qwen_chat_turbo` 作为最终搜索来源；
- 使用 `qwen_chat`，让 `web_search_client()` 选择 Responses；
- 搜索 provider 必须返回结构化来源；
- 不要把模型正文 URL 当官方证据；
- 不要把 PRNewswire/通讯社稿直接当官方原文。

---

## 8. 结果文件

最新完整运行：

```text
E:\work\_UBS\combined-ca\runs\optimize-20261210T0100\iter-09-final-full
```

关键文件：

```text
score.json
验收报告.md
tasks.json
reference_answers.json
逐题目录/
```

历史最好阶段汇总：

```text
E:\work\_UBS\combined-ca\runs\optimize-20261210T0100\best-stage-summary.md
```

手工检索记录：

```text
E:\work\_UBS\combined-ca\runs\optimize-20261210T0100\manual-search-bmy-syk-wfc.md
E:\work\_UBS\combined-ca\runs\optimize-20261210T0100\manual-search-4.md
E:\work\_UBS\combined-ca\runs\optimize-20261210T0100\manual-search-three.md
```
