# SPECIAL_CASH_DIVIDEND Ground Truth Freeze — 2026-12-15

## Files

- `data/ca-special-dividend-candidates-20261215.json`
- `data/ca-special-dividend-groundtruth-20261215.json`
- `data/ca-special-dividend-groundtruth-20261215.sha256`

## Freeze

```text
schema_version: ca-special-cash-groundtruth-v1
dataset_status: frozen
frozen_at: 2026-12-15
reference_count: 20
content_sha256: ea2f70c1523cb572ddc21692aae62539a7c23eec9c39577b85baa780d52b4ddd
```

## Events

```text
BGSF RELI SSY NBY VGAS GNTY UUU TDG INDV FF
ABIO TCPC COST FIZZ CWT EVI SWI SIGA ETD ORI
```

## Status

```text
frozen                  7
partial_not_disclosed  13
```

全部 13 条 partial 都是同一个原因：

```text
ex_date not disclosed at announcement
```

没有编造 ex-date。

## Corrections made

- BGSF、FF、ABIO 使用首发公告日期；
- 使用后续官方更新补齐 ex-date 的字段记录在 `field_sources`；
- SIGA 的 record/payment 来自后续 10-Q，记录 `field_as_of`；
- FIZZ 的支付日为 “on or before 2024-07-24”，标记 `payment_date_status=on_or_before`；
- INDV 的支付日为 merger closing 后的预计日期，标记 `payment_date_status=anticipated`；
- ABIO 首发日为 estimated $1.59，最终 $1.613 记录在 `final_amount_per_share`；
- WAT、JWN、PCH、CCFN 不是发行人自身的已宣布 special cash dividend，已剔除；
- OUT、RYN、ELME 分别是混合现金/股票、混合股息或清算分配，不属于纯 special cash dividend，已剔除；
- 新增 FIZZ、CWT、EVI、SWI、SIGA、ETD、ORI，补足 20 条。

## Date relation

```text
SAME_DAY       18
ISSUER_FIRST    2
```

两个 ISSUER_FIRST 为 RELI 和 FIZZ 的发行日早于 SEC filing 日。
