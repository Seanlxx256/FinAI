"""Hunt the GT record/pay dates across every SEC document for the failing tickets."""
from __future__ import annotations
import datetime as dt, json, re, sys, time
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from d2d.transport import verified_tls_context
from d2d.content.parse import parse_document
from tools.run_incident_tasks import load_incidents, ROOT
from urllib.request import Request, urlopen

CTX, _ = verified_tls_context()
UA = {"User-Agent": "CA-Evidence-Research/0.1 (research@finai.example)"}
SKIP_FORM = re.compile(r"^(3|4|5|144|13D|13G|SC 13|424B|S-3|S-8|FWP|ABS-15|25-|15-12|11-K)")
SKIP_DOC = re.compile(r"^(R\d+\.html?|.*\.(?:jpg|png|gif|xlsx|zip|xsd|xml|json))$", re.I)
MONTHS = "January February March April May June July August September October November December".split()

def fetch(url, tries=3):
    for i in range(tries):
        try:
            return urlopen(Request(url, headers=UA), timeout=30, context=CTX).read()
        except Exception:
            time.sleep(1.5)
    return b""

def date_forms(iso):
    d = dt.date.fromisoformat(iso)
    mon = MONTHS[d.month - 1]
    return [f"{mon} {d.day}", f"{mon} {d.day}," f" {d.year}", f"{mon[:3]}. {d.day}", f"{d.month}/{d.day}/{d.year}"]

def main():
    incidents = load_incidents(ROOT / "data/ground-truth.sqlite", dt.date(2026, 8, 1), dt.date(2027, 8, 1))
    tickers = set(sys.argv[1].split(",")) if len(sys.argv) > 1 else None
    cmap = {r["ticker"].upper(): int(r["cik_str"]) for r in
            json.loads(fetch("https://www.sec.gov/files/company_tickers.json")).values()}
    for inc in incidents:
        t = inc["ticker"].upper()
        if tickers and t not in tickers:
            continue
        core = inc["core"]; ann = dt.date.fromisoformat(inc["announcement_date"])
        rec, pay = core.get("record_date", ""), core.get("payment_date", "")
        need = [x for x in (rec, pay) if x]
        forms = {f: date_forms(x) for f, x in (("record", rec), ("pay", pay)) if x}
        sub = json.loads(fetch(f"https://data.sec.gov/submissions/CIK{cmap[t]:010d}.json"))
        recent = sub["filings"]["recent"]
        rows = [(f, d, a, p) for f, d, a, p in
                zip(recent["form"], recent["filingDate"], recent["accessionNumber"], recent["primaryDocument"])
                if not SKIP_FORM.match(f or "")]
        window = [(f, d, a, p) for f, d, a, p in rows
                  if ann - dt.timedelta(days=40) <= dt.date.fromisoformat(d) <= ann + dt.timedelta(days=60)]
        print(f"\n== {t} ann={ann} GT record={rec} pay={pay} filings={len(window)}")
        found = {}
        for f, d, a, p in window[:14]:
            acc = a.replace("-", "")
            base = f"https://www.sec.gov/Archives/edgar/data/{cmap[t]}/{acc}/"
            names = [p] if p else []
            try:
                idx = json.loads(fetch(base + "index.json"))
                for it in idx.get("directory", {}).get("item", []):
                    n = it["name"]
                    if n.endswith((".htm", ".html")) and not SKIP_DOC.match(n) and n not in names:
                        names.append(n)
            except Exception:
                pass
            for n in names[:6]:
                raw = fetch(base + n)
                if not raw:
                    continue
                try:
                    txt = parse_document(raw, url=base + n)["text"]
                except Exception:
                    continue
                low = txt.lower()
                for which, pats in forms.items():
                    if which in found:
                        continue
                    for pat in pats:
                        for m in re.finditer(re.escape(pat.lower()), low):
                            ctx = low[max(0, m.start()-400):m.end()+400]
                            # Only a dividend sentence counts; a bare date can be
                            # a FASB effective date or a debt covenant.
                            if not re.search(r"dividend|of record|record date|payable", ctx):
                                continue
                            found[which] = (f, d, n, txt[max(0, m.start()-260):m.end()+280].replace("\n", " "))
                            break
                        if which in found:
                            break
            if len(found) == len(forms):
                break
        for which in forms:
            if which in found:
                f, d, n, ctx = found[which]
                print(f"  FOUND {which}: {f} {d} {n[:40]} ... {ctx[:150]}")
            else:
                print(f"  MISSING {which}: no filing in +/-window mentions the date")
    return 0

if __name__ == "__main__":
    raise SystemExit(main())
