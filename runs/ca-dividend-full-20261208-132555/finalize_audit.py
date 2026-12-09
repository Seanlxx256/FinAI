
"""Combine the first live audit and any retry without duplicating evaluation denominators."""
from collections import Counter
import csv
import json
from pathlib import Path
import subprocess
import sys

BASE=Path(__file__).resolve().parent
ROOT=BASE.parents[1]
source=(BASE/"summary.json")
initial=json.loads(source.read_bytes())
retry_dir=ROOT/"runs"/"ca-dividend-low-retry-20261208-144404"
retry = json.loads(subprocess.check_output(
    [sys.executable, str(retry_dir/"score_full_audit.py")], cwd=ROOT))
actions={r["task"]["id"]:r for r in retry["tasks"] if r.get("execution")}
effective={}
for row in initial["tasks"]:
    case=row["task"]["id"]
    corrected=actions.get(case)
    if corrected and corrected["finished"]:
        effective[case]=dict(corrected, result_directory=str(retry_dir.name))
    else:
        effective[case]=dict(row, result_directory=str(BASE.name))
    if corrected:
        effective[case]["retry_state"]=corrected["execution"]


def metrics(rows):
    results=[r for row in rows if row["finished"] for r in row["references"]]
    fields=[f for r in results for f in (r["field_result"] or {}).get("fields",{}).values()]
    checked=Counter(f["outcome"] for f in fields)
    return dict(tasks=len(rows),completed=sum(r["finished"] for r in rows),
                references=sum(len(r["references"]) for r in rows),scored=len(results),
                located=sum(r["located_source"] for r in results),read=sum(r["read_source"] for r in results),
                found=sum(r["found_event"] for r in results),gpt_exact_links=sum(r["reference_link_in_gpt_hits"] for r in results),
                paired_fields=len(fields),correct_fields=checked["pass"],fields_outcomes=dict(checked),
                field_denominator=sum(len(r["expected_fields"]) for r in results),
                complete_events=sum(bool((r["field_result"] or {}).get("fields")) and
                                    all(x["outcome"]=="pass" for x in r["field_result"]["fields"].values())
                                    for r in results),
                extras=sum(r["nonmatched_candidate_groups"] for r in rows))

groups={
    "公告日主评分":[r for r in effective.values() if r["task"]["type"]=="ann"],
    "公告日待复核":[r for r in effective.values() if r["task"]["type"]=="ann-review"],
    "已到期付款日":[r for r in effective.values() if r["task"]["type"]=="pay" and not r["task"]["prospective"]],
    "未来计划付款日":[r for r in effective.values() if r["task"]["type"]=="pay" and r["task"]["prospective"]],
}
by_group={k:metrics(v) for k,v in groups.items()}
all_rows=list(effective.values())
base_and_retry=[*initial["tasks"], *(r for r in retry["tasks"] if r.get("execution"))]
operations={}
for row in base_and_retry:
    for u in row["gpt"]:
        operation = u["operation"]
        if operation not in {"find_official_disclosures", "inspect_declaration_context", "choose_next_tool"}:
            operation = "其他模型操作"
        op=operations.setdefault(operation, Counter())
        op["requests"]+=1
        if u["input_basis"]=="reported" and u["input_tokens"] is not None:
            op["input"]+=u["input_tokens"]
        if u["output_basis"]=="reported" and u["output_tokens"] is not None:
            op["output"]+=u["output_tokens"]
        if u["input_basis"]!="reported" or u["output_basis"]!="reported" or u["input_tokens"] is None or u["output_tokens"] is None:
            op["incomplete_receipts"]+=1
        op["web_calls"]+=u["web_search_calls"] or 0
        op["provider_"+u["state"]]+=1
total=sum(operations.values(), Counter())
summary=dict(groups=by_group, metrics=metrics(all_rows),token_totals=total,token_by_operation=operations,
             baseline_tokens=initial["overall"],retry_tokens=retry["overall"],tasks=all_rows)


def rate(n,d):
    return f"{n}/{d}（{n/d:.1%}）" if d else "N/A"


lines=[
 "# FinAI 现金派息完整题库结果",
 "",
 "以 E 盘仓库 bcc7cf3 和冻结参考作出题依据，实际由爬虫与 GPT 联网工作流执行。41 笔参考派息分别编入公告日和计划付款日题。DIS 的单一公告题有两笔。WDC 采用已核查的公开披露日。BAC 和 YUMC 的来源公开日与参考日期不一致，单独列示。付款日回查只给股票和目标付款日，由固定 270 天披露窗口进行联网发现。未来计划项使用 2026-12-08 的观察截止。",
 "",
 "| 组别 | 出结果题数 | 找到公告线索 | 读到公告证据 | 认对事件 | 认对后字段正确 | 端到端字段完整 |",
 "|---|---:|---:|---:|---:|---:|---:|",
]
for k,g in by_group.items():
    n=g["scored"]
    lines.append(f'| {k} | {g["completed"]}/{g["tasks"]} | {rate(g["located"],n)} | {rate(g["read"],n)} | {rate(g["found"],n)} | {rate(g["correct_fields"],g["paired_fields"])} | {rate(g["complete_events"],n)} |')
lines+=["",
    "线索、原文和事件分别计数。字段准确按已识别事件内参考库提供的金额及业务日期等字段评分，需要工作流输出可回定位的同笔引文。原文回执指标只计进入工作流文档结果的参考链接或有哈希的同笔文档。额外候选保留待判，当前已知正例集不足以估算全票池精确率。",
    "",
    "## 处理过的运行问题",
    "",
    "- 初次启动受到仓库答案隔离保护阻止。后续用标准输入加载 Windows 启动器，保留隔离检查，再进行实际网络运行。",
    "- 首轮两个 LOW 付款日任务出现同一个金额证据解析崩溃。已在 research_resolution.py 加入解析结果数量检查，专项测试通过。首轮回执保留，复试输出按题覆盖结果，调用和 token 不覆盖。",
    "- 源站限制、访问超时、来源未确认，以及网络模型 TLS 错误分别留在每题日志。没有实读原文或未识别事件的题保留对应状态。",
    "",
    "## 累计模型用量",
    "",
    "| 操作 | API 请求 | 输入 token | 输出 token | 无完整回执 | 网页搜索工具次数 |",
    "|---|---:|---:|---:|---:|---:|",
]
for k,g in sorted(operations.items()):
    lines.append(f'| {k} | {g["requests"]:,} | {g["input"]:,} | {g["output"]:,} | {g["incomplete_receipts"]:,} | {g["web_calls"]:,} |')
lines.append(f'| 合计 | {total["requests"]:,} | {total["input"]:,} | {total["output"]:,} | {total["incomplete_receipts"]:,} | {total["web_calls"]:,} |')
lines+=["",f'已回执 token 合计 {total["input"]+total["output"]:,}。无完整回执的请求不填零。原启动失败发生在发出模型请求前。']
with (BASE/"最终逐题结果.csv").open("w",encoding="utf-8-sig",newline="") as f:
    table=csv.writer(f)
    table.writerow(["题号","模式","证券","日期","未来付款","参考笔数","找到线索","正文证据","识别笔数","字段通过","字段应验","处理状态","出分批次","重试结果"])
    for row in all_rows:
        t=row["task"]
        g=metrics([row])
        count=[g["located"],g["read"],g["found"],g["correct_fields"],g["paired_fields"]] if row["finished"] else [""]*5
        table.writerow([t["id"],t["type"],t["ticker"],t["target"],t["prospective"],g["references"],*count,
                        row["verdicts"] if row["finished"] else "执行未完成",row["result_directory"],
                        (row.get("retry_state") or {}).get("exit_code")])
(BASE/"最终验收报告.md").write_text("\n".join(lines)+"\n",encoding="utf-8")
(BASE/"final_summary.json").write_text(json.dumps(summary,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
print(json.dumps({k:v for k,v in summary.items() if k not in ("tasks","baseline_tokens","retry_tokens")},ensure_ascii=False))
