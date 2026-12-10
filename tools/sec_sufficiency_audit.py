"""For every cash-dividend incident, record where the winning fields came from.

Answers the question "can SEC answer all five fields?" with per-incident
provenance instead of an opinion: the source host of the candidate that best
matches the ground truth.
"""
from __future__ import annotations
import argparse, collections, datetime as dt, json, sqlite3, sys
from pathlib import Path
from urllib.parse import urlsplit
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from tools.run_incident_tasks import load_incidents, ROOT

AGENT = {"amount_per_share": "distribution_amount", "record_date": "record_date",
         "payment_date": "pay_date", "announcement_date": "announcement_date"}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--run", type=Path, required=True)
    ap.add_argument("--out", type=Path, default=ROOT / "reports/sec-sufficiency.csv")
    args = ap.parse_args()
    incidents = load_incidents(ROOT / "data/ground-truth.sqlite", dt.date(2026, 8, 1), dt.date(2027, 8, 1))
    rows = []
    for inc in incidents:
        case = args.run / f"{inc['ticker']}-{inc['announcement_date']}"
        best, best_missing = None, list(inc["core"])
        payloads = []
        manifest = case / "issuers" / f"{inc['ticker']}.json"
        if manifest.is_file():
            payloads = json.loads(manifest.read_text())["securities"][0].get("candidates") or []
        elif (case / "events.sqlite").is_file():
            conn = sqlite3.connect(case / "events.sqlite")
            payloads = [json.loads(m[0]) for m in
                        conn.execute("SELECT metadata FROM discovery_candidate WHERE ticker=?",
                                     (inc["ticker"],))]
            conn.close()
        for payload in payloads:
            fields = {s["field"]: s["value"] for s in payload.get("field_suggestions", [])}
            missing = [k for k, v in inc["core"].items()
                       if str(fields.get(AGENT.get(k, k), "")).strip() != str(v).strip()
                       and not (k == "amount_per_share" and _num_eq(fields.get("distribution_amount"), v))]
            if len(missing) < len(best_missing):
                best, best_missing = (fields, payload), missing
        host = ""
        if best:
            payload = best[1]
            url = payload.get("url") or ""
            host = urlsplit(url).netloc if url else ""
        rows.append({"ticker": inc["ticker"], "announcement_date": inc["announcement_date"],
                     "result": "PASS" if best and not best_missing else "FAIL",
                     "missing": ",".join(best_missing), "source_host": host,
                     "source_tier": ("SEC" if host.endswith("sec.gov") else
                                     "ISSUER/ARCHIVE" if host else "UNKNOWN")})
    args.out.parent.mkdir(parents=True, exist_ok=True)
    with args.out.open("w", newline="") as fh:
        import csv
        w = csv.DictWriter(fh, fieldnames=list(rows[0].keys())); w.writeheader(); w.writerows(rows)
    passed = sum(r["result"] == "PASS" for r in rows)
    tiers = collections.Counter(r["source_tier"] for r in rows if r["result"] == "PASS")
    print(f"{passed}/{len(rows)} PASS; winning-candidate sources: {dict(tiers)} -> {args.out}")


def _num_eq(a, b):
    try:
        return abs(float(a) - float(b)) < 1e-9
    except (TypeError, ValueError):
        return False


if __name__ == "__main__":
    main()
