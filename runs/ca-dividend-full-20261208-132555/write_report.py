
"""Write a report for the current audited progress of the full dividend batch."""
import csv
import json
from pathlib import Path
import subprocess
import sys

batch=Path(__file__).resolve().parent
raw_report=subprocess.check_output([sys.executable,str(batch/"score_full_audit.py")],cwd=batch.parents[1])
report=json.loads(raw_report)
overall=report["overall"]
labels={
    "ann":"公告日主评分","ann_review":"公告日期待复核",
    "pay_past":"已到期计划付款日","pay_future":"未来计划付款日回溯",
}


def fraction(n,d):
    return f"{n}/{d}（{n/d:.1%}）" if d else "N/A"


def text(v):
    return str(v).replace("|","／").replace("\n"," ") if v is not None else "—"


lines=[
    "# 现金派息完整题库验收",
    "",
    f'运行截止状态为 **{overall["finished"]}/{overall["tasks"]} 道题已产出工作流结果**。',
    "当前分母来自 E 盘仓库现金派息参考库。输入只含股票与请求日期范围。官方资料由 FinAI 爬虫与按规则触发的 GPT 搜索实时取得，运行后由评分读取参考答案。主评分有 39 笔公告日参考。WDC 采用复核后的公开日期。BAC 与 YUMC 的日期冲突保留独立组。",
    "",
    "付款日题按计划付款日判分。每题联网搜索截止日之前 270 个含首尾日历日。已到期题截止于目标付款日。未来付款题统一使用 2026-12-08 观察截止，只衡量能否回溯已公告的计划。",
    "",
    "| 组别 | 已完成题 | 已评分参考 / 全组参考 | 公告线索命中 | 公告原文证据 | 认对事件 |",
    "|---|---:|---:|---:|---:|---:|",
]
for key,g in report["groups"].items():
    base=g["evaluated_references"]
    lines.append(f'| {labels[key]} | {g["finished"]}/{g["tasks"]} | {base}/{g["configured_references"]} | {fraction(g["located"],base)} | {fraction(g["read"],base)} | {fraction(g["found"],base)} |')
lines.extend(["",
    "公告线索包括模型返回且与参考 URL 一致的线索，以及经实际事件配对确认的官方来源。原文证据只计进入工作流文档结果的参考链接或有正文哈希的匹配事件。它可能低估已抓取、尚未在文档结果中认清的材料。事件按同笔证券和日期线索一对一配对。由于参考库是已知正例集，额外候选列入待裁定；本报告没有将它们直接视为误报。",
    "",
    "## 字段和用量",
    "",
    "| 组别 | 有证据的正确字段 / 已配对参考字段 | 全部已知字段通过的事件 / 已评参考 | 请求数 | 输入 token | 输出 token | 用量不完整的请求 | 网页搜索工具调用 |",
    "|---|---:|---:|---:|---:|---:|---:|---:|",
])
for key,g in report["groups"].items():
    lines.append(f'| {labels[key]} | {fraction(g["fields_by_result"].get("pass",0),g["paired_fields"])} | {fraction(g["all_known_fields_pass"],g["evaluated_references"])} | {g["api_attempts"]} | {g["reported_input"]:,} | {g["reported_output"]:,} | {g["no_complete_receipt"]} | {g["web_calls_reported"]} |')
lines.extend(["",
    f'合计 {overall["api_attempts"]} 次请求，已回执输入 {overall["reported_input"]:,} 与输出 {overall["reported_output"]:,} token，已知合计 {overall["reported_input"]+overall["reported_output"]:,}。网页搜索工具调用 {overall["web_calls_reported"]} 次。',
    "",
    "字段评分只核对参考库提供的金额、登记日、计划付款日、除息日与币种。要求字段值相符，并由同一事件对象提供原文引文、位置和来源。未匹配记录计入端到端分母。独立审核仍可复核具体引文。没有参加独立签核的参考记录保留参考库身份。",
    "",
    "## 逐题结果",
    "",
    "| 题目 | 参考笔数 | 认对 | 原文 | 实际输入 / 输出 token | 状态与抓取问题 |",
    "|---|---:|---:|---:|---:|---|",
])
with (batch/"逐题结果.csv").open("w",encoding="utf-8-sig",newline="") as stream:
    writer=csv.writer(stream)
    writer.writerow(["题号","组别","股票","目标日","参考笔数","识别笔数","原文证据笔数","输入token","输出token","状态"])
    for row in report["tasks"]:
        t=row["task"]
        r=row["references"]
        if not row["finished"]:
            status=f'退出 {row["execution"]["exit_code"]}' if row.get("execution") else "排队或执行中"
            writer.writerow([t["id"],t["type"],t["ticker"],t["target"],len(r),"","","","",status])
            lines.append(f'| {t["id"]} | {len(r)} | — | — | — | {status} |')
            continue
        identified=sum(x["found_event"] for x in r)
        read=sum(x["read_source"] for x in r)
        used=[x for x in row["gpt"]]
        inp=sum(x["input_tokens"] or 0 for x in used if x["input_basis"]=="reported")
        out=sum(x["output_tokens"] or 0 for x in used if x["output_basis"]=="reported")
        gaps=sorted({x["outcome"] for x in row["access_gaps"] if x.get("outcome")})
        gpt=sorted({x["outcome"] for x in row["web_observations"] if x.get("outcome")})
        state="、".join(sorted((row["verdicts"] or {}).keys()))
        status="；".join(x for x in (state, "／".join(gaps), "／".join(gpt)) if x)
        writer.writerow([t["id"],t["type"],t["ticker"],t["target"],len(r),identified,read,inp,out,status])
        lines.append(f'| [{t["id"]}]({t["id"]}.log) | {len(r)} | {identified} | {read} | {inp:,} / {out:,} | {text(status)} |')
lines+=["","每题目录的 predictions.json、case-results.json、issuers/ 和 case-journals/ 保存借以复查的真实结果。汇总 JSON 保留逐条配对和 token 回执。"]
(batch/"完整验收报告.md").write_text("\n".join(lines)+"\n",encoding="utf-8")
(batch/"summary.json").write_bytes(raw_report)
print(f'{overall["finished"]}/{overall["tasks"]} job results; {overall["api_attempts"]} API requests')
