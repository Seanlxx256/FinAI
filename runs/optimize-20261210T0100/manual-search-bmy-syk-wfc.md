# 人工检索验证：BMY / SYK / WFC

目的：验证通用搜索索引能否在不使用人工公司路径的情况下找到目标官方公告。
搜索日期：2026-12-10；只使用“公司名 + 公告日 + dividend”通用查询，不使用已有答案 URL。

## 通用查询模板

```text
"<issuer legal name>" dividend "<Month D, YYYY>"
```

或：

```text
"<issuer legal name>" common stock dividend "<Month D, YYYY>"
```

搜索结果中的官方域名先作为 lead；打开官方页后核对发行人、ticker、公告日、金额、登记日、付款日。

## BMY

查询：

```text
Bristol Myers Squibb dividend September 16 2026
```

官方结果：

<https://investors.bms.com/iframes/press-releases/press-release-details/2026/Bristol-Myers-Squibb-Announces-Dividend-5570c91dc/default.aspx>

核对：

- 公告日：Sep 16, 2026
- 金额：$0.63 per share
- 登记日：October 2, 2026
- 付款日：November 2, 2026
- 普通股面值 $0.10 与每股派息 $0.63 已区分

## SYK

查询：

```text
Stryker dividend August 5 2026
```

官方结果：

<https://investors.stryker.com/press-releases/news-details/2026/Stryker-declares-an-0-88-per-share-quarterly-dividend-cabaf911d/default.aspx>

核对：

- 公告日：08/05/2026
- 金额：$0.88 per share
- 登记日：September 30, 2026
- 付款日：October 30, 2026
- 另有 2026-02-04 同标题旧稿，日期不同，必须排除

## WFC

查询：

```text
Wells Fargo common stock dividend October 27 2026
```

官方结果：

<https://newsroom.wf.com/news-releases/news-details/2026/Wells-Fargo--Company-Announces-Common-Stock-Dividend-0b1bbf11b/default.aspx>

核对：

- 公告日：10/27/2026
- 金额：$0.50 per share
- 登记日：November 6, 2026
- 付款日：December 1, 2026

## 对 Agent 的要求

1. 用 SEC submissions 的法定名，而不是只用 ticker；
2. 查询包含精确公告日；
3. 官方域名候选必须打开原文验证；
4. 通讯社/转载稿只作 lead，不能作为官方证据；
5. 同标题多期公告按公告日、登记日、付款日排除；
6. 不写死任何公司路径，查询词和域名都由通用规则生成。
