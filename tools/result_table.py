"""Per-incident GT vs agent field table with a note explaining every mismatch."""
from __future__ import annotations
import argparse, csv, datetime as dt, json, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from tools.run_incident_tasks import load_incidents, evaluate, ROOT

GT_TO_AGENT = {"amount_per_share": "distribution_amount", "record_date": "record_date",
               "payment_date": "pay_date", "announcement_date": "announcement_date",
               "ticker": "ticker"}


def pick_best(candidates, core):
    best, best_missing = None, list(core)
    for fields in candidates:
        missing = [k for k, v in core.items() if not _match(k, v, fields)]
        if len(missing) < len(best_missing):
            best, best_missing = fields, missing
        if not missing:
            return fields, []
    return best, best_missing


def _norm(name, value):
    if value is None:
        return ""
    text = str(value).strip()
    if name == "amount_per_share":
        try:
            return f"{float(text):g}"
        except ValueError:
            return text
    return text


def _match(name, expected, fields):
    got = fields.get(GT_TO_AGENT.get(name, name))
    if got is None:
        return False
    if name == "ticker":
        return str(got).upper() == str(expected).upper()
    return _norm(name, got) == _norm(name, expected)


def note_for(core, fields, missing):
    if not missing:
        return "PASS: all core fields identical"
    parts = []
    for k in ("amount_per_share", "record_date", "payment_date", "announcement_date"):
        if k not in core:
            continue
        got = fields.get(GT_TO_AGENT[k]) if fields else None
        if k in missing:
            parts.append(f"{k}: agent={'missing' if got in (None, '') else got!r} vs GT={core[k]!r}")
        elif _match(k, core[k], fields):
            parts.append(f"{k}: ok")
    return "FAIL: " + "; ".join(parts)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--run", type=Path, required=True, help="run output directory with per-incident dirs")
    ap.add_argument("--csv", type=Path, default=ROOT / "reports/result-table.csv")
    ap.add_argument("--md", type=Path, default=ROOT / "reports/result-table.md")
    args = ap.parse_args()
    incidents = load_incidents(ROOT / "data/ground-truth.sqlite", dt.date(2026, 8, 1), dt.date(2027, 8, 1))
    rows = []
    for inc in incidents:
        target = args.run / f"{inc['ticker']}-{inc['announcement_date']}"
        ok, found, missing, opt_missing = evaluate(target, inc)
        fields, missing = pick_best(found, inc["core"])
        row = {"ticker": inc["ticker"], "announcement_date": inc["announcement_date"],
               "result": "PASS" if ok else "FAIL",
               "candidates": len(found),
               "note": note_for(inc["core"], fields, missing)}
        for k in ("amount_per_share", "record_date", "payment_date"):
            row[f"gt_{k}"] = inc["core"].get(k, "")
            row[f"agent_{k}"] = (fields or {}).get(GT_TO_AGENT[k], "") or ""
        rows.append(row)
    cols = ["ticker", "announcement_date", "gt_amount_per_share", "agent_amount_per_share",
            "gt_record_date", "agent_record_date", "gt_payment_date", "agent_payment_date",
            "candidates", "result", "note"]
    args.csv.parent.mkdir(parents=True, exist_ok=True)
    with args.csv.open("w", newline="") as fh:
        writer = csv.DictWriter(fh, fieldnames=cols)
        writer.writeheader()
        writer.writerows(rows)
    passed = sum(r["result"] == "PASS" for r in rows)
    md = [f"# GT vs agent field table ({args.run.name})", "",
          f"**{passed}/{len(rows)} PASS**", "",
          "| ticker | announcement | GT amount | agent amount | GT record | agent record | GT pay | agent pay | result | note |",
          "|---|---|---|---|---|---|---|---|---|---|"]
    for r in rows:
        md.append("| " + " | ".join(str(r[c]).replace("|", "\\|") for c in cols[:-1]) + " |")
    args.md.write_text("\n".join(md) + "\n")
    print(f"{passed}/{len(rows)} PASS -> {args.csv} , {args.md}")


if __name__ == "__main__":
    main()
