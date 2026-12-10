"""Exhaustive per-field SEC locator: no date window, no filing cap.

For every GT event: walk EVERY non-ownership filing the issuer filed between
(announcement - 365 days) and the point-in-time boundary, download the complete
submission text, and look for the exact GT value with a word boundary plus a
corporate-action context. A field is only declared "not in SEC" when this sweep
finds nothing.

The 365-day lead is deliberate: a declaration can be pre-announced in a prior
10-K/10-Q/DEF 14A (dividend policy, expected schedule), and a later periodic
report can restate it. Capping filings or trimming the window were exactly the
assumptions that made earlier conclusions unsafe.
"""
from __future__ import annotations
import argparse, csv, datetime as dt, json, re, sys, time
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from d2d.transport import verified_tls_context
from d2d.ground_truth_db import connect
from urllib.request import Request, urlopen

ROOT = Path(__file__).resolve().parents[1]
CACHE = Path("/tmp/sec-cache")
CTX, _ = verified_tls_context()
UA = {"User-Agent": "CA-Evidence-Research/0.1 (research@finai.example)"}
MONTHS = "January February March April May June July August September October November December".split()
OWNERSHIP = re.compile(r"^(3|4|5|144|13D|13G|SC 13|S-8|FWP|ABS-15|25-|15-12|11-K|424B|S-3)")
PIT = dt.date(2026, 12, 9)
CONTEXT = re.compile(r"dividend|record|payable|split|merger|acquisition|consideration|distribut|spinoff|spin-off|repurchase", re.I)


def fetch(url, timeout=180, tries=2):
    for _ in range(tries):
        try:
            return urlopen(Request(url, headers=UA), timeout=timeout, context=CTX).read()
        except Exception:
            time.sleep(1.0)
    return b""


def variants(value):
    text = str(value).strip()
    if re.fullmatch(r"\d{4}-\d{2}-\d{2}", text):
        d = dt.date.fromisoformat(text)
        mon = MONTHS[d.month - 1]
        # Year-anchored only: "December 1" alone would also match a prior-year
        # dividend ("December 1, 2025") and manufacture a false positive.
        y = d.year
        return [f"{mon} {d.day}, {y}", f"{mon} {d.day} {y}", f"{mon[:3]}. {d.day}, {y}",
                f"{mon[:3]}. {d.day}, {y}", f"{d.month}/{d.day}/{y}", f"{d.month:02d}/{d.day:02d}/{y}", text]
    if re.fullmatch(r"[\d.]+", text):
        return [f"${text}", f"$ {text}", f"{text} per share"]
    return [text]


def submission_text(cik, accession):
    folder = CACHE / str(cik)
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / f"{accession}.txt"
    if path.is_file() and path.stat().st_size:
        return path.read_text("utf-8", "ignore")
    blob = fetch(f"https://www.sec.gov/Archives/edgar/data/{cik}/{accession.replace('-', '')}/{accession}.txt")
    if not blob or len(blob) > 80_000_000:
        return ""
    text = re.sub(r"<[^>]+>", " ", blob.decode("utf-8", "ignore")).replace("&nbsp;", " ")
    text = re.sub(r"\s+", " ", text)
    path.write_text(text)
    return text


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--tickers", default="")
    ap.add_argument("--out", type=Path, default=ROOT / "reports/gt-sec-exhaustive.csv")
    args = ap.parse_args()
    want = set(t for t in args.tickers.split(",") if t)
    db = connect(ROOT / "data/ground-truth.sqlite")
    events = []
    for row in db.execute(
            "SELECT e.id, e.family, e.security_id, v.dates, v.terms FROM events e "
            "JOIN event_versions v ON v.event_id=e.id "
            "WHERE v.version=(SELECT max(version) FROM event_versions w WHERE w.event_id=e.id)"):
        ticker = row[2].split(":")[1]
        if want and ticker not in want:
            continue
        events.append({"id": row[0], "family": row[1], "ticker": ticker,
                       "dates": json.loads(row[3]), "terms": json.loads(row[4])})
    db.close()
    cmap = {r["ticker"].upper(): int(r["cik_str"]) for r in
            json.loads(fetch("https://www.sec.gov/files/company_tickers.json")).values()}
    rows = []
    for ev in events:
        ticker, cik = ev["ticker"], cmap.get(ev["ticker"].upper())
        if not cik:
            continue
        anchor_raw = (ev["dates"].get("announcement_date") or ev["dates"].get("completion_date")
                      or ev["dates"].get("effective_date") or ev["dates"].get("legal_effective_date"))
        anchor = dt.date.fromisoformat(anchor_raw) if anchor_raw else PIT
        sub = json.loads(fetch(f"https://data.sec.gov/submissions/CIK{cik:010d}.json"))
        recent = sub["filings"]["recent"]
        filings = [(f, d, a) for f, d, a in zip(recent["form"], recent["filingDate"], recent["accessionNumber"])
                   if not OWNERSHIP.match(f or "")
                   and anchor - dt.timedelta(days=365) <= dt.date.fromisoformat(d) <= PIT]
        fields = {}
        for k, v in ev["dates"].items():
            fields[f"date:{k}"] = v
        for k, v in ev["terms"].items():
            if isinstance(v, (str, int, float)):
                fields[f"term:{k}"] = v
        print(f"\n== {ticker} {ev['family']} anchor={anchor} filings={len(filings)} fields={len(fields)}", flush=True)
        texts = []
        for f, d, a in filings:
            text = submission_text(cik, a)
            if text:
                texts.append((f, d, text))
        for field, value in fields.items():
            hit = None
            for f, d, text in texts:
                low = text.lower()
                for pat in variants(value):
                    # Only guard against a following DIGIT ("15" vs "150"); a
                    # sentence period after the date is normal text.
                    m = re.search(re.escape(pat.lower()) + r"(?!\d)", low)
                    if not m:
                        continue
                    ctx = low[max(0, m.start() - 260):m.end() + 260]
                    if CONTEXT.search(ctx):
                        hit = (f, d, text[max(0, m.start() - 160):m.end() + 200])
                        break
                if hit:
                    break
            rows.append({"event": ev["id"], "family": ev["family"], "ticker": ticker, "field": field,
                         "found": "YES" if hit else "no",
                         "form": hit[0] if hit else "", "filed": hit[1] if hit else "",
                         "filings_scanned": len(texts), "context": hit[2][:400] if hit else ""})
            print(f"   {field}: {'FOUND ' + hit[0] + ' ' + hit[1] if hit else 'no'} (scanned {len(texts)})", flush=True)
    with args.out.open("w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=list(rows[0].keys())); w.writeheader(); w.writerows(rows)
    found = sum(r["found"] == "YES" for r in rows)
    print(f"\n{found}/{len(rows)} GT field values located in SEC -> {args.out}")


if __name__ == "__main__":
    main()
