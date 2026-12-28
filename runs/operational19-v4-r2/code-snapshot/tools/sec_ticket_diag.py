"""Per-ticket SEC diagnosis: which filing carries the dividend, what is missing."""
from __future__ import annotations
import datetime as dt, json, re, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from d2d.net import Fetcher, Recorder
from d2d.model import SourceType
from d2d.content.parse import parse_document
from d2d.extract import extract_dividend_fields
from tools.run_incident_tasks import load_incidents, ROOT

TARGETS = "AXP BKR DOV ECL JNJ LOW MAR SCHW WFC XOM YUM WDC".split()
FORMS = {"8-K", "8-K/A", "10-Q", "10-K", "DEF 14A", "DEFA14A", "DEFM14A"}


def main() -> int:
    incidents = load_incidents(ROOT / "data/ground-truth.sqlite",
                               dt.date(2026, 8, 1), dt.date(2027, 8, 1))
    cache = Path("/tmp/sec-diag-cache"); cache.mkdir(exist_ok=True)
    f = Fetcher(cache, Recorder("diag"),
                allowed_hosts={"www.sec.gov", "data.sec.gov"}, timeout=20,
                content_parse=False)
    data, _ = f.fetch_json("https://www.sec.gov/files/company_tickers.json",
                           source_type=SourceType.REGULATOR, step="ticker_map")
    cmap = {r["ticker"].upper(): int(r["cik_str"]) for r in data.values()}
    for inc in incidents:
        ticker = inc["ticker"].upper()
        if ticker not in TARGETS:
            continue
        announced = dt.date.fromisoformat(inc["announcement_date"])
        cik = cmap.get(ticker)
        gt = inc["core"]
        if not cik:
            print(f"{ticker} no-cik"); continue
        sub, _ = f.fetch_json(f"https://data.sec.gov/submissions/CIK{cik:010d}.json",
                              source_type=SourceType.REGULATOR, step="submissions")
        recent = (sub or {}).get("filings", {}).get("recent", {})
        rows = list(zip(recent.get("form", []), recent.get("filingDate", []),
                        recent.get("accessionNumber", []), recent.get("primaryDocument", [])))
        vicinity = [(form, day, accn, doc) for form, day, accn, doc in rows
                    if form in FORMS and day and abs((dt.date.fromisoformat(day) - announced).days) <= 25]
        print(f"\n{ticker} {announced} GT amount={gt.get('amount_per_share')} "
              f"record={gt.get('record_date')} pay={gt.get('payment_date')} filings={len(vicinity)}")
        for form, day, accn, doc in vicinity[:4]:
            accn_path = accn.replace("-", "")
            base = f"https://www.sec.gov/Archives/edgar/data/{cik}/{accn_path}/"
            names = [doc] if doc else []
            try:
                index, _ = f.fetch_json(base + "index.json", source_type=SourceType.REGULATOR, step="index")
                for item in (index or {}).get("directory", {}).get("item", []):
                    name = item.get("name", "")
                    if name.endswith((".htm", ".html", ".txt")) and name not in names:
                        names.append(name)
            except Exception:
                pass
            for name in names[:5]:
                url = base + name
                docobj = f.fetch(url, source_type=SourceType.REGULATOR, step="doc")
                if not docobj.ok or not docobj.text:
                    continue
                text = parse_document(docobj.text.encode("utf-8"), url=url)["text"]
                if "dividend" not in text.lower():
                    continue
                fields = {x.field_name: x.value for x in extract_dividend_fields(text)}
                print(f"   {form} {day} {name[:34]:34} fields={sorted(fields)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
