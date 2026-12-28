"""Export existing CA ledgers and daily checks into a portable, labelled archive."""
import argparse
import hashlib
import json
import sqlite3
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ALIASES = {"CASH_DIVIDEND":"REGULAR_CASH_DIVIDEND","STOCK_SPLIT":"STOCK_SPLIT_REVERSE",
           "SPIN_OFF":"DEMERGER_OR_SPIN_OFF","MERGER":"MERGER_AND_ACQUISITION",
           "SPECIAL_DIVIDEND":"SPECIAL_CASH_DIVIDEND","BUYBACK":"BUYBACK_OR_TENDER"}


def read_json(value, default=None):
    return json.loads(value) if value else ({} if default is None else default)


def normalize(event, dataset, key, day, fields, evidence, statuses=None, version=1):
    sources = {}
    quotes = {}
    for field, meta in evidence.items():
        if not isinstance(meta, dict):
            continue
        url = meta.get("doc_url") or meta.get("source_url")
        if url:
            sources[url] = {"url":url, "sha256":meta.get("doc_sha") or meta.get("text_sha256"),
                            "filed":meta.get("source_published_at")}
        if meta.get("quote"):
            quotes[field] = meta["quote"]
    fields = dict(fields)
    if "new_per_old" in fields and "split_ratio" not in fields:
        fields["split_ratio"] = fields["new_per_old"]
    family = event.get("action_type") or event.get("family") or "UNKNOWN"
    return {"event_key":dataset+"|"+key, "original_event_key":key, "dataset":dataset,
            "ticker":event["ticker"], "action_type":ALIASES.get(family,family),
            "observed_session":day, "announcement_date":fields.get("announcement_date") or event.get("anchor_date"),
            "fields":fields, "field_status":statuses or {}, "quotes":quotes, "sources":list(sources.values()),
            "status":"REVIEW", "case_state":"Imported observation; review required", "version":version,
            "legacy":True, "change":"NEW", "first_seen":day}


def connect(path):
    db = sqlite3.connect(path.resolve().as_uri()+"?mode=ro", uri=True)
    db.row_factory = sqlite3.Row
    return db


def export(root):
    datasets, records, checks = [], [], []
    def dataset(path, ident, label, kind):
        return {"id":ident,"label":label,"kind":kind,"path":path.relative_to(root).as_posix(),
                "sha256":hashlib.sha256(path.read_bytes()).hexdigest()}
    for relative, ident, label, kind in [
        ("data/ca_ledger/ledger.sqlite","legacy_pit","Legacy CA evidence ledger","historical_benchmark"),
        ("reports/daily-watch-demo-2026-12-16/ledger.sqlite","legacy_daily","Legacy daily watch","historical_replay")]:
        path=root/relative
        if not path.exists():
            continue
        info=dataset(path,ident,label,kind)
        with connect(path) as db:
            events={row["event_key"]:dict(row) for row in db.execute("select * from events")}
            runs={row["run_id"]:read_json(row["args"]) for row in db.execute("select * from runs")}
            for row in db.execute("select * from event_versions order by created_at,version"):
                row=dict(row); event=events[row["event_key"]]; args=runs.get(row["run_id"],{})
                day=args.get("as_of") or row["created_at"][:10]
                rec=normalize(event,ident,row["event_key"],day,read_json(row["fields"]),
                              read_json(row["field_meta"]),version=row["version"])
                rec["recorded_at"]=row["created_at"]
                rec["time_basis"]="replay_cutoff" if args.get("as_of") else "recorded_at"
                records.append(rec)
            info["document_count"]=db.execute("select count(*) from documents").fetchone()[0]
            info["run_count"]=len(runs)
            for run_id,args in runs.items():
                if args.get("as_of"):
                    tickers=[t for t in args.get("tickers","").split(",") if t]
                    import datetime as dt
                    end=args["as_of"];start=(dt.date.fromisoformat(end)-dt.timedelta(days=args.get("lookback_days",7))).isoformat()
                    checks.append({"dataset":ident,"run_id":run_id,"cutoff":end,"window_start":start,
                                   "tickers":tickers,"coverage":"TARGETED_REPLAY"})
        datasets.append(info)
    report=root/"reports/ca-daily-shadow-sec-t1-20261224/result.json"
    if report.exists():
        validation=read_json(report.read_text(encoding="utf-8"))
        for row in validation.get("rows",[]):
            ticker=row["ticker"]
            path=root/"runs/daily-shadow-sec-t1-20261224"/ticker/"ledger.sqlite"
            if not path.exists():
                raise FileNotFoundError(path)
            ident="lifecycle_"+ticker
            info=dataset(path,ident,ticker+" lifecycle checks","lifecycle_validation")
            with connect(path) as db:
                for version in db.execute("select * from event_version order by cutoff,version"):
                    payload=read_json(version["payload"]);payload["ticker"]=ticker
                    rec=normalize(payload,ident,version["event_id"],version["cutoff"],
                                  payload.get("fields",{}),payload.get("field_evidence",{}),
                                  payload.get("field_status",{}),version["version"])
                    rec["time_basis"]="replay_cutoff"
                    records.append(rec)
                for sweep in db.execute("select * from sweep order by cutoff"):
                    payload=read_json(sweep["payload"])
                    checks.append({"dataset":ident,"ticker":ticker,"cutoff":sweep["cutoff"],
                                   "coverage":payload.get("coverage_state","UNKNOWN")})
                info["document_count"]=db.execute("select count(*) from document").fetchone()[0]
            datasets.append(info)
    for info in datasets:
        group=[r for r in records if r["dataset"]==info["id"]]
        info.update(versions=len(group),events=len({r["event_key"] for r in group}),
                    tickers=sorted({r["ticker"] for r in group}),
                    cutoffs=sorted({r["observed_session"] for r in group}),
                    checks=sum(c["dataset"]==info["id"] for c in checks))
    return {"schema_version":"ca-legacy-archive-v1","datasets":datasets,"records":records,"checks":checks,
            "notes":["Only selected current ledgers are imported; older repeated test runs are excluded.",
                     "Replay cutoffs describe historical tests, not continuous market coverage.",
                     "Historical benchmark data is available separately and excluded from the default calendar.",
                     "No GT answer files are used to construct imported records."]}


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out",type=Path,default=ROOT/"reports/ca-legacy-import/archive.json")
    args=parser.parse_args()
    archive=export(ROOT)
    args.out.parent.mkdir(parents=True,exist_ok=True)
    args.out.write_text(json.dumps(archive,ensure_ascii=False,indent=1)+"\n",encoding="utf-8")
    for d in archive["datasets"]:
        print(d["label"],d["events"],"events",d["versions"],"versions",d["checks"],"checks",",".join(d["tickers"]))


if __name__=="__main__":
    main()
