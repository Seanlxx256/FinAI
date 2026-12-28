"""Build the incident comparison report (markdown + optional workbook).

Reads the incident run's results, the ground truth, and the shared LLM ledger,
then writes one table comparing the ground truth record with the agent record
plus tokens, cost, wall time and the failure reason for each case.

    python3 tools/incident_report.py --run runs/model-local/incidents-v6-first20
"""

import argparse
import glob
import json
import sqlite3
import sys
from collections import Counter
from datetime import date, datetime
from decimal import Decimal
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

DETAIL = {
    "ABBV-2026-09-10": "IR 主页 news.abbvie.com 的 robots.txt 返回 302 且不可达→按 RFC 不假设许可、整站拒；SEC 窗口内仅 1 份 8-K(09-03, 7.01) 且不含股息；ground truth 来源正是被拒的 news.abbvie.com。",
    "AXP-2026-09-28": "IR (americanexpress.mediaroom.com) ACCESS_DENIED；SEC 窗口内仅 1 份 8-K(09-15, 7.01) 无股息；ground truth 来源是 nasdaq.com 的 PR 转载（按只收一手策略拒绝）。",
    "BKR-2026-10-27": "IR 导航只到 press-releases、站点根是 JS 壳（静态仅 211 字），股息历史页未进 ranked 列表；SEC 仅 1 份 8-K(10-27, 2.02/7.01 财报) 无股息公告。",
    "BMY-2026-09-16": "SEC submissions 请求在窗口内返回 0 filing；IR news.bms.com HTTP_ERROR；两侧都拿不到。",
    "DIS-2026-11-17": "两期共用公告日；第二期在 competing_components 中，评估已展开（本行指第二期）。",
    "DOV-2026-11-06": "IR 主机 investors.dovercorporation.com 的 robots.txt 返回 401/403 → 整站 off limits；SEC 1 份 8-K(11-02, 8.01) 已读但无股息。",
    "ECL-2026-08-06": "SEC 仅 1 份 8-K(07-28, 2.02 财报)，只提取到公告日；IR 根 investor.ecolab.com HTTP_ERROR。",
    "GOOGL-2026-10-28": "文档同时含优先股与普通股两种股息，提取器取到优先股的支付日(11-15)而漏普通股(0.22 / 12-07 / 12-14)；需按股类消歧。",
    "HPE-2026-11-23": "原先缺 payment_date，因为文档写作 'payable on or about January 8, 2027'；PAY_RX 已支持该句式。",
    "JNJ-2026-10-13": "SEC 仅 1 份 8-K(10-13, 2.02 财报) 无股息；IR 主页 investor.jnj.com HTTP_ERROR。",
    "LOW-2026-08-28": "IR 触发 access_challenge（反爬）；SEC 窗口内 2 份 8-K(09-02, 5.02；08-19, 2.02) 均无股息。",
    "LOW-2026-11-13": "IR access_challenge；SEC 2 份 8-K(11-18, 2.02；11-17, 5.02)，候选只提取到公告日 11-17。",
    "MA-2026-12-01": "SEC 侧 0 filing（submissions 失败）；IR investor.mastercard.com HTTP_ERROR；两侧都拿不到。",
}

CATEGORY = {
    "ABBV-2026-09-10": "robots 拒绝整站", "DOV-2026-11-06": "robots 拒绝整站",
    "AXP-2026-09-28": "IR 拒绝/HTTP 错误", "BMY-2026-09-16": "SEC 侧失败 + IR HTTP",
    "ECL-2026-08-06": "提取不全 + IR HTTP", "JNJ-2026-10-13": "IR HTTP 错误",
    "MA-2026-12-01": "SEC 侧失败 + IR HTTP", "BKR-2026-10-27": "JS 导航",
    "GOOGL-2026-10-28": "提取不全（多股类）", "HPE-2026-11-23": "提取不全（已修）",
    "LOW-2026-11-13": "提取不全", "LOW-2026-08-28": "robots/反爬",
    "DIS-2026-11-17": "评估边界（已修）",
}


def _amt(value):
    try:
        return Decimal(str(value)).normalize()
    except (ArithmeticError, ValueError, TypeError):
        return None


def _ledger_events(path):
    if not Path(path).is_file():
        return []
    conn = sqlite3.connect(path)
    cols = [row[1] for row in conn.execute("PRAGMA table_info(llm_event)")]
    rows = [dict(zip(cols, row)) for row in conn.execute("SELECT * FROM llm_event")]
    conn.close()
    return rows


def _usage(events, journal):
    conn = sqlite3.connect(journal)
    cols = [row[1] for row in conn.execute("PRAGMA table_info(batch_audit)")]
    entries = [json.loads(dict(zip(cols, row))["payload"]) for row in conn.execute("SELECT * FROM batch_audit")]
    conn.close()
    stamps = sorted(entry["at"] for entry in entries if entry.get("at"))
    if not stamps:
        return 0, 0, 0, 0.0, 0.0
    window = (datetime.fromisoformat(max(stamps)) - datetime.fromisoformat(min(stamps))).total_seconds()
    mine = [e for e in events if min(stamps) <= (e.get("started") or "") <= max(stamps)]
    return (len(mine), sum(e.get("input_tokens") or 0 for e in mine),
            sum(e.get("output_tokens") or 0 for e in mine),
            sum((e.get("cost_nusd") or 0) / 1e9 for e in mine), window)


def _candidates(db_path):
    if not Path(db_path).exists():
        return []
    conn = sqlite3.connect(db_path)
    found = []
    for (metadata,) in conn.execute("SELECT metadata FROM discovery_candidate"):
        payload = json.loads(metadata)
        fields = {s["field"]: s["value"] for s in payload.get("field_suggestions", [])}
        alternatives = []
        for component in payload.get("competing_components") or []:
            alternative = dict(fields)
            if component.get("amount") is not None:
                alternative["distribution_amount"] = component["amount"]
            for name, value in (component.get("dates") or {}).items():
                alternative[name] = value
            alternatives.append(alternative)
        found.append((fields, alternatives))
    conn.close()
    return found


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run", type=Path, required=True)
    parser.add_argument("--ledger", type=Path, default=ROOT / "runs/model-local/llm-usage.sqlite")
    parser.add_argument("--out", type=Path, default=None)
    args = parser.parse_args()
    run = args.run if args.run.is_absolute() else ROOT / args.run
    results = json.loads((run / "results.json").read_text())
    events = _ledger_events(args.ledger)

    lines = ["# incident 对照：ground truth vs Agent", "",
             "> cost = gpt-4.1-mini 真实 ledger（in $0.40/M, out $1.60/M）；time = case-journal 首末审计时间差。", "",
             "| # | case | ground truth amount | ground truth announce | ground truth record | ground truth pay | Agent amount | Agent record | Agent pay | calls | tok in/out | cost | time_s | result | notes |",
             "|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|"]
    total_in = total_out = 0
    total_cost = 0.0
    total_time = 0.0
    passed = 0
    for index, item in enumerate(results, 1):
        expected = item.get("expected") or {}
        key = item["ticker"] + "-" + item["announcement_date"]
        directory = run / key
        cands = _candidates(directory / "events.sqlite")
        journals = sorted(glob.glob(str(directory / "case-journals" / "*.sqlite")))
        calls, tokens_in, tokens_out, cost, window = _usage(events, journals[0]) if journals else (0, 0, 0, 0.0, 0.0)
        total_in += tokens_in
        total_out += tokens_out
        total_cost += cost
        total_time += window
        if item["success"]:
            passed += 1
        fields = cands[0][0] if cands else {}
        note = "—" if item["success"] else DETAIL.get(key, "")
        lines.append(
            f"| {index} | {key} | {expected.get('amount_per_share')} | {expected.get('announcement_date')} | "
            f"{expected.get('record_date')} | {expected.get('payment_date')} | "
            f"{fields.get('distribution_amount', '—')} | {fields.get('record_date', '—')} | {fields.get('pay_date', '—')} | "
            f"{calls} | {tokens_in}/{tokens_out} | ${cost:.4f} | {window:.0f} | "
            f"{'✅' if item['success'] else '❌'} | {note} |")
    lines += ["", f"**合计: {passed}/{len(results)} PASS | tokens {total_in}/{total_out} | "
                  f"cost ${total_cost:.4f} | time {total_time:.0f}s**"]
    target = args.out or run / "report.md"
    Path(target).write_text("\n".join(lines))
    print(f"wrote {target} | {passed}/{len(results)} PASS | ${total_cost:.4f}")


if __name__ == "__main__":
    main()
