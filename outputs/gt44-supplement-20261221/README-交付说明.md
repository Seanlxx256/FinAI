# GT44 补充交付说明

## 先看什么

- 新公告 GT 候选：`data/ca-announcement-groundtruth-v3.3-gt44-supplement-01.json`
- 新生命周期 GT 候选：`data/ca-lifecycle-groundtruth-v1.3-gt44-supplement-01.json`
- 报告：`reports/ca-gt74/gt44-supplement-01.json`
- 队列：`data/ca-gt74/followup-queue-gt44-01.json`
- 44 条回传：`outputs/gt44-supplement-20261221/return-template-44.filled.json`
- 证据摘录（URL、逐字引用、SHA256、SEC accession）：`outputs/gt44-supplement-20261221/evidence-44.json`
- 节点候选（按公告日期）：`outputs/gt44-supplement-20261221/nodes-44.json`
- 现有节点复核结论：`outputs/gt44-supplement-20261221/existing-node-reviews-44.json`
- 字段修改清单：`outputs/gt44-supplement-20261221/field-changes-44.json`
- 候选补丁：`outputs/gt44-supplement-20261221/candidate-patch-44.json`
- 检索日志：`outputs/gt44-supplement-20261221/search-log-44.json`

## 本次实际改动

- 新增 9 个公告节点（221 → 230）；根事件仍为 191。
- 复核 11 个现有节点：接受/晋级 6，复核确认 3，冲突标记 2。
- 同日修正 0；现有字段值规范化 1。
- 非 ex required 完整 4 个事件；全部 required 完整 3 个事件。
- 父版 v3.2 和冻结评分 GT 未变；历史预测未改；没有重跑 Agent，不输出正确率。

## 重要限制

1. 17 条原公告未披露回购全部保持原 `null` / `NOT_DISCLOSED_AT_ANNOUNCEMENT`。
2. ONIT 6% 与 SPRU $2.70 为已发现的口径/计划冲突，保留为待裁决证据，未用于补齐。
3. 分拆的 `child_ccy`、`child_issuance`；ROC 的 `amount_per_share`；IR 的 `cash_term`；TCBX 的条件现金条款；WAFD 的固定持股比例公式，均需主工作区裁决，未强行填值。
4. 未做 ex_date 专项搜索；仅在已打开文件中明确出现时记录。
5. SEC 全文检索只取第一页（每查询最多 25 条），不是全市场穷尽检索。

## 复核方法

1. 比对 `parent_sha256` 与 `data/ca-announcement-groundtruth-v3.2-required-restored-03.json`。
2. 检查新增节点的 `source.url` 为 SEC 官方链接，且 `review_status=gap_fields_reviewed`。
3. 检查两个冲突节点的 `review_status=requires_adjudication` 并未进入事件累计。
4. 对照 `evidence-44.json` 的逐字引用与原始下载文件。
5. 核对 required 列表未被删减、17 条原公告状态未被改写。
