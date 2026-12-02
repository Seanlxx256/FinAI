# 美国派息三组对照评估队列

本轮队列包含 8 份 SEC 文件，4 份正例和 4 份负例。正例草案共 5 笔。CSWC 已用于表格修复，转入回归。AAPL、MAIN 和 HRZN 也不纳入本轮队列。JBSS 曾做过纯规则预检，本轮记录其先前的使用情况。[队列和范围](cohort.json)

| 拟签标签 | 文件 |
|---|---|
| 有新派息 | CBC、PVH、WEYS、PSEC |
| 无新派息 | DOCU、NTNX、TSN、JBSS |

PSEC 的同一张表宣告了两笔普通股现金派息，每股均为 0.0350。登记日与支付日分别是 2026-09-28／2026-10-21 和 2026-10-28／2026-11-18。两笔各自保留金额及日期原文偏移。公告内没有直接提供除息日。发行人新闻稿的发布时间和 SEC 接受时间单独记录。[SEC 公告](https://www.sec.gov/Archives/edgar/data/1287032/000128703226000270/a2026-6x30xpsecearningsrel.htm) · [发行人新闻稿](https://www.globenewswire.com/news-release/2026/08/20/3348788/0/en/prospect-capital-announces-june-2026-results.html)

## 复核材料

- [PSEC 证据草案](psec-review.json) 包含表头、行、字段偏移、文件哈希和申报索引。
- [原七份证据草案](../review-draft.json) 中的 CBC、PVH、WEYS、DOCU、NTNX、TSN、JBSS 条目供本轮复核。
- [签核模板](signoff.template.json) 只列本轮八份。审核人确认全文标签，填写审核人、批次、来源和授权信息、保留期限，以及正例的内部证券 ID、币种和适用发布时间。确认枚举齐全后，为正例设 `evaluation_complete: true`。负例确认全文范围后使用 `no_new_dividend`。
- [发现队列](discovery.json) 可以重新入库。正文、索引和 SQLite 队列保存在本地的 `runs/model-local/us-holdout-20261201/`。

## 三组对照

签核使用同一队列和快照目录。先用 `review-pilot` 检查应有 8 份完备签核文件和 5 笔已签事件。若审核结果改变了样本范围，以最终签核结果更新批次说明。

```zsh
# Run from the repository root
LOCAL_DIR="$PWD/runs/model-local/us-holdout-20261201"
EVAL_DIR="$PWD/implementation_handoff/us_holdout_20261201/evaluation"
EVAL_RUN=f3f154bd742adc12348fa40094b34b78e498bf17834fe2648f8d0895d45fbdd3

python3 cli.py us-dividends --db "$LOCAL_DIR/review.sqlite" review-pilot "$EVAL_RUN"
python3 cli.py us-dividends --db "$LOCAL_DIR/review.sqlite" \
  sign-discovery "$EVAL_DIR/signoff.json" --cache "$LOCAL_DIR/snapshots"
python3 cli.py us-dividends --db "$LOCAL_DIR/review.sqlite" review-pilot "$EVAL_RUN"

CA_EVIDENCE_MODEL_ENDPOINT=https://api.openai.com/v1/chat/completions \
CA_EVIDENCE_MODEL_ID=gpt-4.1-mini CA_EVIDENCE_MODEL_PROFILE=chat CA_EVIDENCE_MODEL_TRANSPORT=macos_curl \
python3 cli.py us-dividends --db "$LOCAL_DIR/review.sqlite" \
  evaluate-pilot "$EVAL_RUN" --cache "$LOCAL_DIR/snapshots" \
  --live-model --compare-legacy --max-documents 8
```

真实评估使用终端已有的 `CA_EVIDENCE_MODEL_API_KEY`，最多 16 次请求。报告自动写入 `runs/model-local/evaluate-pilot-*.json`。比较纯规则、新版引用审核和旧版引文提取的漏报、误报、分类变化和 token，保留各组的有效样本数。
