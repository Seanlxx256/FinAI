# CA 调研攻关交接状态（2026-12-10 17:15）

## 已达成
- **TSLA 拆股 4/4 PASS**：首个非股息 CA 类型通过（段落锚定 + 最近标签 ≤150 字符）
- 拆股比例抽取：CRWD/TSLA/AVGO 等正确
- 股息主判：26/40 = 65%（权威全跑 /tmp/final40c，SEC 穷尽审计确认上限）
- 方法论固化：reports/ca-field-design.md、data/ca-field-schema.json、reports/lessons-2026-12-10.md

## 当前基线（tools/run_other_ca.py）
CRWD 3/4 | TSLA 4/4 PASS | ANET 0/4 | NVDA 0/4 | AVGO 1/3 | APH 1/3
MERGER 0-1/3 | SPIN_OFF 0-1/3 | OTHER 0/1

## 下一步（按顺序）
1. CRWD 只差 1 字段：打印其 8-K 原文（已知含 "On June 3, 2026 announced ... stockholder of record at
   the close of business on June 25, 2026 (the "record date") ... after the close of business on July 1,
   2026, three additional shares ... trading ... split-adjusted basis on July 2"），逐句归类核对
2. ANET/NVDA 0/4：打印各自的拆股段落，确认数据在哪个 filing（可能 S-4/DEF 14A/8-K 附件）
3. MERGER：复用同一方法锚定 "acquisition of X ... for $N million ... completed on DATE"
4. SPIN_OFF：Form 10/10-12B + 8-K 2.01 锚定 "distribution of X shares ... on DATE"
5. 全 61 汇总表：扩展 tools/result_table.py 支持非股息 family（GT 字段动态取 event_versions）

## 关键文件
- tools/run_other_ca.py（非股息管线）
- reports/other-ca-baseline.csv（字段级明细，含每字段 gt/agent/ok）
- reports/evidence/*.json（股息失败票取证）
- tools/gt_sec_exhaustive.py（无窗口无上限 SEC 定位）

## 2h 任务收尾（17:35）
- 最后一次尝试（后置标签距离 200→40）导致回归：TSLA 4/4→3/4、CRWD 3/4→2/4，**已回退**
- 稳定成果：**TSLA 拆股 4/4 PASS**（唯一非股息 PASS）
- 经验：后置标签不能用固定小惩罚，需与该句主语（announced/approved）绑定；单纯调距离会污染其他日期字段
- 建议下一轮：为每个 family 写"事件句正则 + 句内角色抽取"，而不是全文窗口 + 最近距离
