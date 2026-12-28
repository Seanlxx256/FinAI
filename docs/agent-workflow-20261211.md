# Look Forward Agent 工作流程图与分支说明

日期：2026-12-11  
范围：Look Forward 公告日 40 题 / 41 笔参考事件  
目的：梳理当前 Agent 的完整工作流、所有主要分支、失败处理方式和置信度判定思路。

> 说明：本文同时标注“当前实现”和“建议设计”。当前 benchmark 的 full pass 不等于生产级双源核验。

---

## 1. 总体思路

一句话：

```text
给定 ticker + announcement date
  → 找 primary 来源
  → 读原文
  → 抽事件
  → 核字段
  → 输出 verified / indicative / rejected
```

四个原则：

```text
1. 只接受 primary：官网或 SEC
2. wire / 聚合站只能作为 lead
3. 正常路径优先，失败后才进入 fallback
4. 已有事件不覆盖；零事件才允许新分支
```

---

## 2. 主流程图

```mermaid
flowchart TD
    A["输入: ticker + announcement date"] --> B["读取 registry / CIK / IR home / SEC 身份"]
    B --> C{"身份是否确认?<br/>ticker / CIK / issuer"}
    C -- 否 --> C1["交易所确认 / SEC 年报 website 确认"]
    C1 --> C2{"确认成功?"}
    C2 -- 否 --> C3["停止: identity_unresolved"]
    C2 -- 是 --> D
    C -- 是 --> D["构建初始 action 菜单"]

    D --> D1["官方 IR / official archive"]
    D --> D2["SEC 8-K / 6-K / 8.01 filing"]
    D --> D3["官方站内搜索"]
    D --> D4["web search"]
    D --> D5["SEC 年度文件确认 website"]

    D1 --> E["选择一个 action<br/>rules 或 model planner"]
    D2 --> E
    D3 --> E
    D4 --> E
    D5 --> E

    E --> F["执行网络请求"]
    F --> G{"HTTP / 访问结果"}

    G -- "200 可读" --> H["解析页面 / 抽取链接 / 生成 candidate"]
    G -- "301/302 同源或同注册域" --> G1["跟随，最多 2 跳<br/>目标 host 重新过 robots"]
    G -- "301/302 跨站" --> G2["不自动跟随<br/>作为新来源重新确认"]
    G -- "401/403/robots 拒绝" --> G3["不重试<br/>换官方 host / SEC / 平台"]
    G -- "TLS / timeout / 5xx" --> G4["限次重试 + 退避<br/>熔断该 host"]
    G -- "404 / 空页 / JS shell" --> G5["换路径 / 换来源"]

    G1 --> H
    G3 --> I["fallback 分支"]
    G4 --> I
    G5 --> I
    G2 --> I

    H --> J{"是否得到 primary candidate?"}
    J -- 是 --> K["读取并校验文档"]
    J -- 否 --> I

    I --> I1{"是否还有官方来源?"}
    I1 -- 是 --> I2["官方 host 变体 / 官方 newsroom / Mediaroom"]
    I1 -- 否 --> I3["web search / site search"]
    I3 --> I4{"搜索命中官方 URL?"}
    I4 -- 是 --> K
    I4 -- 否 --> I5["wire / 聚合站 lead"]
    I5 --> I6["记录 lead，不作为证据"]
    I2 --> K

    K --> L["事件抽取"]
    L --> M{"是否已有 rule event?"}
    M -- 是 --> N["字段 grounding"]
    M -- 否 --> O{"context / model 是否给出事件?"}
    O -- 是 --> N
    O -- 否 --> P["零事件 full-text fallback"]
    P --> Q{"fallback 生成事件?"}
    Q -- 是 --> N
    Q -- 否 --> R["标记 indicative / incomplete"]

    N --> S{"字段是否完整且无冲突?"}
    S -- 是 --> T["verified / benchmark full pass"]
    S -- 否 --> U["indicative / conflict / rejected"]

    T --> V["输出事件 + evidence + source tier"]
    U --> V
    R --> V
```

---

## 3. 来源发现与选择

### 3.1 初始来源

```text
registry
  → IR home
  → official archives

SEC 身份
  → CIK
  → SEC-declared website / investorWebsite
  → 8-K / 6-K / 10-Q filing inventory
```

### 3.2 官网和 SEC 的关系

```text
官网 = primary
SEC  = primary
```

不是固定“官网永远先”：

```text
有匹配 8-K/6-K 时，SEC 可能先被选中
没有匹配 filing 时，官网先
官网被 robots/WAF 挡住时，SEC 兜底
```

### 3.3 SEC 接受条件

```text
CIK / ticker 匹配
URL 是真实 SEC Archives 文件
form 为 8-K / 6-K / 10-Q
filing date 在公告窗口内
正文能抽出金额/日期
```

### 3.4 官方托管 host

例如：

```text
marriott.gcs-web.com
mcdonalds.mediaroom.com
```

认定条件：

```text
registry / 官方页面链接
+ 发行人署名
+ 内容与事件匹配
+ 来源层级确认
```

不是：

```text
host 里包含公司名 = 官方
页面写了 SOURCE = 官方
```

---

## 4. 读取阶段的分支

### 4.1 301 / 302

```text
同 host
  → 跟随，最多 2 跳

同注册域官方子域
  → 跟随
  → 目标 host 重新做 robots 检查

跨站
  → 不自动跟随
  → 重新作为来源确认

登录/账户/非 HTTPS
  → 拒绝
```

### 4.2 robots / 401 / 403

```text
不重试
```

原因：

```text
robots 401/403 是策略拒绝
WAF 403 重试通常无效
```

处理：

```text
换官方 host
换 SEC
换官方 newsroom / Mediaroom
换官方 PDF
最后才记录 source_gap
```

### 4.3 TLS / timeout / 5xx

```text
允许有限重试
最多 2 次
退避 0.5s / 1.5s
每 host 熔断
```

不重试：

```text
401/403
robots 拒绝
404
```

### 4.4 分页

```text
同一 host 的 search_archive 最多 1 页
```

避免：

```text
72 页 Mediaroom 目录
→ action budget 耗尽
→ 目标 host 没试
```

---

## 5. 搜索命中与候选

### 5.1 搜索命中官方 URL

```text
host 属于 primary
+ 标题/日期匹配
+ 当前没有 candidate
  → 直接 read_release
```

不允许：

```text
所有搜索结果都直接读
非官方 host 直接读
```

### 5.2 `dividend-history` 页面

当前策略：

```text
history 页面
+ 无事件
+ 存在 /investor-news/ 或 /news/ 链接
  → 不作为公告 candidate
  → 作为导航
  → 读 news 目录
  → 再读 news-details
```

如果 history 页没有 news 链接：

```text
保留旧逻辑：允许 table candidate
```

### 5.3 attributed release

```text
wire / 转载有发行人署名
  → 仍只是 lead
  → 不作为最终答案
```

典型状态：

```text
needs_independent_official_evidence
```

---

## 6. 事件抽取流程

### 6.1 优先级

```text
1. rule events
2. context / model events
3. 零事件 fallback
```

前一层有事件，不进入下一层。

### 6.2 零事件 fallback

只在：

```text
rule_events 为空
且 model_events 为空
```

时执行。

步骤：

```text
完整正文
  → 找 per share 金额
  → 重建 declaration 窗口
  → 原有 _prose_fields
  → 失败则 fallback:
      - 同金额重复去重
      - record as of the close of business
      - distributed / paid / payable 付款日
      - grounding 校验
```

### 6.3 证券类别

```text
common stock
preferred stock
depositary shares
```

规则：

```text
目标事件只接受 common
preferred / depositary 不能混入 common
同一文档可拆多事件
```

### 6.4 日期角色

```text
announcement_date
record_date
pay_date
ex_date
```

每个字段必须有：

```text
value
quote
span
source
```

不能只给日期值，不给原文依据。

---

## 7. 字段核验与冲突

### 7.1 字段级检查

| 字段 | 检查 |
|---|---|
| amount | 金额、币种、per share、证券类别 |
| currency | 美元/加元等 |
| record_date | `record / as of / close of business` |
| pay_date | `payable / paid / distributed` |
| ex_date | `ex-dividend` |
| component | regular / special / supplemental |

### 7.2 冲突处理

```text
官网和 SEC 不一致
  → 标记 conflict
  → 不静默选一个
  → 检查更正/修订/不同期次
```

冲突类型：

```text
金额不同
record/pay 不同
期次不同
普通股/优先股不同
```

---

## 8. 置信度设计

> 当前 benchmark 只要求一个 primary 来源字段通过；下面是建议的生产级设计。

### V2：强核验

```text
两个 primary 一致
例如官网 + SEC
或官网 + 交易所/付款代理
+ 字段完整
+ 无冲突
+ 日期/期次一致
```

### V1：单源核验

```text
一个 tier 1 来源
+ 所有字段有 quote/span
+ 事件身份明确
+ 无歧义
```

### I：Indicative

```text
tier 1 但字段不完整
或 tier 2 attributed release
或日期/期次有歧义
或只有一个非官方转载
```

### R：Rejected

```text
tier 3
wire 转载
无法定位发行人或 SEC
```

### 当前 benchmark 与生产 verify 的差别

```text
benchmark:
  一个 primary 渠道字段全对 = full pass

生产:
  单源 primary = V1
  双源一致 = V2
  wire = I
  冲突 = conflict
```

---

## 9. 失败决策矩阵

| 问题 | 判定 | 动作 | 禁止 |
|---|---|---|---|
| 301 同源/同注册域 | 可跟随 | 最多 2 跳 + 目标 robots | 跨站自动跟随 |
| 301 跨站 | 来源未确认 | 作为新来源重新确认 | 直接抓取 |
| robots 401/403 | 永久拒绝 | 换 host/SEC/平台 | 重试 |
| WAF 403 | 永久拒绝 | 换官方 PDF/CDN/API | 重试 |
| TLS/timeout/5xx | 瞬态 | 最多 2 次 + 退避 | 无限重试 |
| 404 | 路径错误 | 换路径/来源 | 同 URL 重试 |
| 页面 JS shell | 渲染不完整 | 找 PDF/API/原文 | 当正文 |
| 搜索无结果 | 查询问题 | 换 query / site 查询 | 重复同一 query |
| 搜索命中官方 URL | 可读候选 | 直接 read_release | 读 wire |
| history 页面 | 导航/补字段 | 找 news 目录 | 当公告候选 |
| 读到但无事件 | 抽取问题 | 零事件 fallback | 覆盖已有事件 |
| 字段冲突 | 不确定 | 标 conflict | 静默选一个 |
| 预算用完 | 资源限制 | 只允许 read-only | 继续导航 |
| 目标不在窗口 | 期次错误 | 不生成事件 | 用旧稿 |

---

## 10. 当前实现状态

### 已通过

```text
JNJ
MCD
SYK
YUM
SCHW
BKR
GOOGL
```

其中：

- JNJ：同注册域 301；
- MCD：URL 编码 + 零事件 fallback；
- SYK：零事件 fallback；
- YUM：零事件 fallback + distributed 付款日；
- SCHW：record 特殊写法；
- BKR：declaration 段落回退；
- GOOGL：preferred/common 作用域 + common 日期合并。

### 当前总计

```text
36/41 full pass
```

### 仍未通过

```text
AXP
DOV
LOW 2026-10-21
MA 2026-12-01
MAR
```

### 部分恢复但未 full

| 题目 | 现状 |
|---|---|
| LOW | 已读目标页，但未生成 candidate |
| MA | 官方目标未读，attributed release 假通过 |

---

## 11. 代码地图

| 模块 | 职责 |
|---|---|
| `d2d/research_agent.py` | observe/plan/act、菜单、fallback、预算 |
| `d2d/us_discovery.py` | 初始发现、candidate 生成 |
| `d2d/research_tools.py` | 页面解析、SEC 读取、history 导航 |
| `d2d/net.py` | HTTP、301、重试、robots 集成 |
| `d2d/robots.py` | robots 获取与策略 |
| `d2d/ai/references.py` | 段落选择、事件规则、零事件 fallback |
| `d2d/research_resolution.py` | 候选事件、installment、attributed release |
| `d2d/disclosure_search.py` | web search、search hit → option |
| `d2d/source_tier.py` | primary / wire / aggregator 分层 |

---

## 12. 总体判断

```text
主路径：
  官网 + SEC 双入口
  → 一个 primary 完整事件即可 full pass

失败路径：
  robots/403 → 不重试，换官方来源
  TLS/timeout → 限次重试
  301 → 同域跟随，跨域重新确认
  分页 → 每 host 1 页
  搜索 → 官方命中直接读
  history → 导航，不当公告
  零事件 → full-text fallback

生产 verify：
  单源 = V1
  双源 = V2
  attributed = I
  wire = rejected
```

当前仍需补的核心：

```text
1. LOW: 目标页已读，但 candidate 生成失败
2. MA: initial candidate 阶段未把 history 降级
3. AXP/MAR: 官方 host 未执行
4. DOV: 官方入口不可达
```
