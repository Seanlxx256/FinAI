"""Score the new Qwen Look Forward run and write a Chinese acceptance report."""
from __future__ import annotations

import csv
import json
from pathlib import Path
import subprocess
import sys

RUN = Path(__file__).resolve().parent
LABELS = {
    "ann": "公告日主评分",
    "ann_review": "公告日期待复核",
    "pay_past": "已到期计划付款日",
    "pay_future": "未来计划付款日回溯",
    "pay": "计划付款日",
}


def read_json(path: Path, default=None):
    return json.loads(path.read_text(encoding="utf-8")) if path.is_file() else default


def fraction(n, d):
    return f"{n}/{d}（{n / d:.1%}）" if d else "N/A"


def main():
    raw = subprocess.check_output(
        [sys.executable, str(RUN / "score_full_audit.py")],
        cwd=RUN.parents[1],
        text=True,
        encoding="utf-8",
    )
    report = json.loads(raw)
    (RUN / "summary.json").write_text(
        json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    progress = read_json(RUN / "run-summary.json", {})
    probe = read_json(RUN / "probe.json", {})
    overall = report["overall"]
    groups = report["groups"]
    lines = [
        "# Look Forward 81 题 · 千问全量复跑",
        "",
        f"- 模型：`qwen4-max`（百炼北京兼容接口）",
        f"- 原生网页搜索：关闭；网页线索只由现有爬虫/官方来源工具产生",
        f"- 运行目录：`{RUN}`",
        f"- 探针：`{probe.get('status')}`；实际模型：`{probe.get('model', 'qwen4-max')}`",
        f"- 完成：{overall['finished']}/{overall['tasks']} 题；参考事件 {overall['evaluated_references']}/{overall['configured_references']} 可评分",
        f"- 运行墙钟：{progress.get('wall_seconds', 'N/A')} 秒；运行状态：{progress.get('provider_block') or '无供应商硬阻断'}",
        "",
        "## 总览",
        "",
        "| 题组 | 完成题 | 参考事件 | 定位公告 | 读到原文 | 认对事件 | 已知字段全通过 |",
        "|---|---:|---:|---:|---:|---:|---:|",
    ]
    for key, group in groups.items():
        lines.append(
            "| {label} | {finished}/{tasks} | {refs}/{configured} | {located} | {read} | {found} | {complete} |".format(
                label=LABELS.get(key, key),
                finished=group["finished"],
                tasks=group["tasks"],
                refs=group["evaluated_references"],
                configured=group["configured_references"],
                located=fraction(group["located"], group["evaluated_references"]),
                read=fraction(group["read"], group["evaluated_references"]),
                found=fraction(group["found"], group["evaluated_references"]),
                complete=fraction(group["all_known_fields_pass"], group["evaluated_references"]),
            )
        )
    lines += [
        "",
        "## 字段与用量",
        "",
        "| 题组 | 已配对字段通过 | 请求数 | 输入 token | 输出 token | 无完整回执 | 网页搜索调用 |",
        "|---|---:|---:|---:|---:|---:|---:|",
    ]
    for key, group in groups.items():
        lines.append(
            "| {label} | {fields} | {calls} | {input:,} | {output:,} | {unknown} | {web} |".format(
                label=LABELS.get(key, key),
                fields=fraction(group["fields_by_result"].get("pass", 0), group["paired_fields"]),
                calls=group["api_attempts"],
                input=group["reported_input"],
                output=group["reported_output"],
                unknown=group["no_complete_receipt"],
                web=group["web_calls_reported"],
            )
        )
    lines += [
        "",
        f"总请求 **{overall['api_attempts']}** 次；已回执输入 **{overall['reported_input']:,}**、输出 **{overall['reported_output']:,}** token；"
        f"无完整回执 **{overall['no_complete_receipt']}** 次；网页搜索工具调用 **{overall['web_calls_reported']}** 次。",
        f"额外候选 **{overall['unadjudicated_candidates']}** 组尚待判定；本报告不把它们直接算作误报。",
        "",
        "## 解释边界",
        "",
        "本报告只重跑冻结的 81 题正例题库；参考答案用于运行后评分，不作为运行输入。"
        "题库不是独立完整签核集，因此这里的比例是**该题组的覆盖/命中率**，不是全市场召回率或正式业务准确率。"
        "公告原文、日期和来源均来自本轮实时抓取；网站可用性和来源策略会随运行时刻变化。",
        "",
        "## 逐题结果",
        "",
        "| 题目 | 类型 | 目标日 | 参考笔数 | 认对 | 原文 | token 输入/输出 | 状态 |",
        "|---|---|---|---:|---:|---:|---:|---|",
    ]
    with (RUN / "逐题结果.csv").open("w", encoding="utf-8-sig", newline="") as stream:
        writer = csv.writer(stream)
        writer.writerow(["题号", "类型", "股票", "目标日", "参考笔数", "认对", "原文", "输入token", "输出token", "状态"])
        for row in report["tasks"]:
            task = row["task"]
            refs = row["references"]
            if not row["finished"]:
                status = f"退出 {row['execution']['exit_code']}" if row.get("execution") else "未完成"
                writer.writerow([task["id"], task["type"], task["ticker"], task["target"], len(refs), "", "", "", "", status])
                lines.append(f"| {task['id']} | {task['type']} | {task['target']} | {len(refs)} | — | — | — | {status} |")
                continue
            identified = sum(ref["found_event"] for ref in refs)
            read = sum(ref["read_source"] for ref in refs)
            used = [x for x in row.get("gpt", []) if x.get("state") == "succeeded"]
            inp = sum(x.get("input_tokens") or 0 for x in used if x.get("input_basis") == "reported")
            out = sum(x.get("output_tokens") or 0 for x in used if x.get("output_basis") == "reported")
            gaps = sorted({x.get("outcome") for x in row.get("access_gaps", []) if x.get("outcome")})
            state = "、".join(sorted((row.get("verdicts") or {}).keys()))
            status = "；".join(x for x in (state, "／".join(gaps)) if x)
            writer.writerow([task["id"], task["type"], task["ticker"], task["target"], len(refs), identified, read, inp, out, status])
            lines.append(
                f"| {task['id']} | {task['type']} | {task['target']} | {len(refs)} | {identified} | {read} | {inp:,}/{out:,} | {status} |"
            )
    lines += [
        "",
        "逐题目录保留 `case-results.json`、`research.json`、`source-access.json`、`review-queue.json` 和快照，可用于逐条复核。",
        "",
    ]
    (RUN / "验收报告.md").write_text("\n".join(lines), encoding="utf-8")
    print(json.dumps({k: v for k, v in overall.items() if k not in ("api_states", "api_errors", "fields_by_result")}, ensure_ascii=False))


if __name__ == "__main__":
    main()
