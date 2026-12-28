"""Does EDGAR full-text search find the dividend filing we failed to select?

For tickers whose discovery ended with zero candidates, query efts.sec.gov for
'<ticker> dividend' inside the incident window and print the hits. No writes.
"""
from __future__ import annotations
import datetime as dt, json, sys
from pathlib import Path
from urllib.parse import urlencode
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from d2d.net import Fetcher, Recorder
from d2d.model import SourceType
from tools.run_incident_tasks import load_incidents, ROOT

FORMS = "8-K,8-K/A,10-Q,10-K,DEF 14A,DEFA14A,DEFM14A"

def main() -> int:
    incidents = load_incidents(ROOT / "data/ground-truth.sqlite",
                              dt.date(2026, 8, 1), dt.date(2027, 8, 1))
    targets = {"META", "MCD", "MAR", "JNJ", "AXP"}
    cache = Path("/tmp/edgar-fts-cache"); cache.mkdir(exist_ok=True)
    f = Fetcher(cache, Recorder("fts"), allowed_hosts={"www.sec.gov", "data.sec.gov", "efts.sec.gov"},
                timeout=20, content_parse=False)
    data, _ = f.fetch_json("https://www.sec.gov/files/company_tickers.json",
                           source_type=SourceType.REGULATOR, step="sec_ticker_map")
    cmap = {r["ticker"].upper(): int(r["cik_str"]) for r in data.values()} if data else {}
    for inc in incidents:
        ticker = inc["ticker"].upper()
        if ticker not in targets:
            continue
        announced = dt.date.fromisoformat(inc["announcement_date"])
        params = dict(q="dividend", ciks=f"{cmap.get(ticker,0):010d}", dateRange="custom",
                      startdt=str(announced - dt.timedelta(days=21)),
                      enddt=str(announced + dt.timedelta(days=21)),
                      forms=FORMS)
        url = "https://efts.sec.gov/LATEST/search-index?" + urlencode(params)
        payload, doc = f.fetch_json(url, source_type=SourceType.REGULATOR, step="dividend_full_text")
        hits = (payload or {}).get("hits", {})
        rows = [(h["_source"].get("file_date"), h["_source"].get("form"), h["_source"].get("accession_no"))
                for h in hits.get("hits", [])][:6]
        print(f"{ticker}-{announced} total={hits.get('total')} hits={len(hits.get('hits', []))}")
        for row in rows:
            print("   ", row)
    return 0

if __name__ == "__main__":
    raise SystemExit(main())
