import hashlib
import json
import sqlite3
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data"
con = sqlite3.connect(DATA / "ground-truth.sqlite")
con.row_factory = sqlite3.Row

# Export all 41 legacy regular cash dividend references.
div_rows = con.execute("""
select e.id, s.ticker, s.share_class, e.component,
       v.version, v.dates, v.terms, v.status, v.published_at
from events e
join securities s on s.id=e.security_id
join event_versions v on v.event_id=e.id
where e.family='CASH_DIVIDEND'
  and v.version=(select max(version) from event_versions x where x.event_id=e.id)
order by s.ticker, e.id
""").fetchall()
legacy = []
for r in div_rows:
    dates = json.loads(r["dates"] or "{}")
    terms = json.loads(r["terms"] or "{}")
    ann = dates.get("announcement_date")
    pub = r["published_at"]
    relation = "SAME_DAY" if ann == pub else ("ISSUER_FIRST" if ann and pub and ann < pub else "UNKNOWN")
    fields = {
        "amount_per_share": terms.get("amount_per_share"),
        "currency": "USD",
        "share_class": r["share_class"] or "COMMON",
        "record_date": dates.get("record_date"),
        "ex_date": dates.get("ex_date"),
        "payment_date": dates.get("payment_date"),
        "frequency": "regular" if (r["component"] or "").lower() in ("", "regular") else r["component"],
        "status": r["status"],
    }
    missing = [k for k in ("amount_per_share", "currency", "share_class", "record_date",
                           "ex_date", "payment_date") if not fields.get(k)]
    legacy.append({
        "reference_id": f"CA-legacy-{r['id']}",
        "action_type": "REGULAR_CASH_DIVIDEND",
        "ticker": r["ticker"], "share_class": r["share_class"],
        "announcement_date": ann, "sec_filing_date": pub,
        "date_relation": relation,
        "required_fields": fields,
        "missing_required_fields": missing,
        "field_status": {k: ("present" if fields.get(k) else "not_disclosed")
                         for k in ("amount_per_share", "currency", "share_class",
                                   "record_date", "ex_date", "payment_date")},
        "source": {"source_type": "legacy_groundtruth_db", "source_tier": "legacy"},
        "source_policy": "legacy dividend ground truth; no new source pinning",
        "groundtruth_status": "legacy_imported",
    })
legacy.sort(key=lambda x: x["reference_id"])
(DATA / "ca-regular-cash-dividend-groundtruth-20261215.json").write_text(json.dumps({
    "schema_version": "ca-regular-cash-dividend-groundtruth-v1",
    "dataset_status": "frozen",
    "reference_count": len(legacy),
    "references": legacy,
}, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

files = {
    "ca-pilot-groundtruth-20261215.json": "pilot",
    "ca-special-dividend-groundtruth-20261215.json": "special_cash_dividend",
    "ca-stock-dividend-groundtruth-20261215.json": "stock_or_bonus_dividend",
    "ca-merger-groundtruth-20261215.json": "merger_and_acquisition",
    "ca-rights-issue-groundtruth-20261215.json": "rights_issue",
    "ca-delisting-groundtruth-20261215.json": "delisting",
    "ca-trading-suspension-groundtruth-20261215.json": "trading_suspension",
    "ca-return-of-capital-groundtruth-20261215.json": "return_of_capital",
}
all_refs = []
for fname, label in files.items():
    obj = json.loads((DATA / fname).read_text(encoding="utf-8"))
    for ref in obj["references"]:
        ref = dict(ref)
        ref["_source_file"] = fname
        all_refs.append(ref)
all_refs.extend(legacy)
master = {
    "schema_version": "ca-all-groundtruth-v1",
    "dataset_status": "frozen",
    "frozen_at": "2026-12-15",
    "reference_count": len(all_refs),
    "regular_cash_dividend_count": len(legacy),
    "counts": {},
    "references": all_refs,
}
counts = {}
for ref in all_refs:
    counts[ref["action_type"]] = counts.get(ref["action_type"], 0) + 1
master["counts"] = counts
canon = json.dumps(all_refs, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode()
master["content_sha256"] = hashlib.sha256(canon).hexdigest()
(DATA / "ca-all-groundtruth-20261215.json").write_text(json.dumps(master, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
(DATA / "ca-all-groundtruth-20261215.sha256").write_text(
    f"{master['content_sha256']}  ca-all-groundtruth-20261215.json\n", encoding="utf-8")
print("legacy", len(legacy), "total", len(all_refs), "sha", master["content_sha256"])
print(json.dumps(counts, ensure_ascii=False, indent=2))
