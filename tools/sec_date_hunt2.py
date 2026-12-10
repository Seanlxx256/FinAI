"""Strict full-submission hunt for GT record/pay dates (word-boundary, dividend context)."""
from __future__ import annotations
import datetime as dt, json, re, sys, time
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from d2d.transport import verified_tls_context
from tools.run_incident_tasks import load_incidents, ROOT
from urllib.request import Request, urlopen

CTX, _ = verified_tls_context()
UA = {"User-Agent": "CA-Evidence-Research/0.1 (research@finai.example)"}
MONTHS = "january february march april may june july august september october november december".split()
FORMS = {"8-K", "8-K/A", "10-Q", "10-Q/A", "10-K", "10-K/A", "DEF 14A", "DEFA14A", "6-K", "20-F", "40-F"}


def fetch(url, timeout=180, tries=2):
    for _ in range(tries):
        try:
            return urlopen(Request(url, headers=UA), timeout=timeout, context=CTX).read()
        except Exception:
            time.sleep(1.5)
    return b""


def date_regex(iso):
    d = dt.date.fromisoformat(iso)
    mon = MONTHS[d.month - 1]
    return re.compile(rf"{mon}\.?\s+{d.day}(?!\d)[^.\n]{{0,24}}?(?:{d.year})?", re.I)


def main():
    incidents = load_incidents(ROOT / "data/ground-truth.sqlite", dt.date(2026, 8, 1), dt.date(2027, 8, 1))
    want = set(sys.argv[1].split(",")) if len(sys.argv) > 1 else None
    cmap = {r["ticker"].upper(): int(r["cik_str"]) for r in
            json.loads(fetch("https://www.sec.gov/files/company_tickers.json")).values()}
    for inc in incidents:
        t = inc["ticker"].upper()
        if want and t not in want:
            continue
        core = inc["core"]; ann = dt.date.fromisoformat(inc["announcement_date"])
        targets = {k: v for k, v in (("record_date", core.get("record_date")),
                                     ("payment_date", core.get("payment_date"))) if v}
        sub = json.loads(fetch(f"https://data.sec.gov/submissions/CIK{cmap[t]:010d}.json"))
        r = sub["filings"]["recent"]
        rows = [(f, d, a) for f, d, a in zip(r["form"], r["filingDate"], r["accessionNumber"])
                if f in FORMS and ann - dt.timedelta(days=45) <= dt.date.fromisoformat(d) <= ann + dt.timedelta(days=60)]
        print(f"\n== {t} ann={ann} need={targets} filings={[(f,d) for f,d,_ in rows]}")
        found = {k: None for k in targets}
        for f, d, a in rows:
            if all(found.values()):
                break
            url = f"https://www.sec.gov/Archives/edgar/data/{cmap[t]}/{a.replace('-', '')}/{a}.txt"
            blob = fetch(url)
            if not blob or len(blob) > 90_000_000:
                print(f"  {f} {d}: fetch fail/size {len(blob)}")
                continue
            txt = blob.decode("utf-8", "ignore")
            flat = re.sub(r"<[^>]+>", " ", txt).replace("&nbsp;", " ")
            flat = re.sub(r"\s+", " ", flat)
            for which, iso in targets.items():
                if found[which]:
                    continue
                for m in date_regex(iso).finditer(flat):
                    ctx = flat[max(0, m.start()-350):m.end()+350].lower()
                    if re.search(r"dividend|of record|record date|payable", ctx):
                        found[which] = (f, d, m.group(0), flat[max(0, m.start()-200):m.end()+200])
                        break
        for which, hit in found.items():
            print(f"  {'FOUND' if hit else 'MISSING'} {which}: {hit[:3] if hit else 'no SEC filing states it in a dividend context'}")
            if hit:
                print("     ...", hit[3][:260])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
