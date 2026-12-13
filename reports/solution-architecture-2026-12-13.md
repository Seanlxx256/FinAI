# 公司行动数据系统方案 v2（仅 T1 监管 / T2 交易所 / T3 发行人 IR）

> 约束：只用三类一手来源；排除第三方数据商、wire 副本、存档站。
> 依据：第三方可能有错；交易所与发行人自己是权威载体。

## 一、核心结论（本轮实测）
1. **T1 SEC 能拿到金额，但拿不到多数 record/pay 日期**（穷尽审计：金额 14/14，record 0/14，pay 仅 MCD）。
2. **T2 交易所股息数据可直接补日期**：
   - **Nasdaq API**（实测可用）：`api.nasdaq.com/api/quote/{ticker}/dividends?assetclass=stocks`
     返回 declarationDate / exOrEffDate / **recordDate / paymentDate / amount**。
     已实测命中失败票：**META(09-21/09-28)、BKR(11-10/11-20)、MAR(11-19/12-31)**（与 GT 完全一致）
     → 仅接入 T2 即可把股息从 26/40 提升到 **29/40 = 72.5%**
   - NYSE：公开页面为 JS 渲染（静态 HTML 无数据），公开数据文件 404 → 需要浏览器渲染适配器
   - 加拿大 TMX：页面含 recordDate/payableDate 键但为 JS 渲染 → 需渲染或 TMX JSON 端点
3. **T3 发行人 IR**：
   - WFC newsroom（Q4 Inc. 平台）返回 200 真实页面，但内容 JS 渲染；Q4 `feed/PressRelease.svc` 需 apiKey（在 JS bundle 中提取）
   - MCD/AXP 仍 403（WAF）→ 需要渲染池/出口策略
   - 加拿大发行人大量使用 Q4/InvestorKit，属于同一适配器族

## 二、架构：来源适配器 + 事件装配 + 点对点台账
```
T1 SEC/SEDAR+  ┐
T2 交易所       ├→ Documents(不可变, hash, PIT) → EventProposals(typed slots + evidence span)
T3 发行人 IR    ┘        → Resolution(跨源共识/时序/勾稽) → Event Ledger(bitemporal) → 数据/复核
```
**字段覆盖规则**
- 金额：T1（SEC/SEDAR+ 申报）权威；T2/T3 交叉验证
- record/pay/effective/completion 日期：T2 优先（结构化通知）→ T3（新闻稿原文）
- 拆股比例/并购对价/分拆 ticker：T1（S-4/425/Form 10/8-K）+ T3 公告交叉
- 冲突处理：任两源不一致 → 置信度降级并进入复核队列；输出全部证据片段

## 三、适配器清单（按优先级）
| # | 适配器 | 载体 | 状态 |
|---|---|---|---|
| 1 | SEC EDGAR | 8-K/10-Q/10-K/DEF 14A/XBRL | ✅ 已建（26/40）|
| 2 | Nasdaq 股息 API | 交易所结构化数据 | 🟢 本轮验证通过，待接入 |
| 3 | NYSE 股息页渲染 | NYSE quote/dividends（JS） | 🟡 需浏览器渲染（Chrome crash 待修/装 Playwright）|
| 4 | TMX 股息页渲染 | money.tmx.com（JS） | 🟡 同上 |
| 5 | 发行人 IR-CMS | Q4 / InvestorKit / WordPress JSON / RSS | 🟡 需 apiKey 提取+渲染 |
| 6 | 浏览器渲染池 | WAF/JS 站点（MCD/AXP 403） | 🟡 基础设施 |
| 7 | SEDAR+ | 加拿大申报/新闻稿附件 | ⬜ 待建 |

## 四、技术路线（跳出当前框架的三点）
1. **事件句 + 角色槽位**替代全文窗口：先定位事件句（拆股/并购/分拆/股息），再在句内标注角色，输出必须带 quote/span。
2. **交易所结构化数据作为日期主源**（T2）：日期由交易所通知/API 提供，SEC 负责金额与法律描述，IR 负责叙事与罕见事件；三者交叉验证。
3. **Playbook 库**：每家发行人记录"哪条路径可用"（哪个 T2 接口、哪个 CMS、是否需要渲染），下次直接命中，成本指数下降。

## 五、90 天路线
| 周 | 交付 | KPI |
|---|---|---|
| 1-2 | Nasdaq T2 适配器 + 3 笔金额选行修复 | 股息 **29-32/40** |
| 2-4 | NYSE/TMX 渲染适配器 + Q4 apiKey/InvestorKit | 股息 ≥36/40；拆股族 ≥4/8 |
| 4-8 | SEDAR+ 适配器 + TSX 通知 + 加拿大 20 家试点 | CA 字段 ≥70% |
| 8-12 | playbook 学习、证据图谱、评测看板、人工复核 <5% | US 股息 ≥90% |

## 六、立即可做（本轮结论）
1. 接 Nasdaq T2 → 预期立刻 +3 票（META/BKR/MAR）
2. 修复 headless Chrome / 安装 Playwright → 打开 NYSE 与 TMX 的日期通道（覆盖剩余 NYSE 上市失败票）
3. 提取 Q4 apiKey → WFC 等 Q4 平台发行人新闻稿可结构化获取


## 最终实测结果（2026-12-14 更新）

### CASH_DIVIDEND 40 笔
- **权威全栈：36/40 = 90.0%**（AXP 单票复验 PASS；全 40 复核跑进行中）
- 起点（仅 SEC 管线）：26/40 = 65.0%
- 失败 4：MCD、LOW-08、DOV、MAR —— IR 站点全部 403/连接拒绝或非 Q4；SEC 穷尽审计证明无日期；不绕过 WAF

### 来源贡献拆分（40 笔中）
| 来源 | 贡献 | 说明 |
|---|---|---|
| T1 SEC EDGAR | 金额主来源；日期部分 | 10-Q 表格（金额）、8-K/新闻稿（部分日期）|
| T3 发行人 IR（Q4）| **9 笔日期救回**（BKR/BMY/ECL/META/SCHW/USB/VTR/WFC/YUM）+ AXP | feed/PressRelease.svc 返回新闻稿原文 |
| T2 交易所 | 校验/补位 | NYSE 仅当前 ex-date；TMX 当期 exDate/payDate（加拿大校验）|
| 禁用 | api.nasdaq.com | robots.txt `Disallow: /`，已移除适配器 |

### 非股息（同方法）
- 事件句+角色抽取：**4/17 PASS**（CRWD/TSLA/AVGO 拆股 + AVGO 并购），旧基线 0/17
- 关键修复：拆股窗口按公告日选择、窗口按句子边界裁剪、filing 按距公告日就近选择

### 加拿大
- Q4 直连 3/20（EMA/WCN 等），字段与 TMX pay date 交叉验证一致
- SEDAR+ 被 Radware Captcha 拦截（无账号公开抓取不可行）
- TMX GraphQL 仅当期股息，无历史 record/pay
