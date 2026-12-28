# 2026-12-11 修复记录（补充）

范围：Look Forward 公告日 40 题 / 41 笔参考事件  
模型：`qwen3.5-35b-a3b`（付费）  
记录时间：2026-12-11

---

## 1. 今日结论

上次完整全量 `iter-10-qwen35-paid`：

```text
定位 36/41
读到 33/41
认对 31/41
字段全通过 31/41
```

全量之后继续修复，当前可确认：

```text
36/41 full pass
```

新增/恢复 full 的 6 笔：

```text
JNJ
MCD
SYK
YUM
SCHW
```

其中：

- BKR、GOOGL 已在上次全量中通过；
- JNJ、MCD、SYK、YUM、SCHW 是全量后恢复/新增。

当前仍未通过：

```text
AXP
DOV
LOW 2026-10-21
MA 2026-12-01
MAR
```

---

## 2. 今日修复清单

| # | 修复 | 触发条件 | 案例 | 状态 |
|---|---|---|---|---|
| 1 | 同注册域官方 301 跟随 | 官方子域重定向 | JNJ | ✅ 已通过 |
| 2 | URL 百分号编码归一化 | 路径 `%2C` vs `,` | MCD | ✅ 阶段修复 |
| 3 | 零事件全文 fallback | `rule_events`/`model_events` 都为空 | MCD、SYK、YUM、SCHW | ✅ 已通过 |
| 4 | 同金额重复去重 | 标题+正文重复同一金额 | MCD | ✅ 已通过 |
| 5 | `record ... as of the close of business` | 非标准 record 写法 | SCHW | ✅ 已通过 |
| 6 | `distributed DATE` 付款日 | 非 `payable` 写法 | YUM | ✅ 已通过 |
| 7 | 搜索命中官方文章强制读取 | web search 返回官方 `read_release` | LOW | ⚠️ 读到但未生成 candidate |
| 8 | `dividend-history` 降级为导航 | 无事件 + 存在 news 目录 | MA | ⚠️ 官方目标仍未读到 |
| 9 | host 不得抢占搜索 | 同时存在 host 和 search 恢复 | YUM、LOW | ✅ 搜索已触发 |
| 10 | `investor-news-details` / `press-releases` 文章路径 | 官方新闻路径 | MA | ⚠️ 仍需配合导航 |

---

## 3. JNJ：同注册域官方 301

### 问题

JNJ 目标页：

```text
https://www.jnj.com/media-center/press-releases/johnson-johnson-announces-quarterly-dividend-for-fourth-quarter-2026
```

跳到：

```text
https://www.investor.jnj.com/...
```

原逻辑只跟随同 host 301，跨子域直接失败。

### 修复

`d2d/net.py` 新增：

```text
public_same_site_location()
```

允许：

```text
同注册域
+ HTTPS
+ 非登录/账户路径
+ 目标 host 重新过 robots
```

不改变：

```text
跨站重定向仍拒绝
401/403/robots 仍不重试
```

### 测试

JNJ 完整通过：

```text
amount      = 1.34
record_date = 2026-11-24
pay_date    = 2026-12-08
ex_date     = 2026-11-24
```

字段：

```text
4/4
```

---

## 4. MCD：URL 编码误判

### 问题

实际文档：

```text
.../DIVIDEND-INCREASES,-JOINING...
```

参考 URL：

```text
.../DIVIDEND-INCREASES%2C-JOINING...
```

评分按路径精确匹配，导致：

```text
located = false
read = false
```

### 修复

评分脚本 `url_key()` 增加：

```python
unquote(path)
```

### 测试

MCD 阶段恢复：

```text
定位 ✅
读到 ✅
```

原先被误判为未定位/未读取。

---

## 5. 零事件全文 fallback

### 问题

MCD、SYK、YUM、SCHW 都读到官方文档，但：

```text
rule_events = []
model_events = []
```

普通段落选择没有生成事件。

### 修复位置

`d2d/ai/references.py`

新增：

```text
ReferenceInput.full_text
_fallback_window_fields()
rule_reference_reviews() 的零事件分支
```

### 触发条件

```text
rule_reference_reviews() 正常结果为空
```

已有事件的文档不会进入该分支。

### 逻辑

1. 从完整正文找 `per share` 金额；
2. 以金额为中心重建 declaration 窗口；
3. 先走原有 `_prose_fields`；
4. 如果仍失败，使用 fallback：
   - 同一金额重复出现时按 `(currency, amount)` 去重；
   - 正常 record/pay 正则；
   - `distributed DATE` 付款日；
   - `record as of the close of business on DATE` 记录日；
5. 只有 grounding 检查通过才生成事件。

### 案例结果

| 题目 | amount | record | pay |
|---|---:|---|---|
| MCD | 1.93 | 2026-12-01 | 2026-12-15 |
| SYK | 0.88 | 2026-09-30 | 2026-10-30 |
| YUM | 0.75 | 2026-11-27 | 2026-12-11 |
| SCHW | 0.32 | 2026-11-13 | 2026-11-27 |

四题均 3/3 通过。

---

## 6. SCHW：record date 写法

### 问题

原文：

```text
stockholders of record as of the close of business on November 13, 2026
```

原日期正则不接受：

```text
as of the close of business
```

### 修复

零事件 fallback 增加通用 record 正则：

```text
stockholders/shareholders of record
+ as of
+ the close of business
+ on
+ DATE
```

### 测试

SCHW：

```text
定位 ✅
读到 ✅
认对 ✅
amount      = 0.32
record_date = 2026-11-13
pay_date    = 2026-11-27
```

字段 3/3，已通过。

---

## 7. YUM：`distributed` 付款日

### 问题

原文：

```text
The quarterly cash dividend will be distributed December 11, 2026
```

不是 `payable on`，旧正则没有识别。

### 修复

零事件 fallback 增加：

```text
distributed / paid / payable + DATE
```

### 测试

YUM：

```text
amount      = 0.75
record_date = 2026-11-27
pay_date    = 2026-12-11
```

3/3 通过。

---

## 8. LOW：搜索命中强制读取（部分）

### 问题

历史成功运行 `iter-01-expanded`：

```text
search hit → read_release
```

当前运行：

```text
search hit 已经出现
但没有生成文档
```

### 已加逻辑

`d2d/research_agent.py`：

```text
web_search 后
如果 obs.options 中有官方 read_release
且当前无 candidate
  → forced_spec 优先该 read
```

### 最新测试

日志显示：

```text
step 2: read_release
URL = corporate.lowes.com/newsroom/press-releases/...08-28-26
outcome = no_dividend_evidence
```

说明**确实读了目标页**，但页面没有生成 candidate：

```text
candidate_documents = 0
documents = []
```

### 当前状态

```text
定位 ✅
读到 ❌（动作执行了，但没有文档）
```

因此 LOW 仍未 full pass。

### 下一步

需要定位为什么目标页在：

```text
_candidate()
reviewable()
```

处被拒绝；当前“最小 candidate”分支未生效。

---

## 9. MA：股息历史页降级（部分）

### 问题

历史成功运行读到：

```text
investor.mastercard.com/investor-news/investor-news-details/2026/...
```

当前运行读到：

```text
investor.mastercard.com/stock-information/dividend-history/default.aspx
```

历史页被当成 candidate，导致不再找目标新闻页。

### 已加逻辑

`d2d/research_tools.py`：

```text
dividend-history
+ 存在 /investor-news/ 或 /news/ 索引
  → 不提升 table candidate
  → 将 news 索引作为下一步导航
  → rank 提升到 130
```

另外：

```text
initial_options 中历史页
  → search_archive 导航
  → 不再 reread
```

### 最新测试

MA 的文档仍是：

```text
1. dividend-history
2. mtrustcompany/BizWire attributed release
```

目标官方页仍未进入 documents。

字段来自 attributed release：

```text
amount = 1
pay_date = 2027-02-09
record_date = missing
```

这是 attributed release 的假通过，不是官方目标公告。

### 当前状态

```text
定位 ✅（history 命中）
读到 ❌（目标官方 article 未读）
```

### 下一步

需要把降级逻辑前移到 **initial candidate 生成阶段**：

```text
initial IR capture
  → dividend-history candidate
  → 直接降级为 navigation
```

而不是只在 `initial_options`/`search_archive` 中处理。

---

## 10. 搜索与 host 的优先级

### 问题

之前为了修 AXP/MAR，加了强制 host：

```text
forced_spec = official_host
```

它会绕过 rank，导致：

```text
10 次 host navigate
→ 搜索一次都没执行
```

YUM、LOW 都受影响。

### 修复

只在：

```text
菜单中不存在
target_disclosure_unresolved
official_origin_unavailable
```

时才强制 host。

有搜索恢复选项时，搜索优先。

### 测试

YUM/LOW 的：

```text
web_calls
```

从 0 恢复到正常值，YUM 已能读到官方页。

---

## 11. 已验证通过的案例

| 题目 | 结果 | 说明 |
|---|---|---|
| JNJ | 4/4 | 跨子域 301 |
| MCD | 3/3 | URL 编码 + 零事件 fallback |
| SYK | 3/3 | 零事件 fallback |
| YUM | 3/3 | 零事件 fallback + distributed 付款日 |
| SCHW | 3/3 | record 特殊写法 |

---

## 12. 仍未解决

| 题目 | 当前 | 原因 |
|---|---|---|
| AXP | 定位，未读 | 官方 host 未执行 |
| DOV | 未定位 | WAF/robots，无官方入口 |
| LOW | 定位，未读 | 目标页读到但未生成 candidate |
| MA | 定位，未读官方目标 | history candidate 未前移降级 |
| MAR | 定位，未读 | gcs-web 403，news.marriott 未执行 |

当前：

```text
36/41 full pass
```

---

## 13. 代码与结果文件

### 代码

```text
d2d/net.py
d2d/research_tools.py
d2d/research_agent.py
d2d/ai/references.py
runs/optimize-20261210T0100/score_full_audit.py
```

### 测试结果

```text
runs/optimize-20261210T0100/iter-10-qwen35-paid
runs/optimize-20261210T0100/diag-qwen35-stagefix
runs/optimize-20261210T0100/diag-qwen35-eventfallback
runs/optimize-20261210T0100/diag-qwen35-schw-fixed
runs/optimize-20261210T0100/diag-qwen35-lowma-fixed2
```

### 相关历史文档

```text
docs/look-forward-agent-fixes-20261211.md
```
