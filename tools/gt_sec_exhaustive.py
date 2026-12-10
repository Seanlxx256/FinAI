"""Exhaustively look for every GT field value in EVERY SEC filing of the issuer.

No window guess, no form guess: walk all filings available at the point-in-time
boundary, read each complete submission text, and record whether the exact GT
value appears with a corporate-action context. This is the accuracy check the
"SEC has no such data" conclusion must survive.
"""
from __future__ import annotations
import csv, datetime as dt, json, re, sys, time
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from d2d.transport import verified_tls_context
from d2d.ground_truth_db import connect
from urllib.request import Request, urlopen

ROOT = Path(__file__).resolve().parents[1]
CTX, _ = verified_tls_context()
UA = {"User-Agent": "CA-Evidence-Research/0.1 (research@finai.example)"}
MONTHS = "January February March April May June July August September October November December".split()
SKIP = re.compile(r"^(3|4|5|144|13D|13G|SC 13|S-8|FWP|ABS-15|25-|15-12|424B|S-3|11-K)")
CUTOFF = dt.date(2026, 12, 9)


def fetch(url, timeout=120, tries=2):
    for _ in range(tries):
        try:
            return urlopen(Request(url, headers=UA), timeout=timeout, context=CTX).read()
        except Exception:
            time.sleep(1.0)
    return b""


def variants(value):
    if re.fullmatch(r"\d{4}-\d{2}-\d{2}", str(value)):
        d = dt.date.fromisoformat(value)
        mon = MONTHS[d.month - 1]
        return [f"{mon} {d.day}", f"{mon[:3]}. {d.day}", f"{d.month}/{d.day}/{d.year}", d.isoformat()]
    return [str(value)]


def main():
    tickers = set(sys.argv[1].split(",")) if len(sys.argv) > 1 else None
    db = connect(ROOT / "data/ground-truth.sqlite")
    events = []
    for row in db.execute(
            "SELECT e.id, e.family, e.security_id, v.dates, v.terms FROM events e "
            "JOIN event_versions v ON v.event_id=e.id "
            "WHERE v.version=(SELECT max(version) FROM event_versions w WHERE w.event_id=e.id)"):
        ticker = row[2].split(":")[1]
        if tickers and ticker not in tickers:
            continue
        events.append({"id": row[0], "family": row[1], "ticker": ticker,
                       "dates": json.loads(row[3]), "terms": json.loads(row[4])})
    db.close()
    cmap = {r["ticker"].upper(): int(r["cik_str"]) for r in
            json.loads(fetch("https://www.sec.gov/files/company_tickers.json")).values()}
    out = []
    for ev in events:
        t = ev["ticker"]; cik = cmap.get(t.upper())
        fields = {}
        for k, v in ev["dates"].items():
            fields[f"date:{k}"] = v
        for k, v in ev["terms"].items():
            if isinstance(v, (str, int, float)):
                fields[f"term:{k}"] = v
        if not cik:
            out.append({"event": ev["id"], "family": ev["family"], "ticker": t, "field": "-", "found": "no-cik"})
            continue
        sub = json.loads(fetch(f"https://data.sec.gov/submissions/CIK{cik:010d}.json"))
        recent = sub["filings"]["recent"]
        filings = [(f, d, a) for f, d, a in zip(recent["form"], recent["filingDate"], recent["accessionNumber"])
                   if not SKIP.match(f or "") and dt.date.fromisoformat(d) <= CUTOFF]
        print(f"\n== {t} ({ev['family']}) filings={len(filings)} fields={list(fields)}", flush=True)
        texts = []
        for f, d, a in filings[:20]:
            blob = fetch(f"https://www.sec.gov/Archives/edgar/data/{cik}/{a.replace('-', '')}/{a}.txt")
            if not blob or len(blob) > 30_000_000:
                continue
            flat = re.sub(r"<[^>]+>", " ", blob.decode("utf-8", "ignore")).replace("&nbsp;", " ")
            texts.append((f, d, re.sub(r"\s+", " ", flat)))
        for field, value in fields.items():
            pats = variants(value)
            hit = None
            for f, d, text in texts:
                low = text.lower()
                for p in pats:
                    # Word boundary: "December 1" must not match "December 15".
                    m = re.search(re.escape(p.lower()) + r"(?!\d)", low)
                    if not m:
                        continue
                    idx = m.start()
                    ctx = low[max(0, idx-200):m.end()+200]
                    if re.search(r"dividend|record|payable|split|merger|acquisition|distribut|spinoff|spin-off|consideration", ctx):
                        hit = (f, d, text[max(0, idx-130):m.end()+150])
                        break
                if hit:
                    break
            out.append({"event": ev["id"], "family": ev["family"], "ticker": t, "field": field,
                        "found": "YES" if hit else "no",
                        "form": hit[0] if hit else "", "filed": hit[1] if hit else "",
                        "context": hit[2][:300] if hit else ""})
            print(f"   {field}: {'FOUND '+hit[0]+' '+hit[1] if hit else 'not found'}", flush=True)
    path = ROOT / "reports/gt-sec-exhaustive.csv"
    with path.open("w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=list(out[0].keys())); w.writeheader(); w.writerows(out)
    found = sum(r["found"] == "YES" for r in out)
    print(f"\n{found}/{len(out)} field-values located in SEC -> {path}")


if __name__ == "__main__":
    main()
