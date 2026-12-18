"""Is SEC alone sufficient for the ground-truth dividends?

For each incident: find the ticker's CIK, then check whether submissions lists a
dividend-bearing filing in the window and whether its text states a record and a
payment date. This answers "is the data on SEC?" independently of our extractor.
"""
from __future__ import annotations
import datetime as dt, json, re, sys
from pathlib import Path
from urllib.request import Request, urlopen
from urllib.parse import urlsplit
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from d2d.transport import verified_tls_context, build_opener
from tools.run_incident_tasks import load_incidents, ROOT

CTX, _ = verified_tls_context()
UA = "CA-Evidence-Research/0.1 (research@finai.example)"
FORMS = {"8-K", "8-K/A", "10-Q", "10-K", "DEF 14A", "DEFA14A", "DEFM14A"}


def get_json(url: str):
    req = Request(url, headers={"User-Agent": UA, "Accept-Encoding": "identity"})
    with urlopen(req, timeout=25, context=CTX) as resp:
        return json.loads(resp.read().decode("utf-8", "replace"))


def get_text(url: str) -> str:
    req = Request(url, headers={"User-Agent": UA, "Accept-Encoding": "identity"})
    with urlopen(req, timeout=25, context=CTX) as resp:
        raw = resp.read().decode("utf-8", "replace")
    return re.sub(r"<[^>]+>", " ", raw)


def main() -> int:
    incidents = load_incidents(ROOT / "data/ground-truth.sqlite",
                               dt.date(2026, 8, 1), dt.date(2027, 8, 1))
    tickers = json.loads((ROOT / "runs/sec-xbrl-cik-map.json").read_text()) if (
        ROOT / "runs/sec-xbrl-cik-map.json").is_file() else None
    if not tickers:
        data = get_json("https://www.sec.gov/files/company_tickers.json")
        tickers = {r["ticker"].upper(): str(r["cik_str"]).zfill(10) for r in data.values()}
        (ROOT / "runs").mkdir(exist_ok=True)
        (ROOT / "runs/sec-xbrl-cik-map.json").write_text(json.dumps(tickers))
    ok = total = 0
    for inc in incidents:
        ticker = inc["ticker"].upper()
        announced = dt.date.fromisoformat(inc["announcement_date"])
        cik = tickers.get(ticker)
        total += 1
        if not cik:
            print(f"{ticker:6} no-cik"); continue
        try:
            sub = get_json(f"https://data.sec.gov/submissions/CIK{cik}.json")
        except Exception as exc:
            print(f"{ticker:6} submissions-error {type(exc).__name__}"); continue
        recent = sub.get("filings", {}).get("recent", {})
        rows = list(zip(recent.get("form", []), recent.get("filingDate", []),
                        recent.get("accessionNumber", []), recent.get("primaryDocument", []),
                        recent.get("items", [])))
        in_window = [(form, day, accn, doc, items) for form, day, accn, doc, items in rows
                     if form in FORMS and day
                     and abs((dt.date.fromisoformat(day) - announced).days) <= 25]
        found = None
        for form, day, accn, doc, items in in_window:
            accn_path = accn.replace("-", "")
            base = f"https://www.sec.gov/Archives/edgar/data/{int(cik)}/{accn_path}/"
            # the declaration usually sits in the primary doc or exhibit 99.1
            candidates = [base + doc] if doc else []
            try:
                index = get_json(base + "index.json")
                for item in index.get("directory", {}).get("item", []):
                    name = item.get("name", "")
                    if re.search(r"(99|ex|exhibit|8k|10q|10k)", name, re.I) and name.endswith(
                            (".htm", ".html", ".txt")):
                        candidates.append(base + name)
            except Exception:
                pass
            for url in candidates[:4]:
                try:
                    text = get_text(url)
                except Exception:
                    continue
                if "dividend" not in text.lower():
                    continue
                has_record = bool(re.search(r"(record|holders of record)", text, re.I))
                has_pay = bool(re.search(r"(payable|payment date)", text, re.I))
                if has_record and has_pay:
                    found = (form, day, url.rsplit("/", 1)[-1])
                    break
            if found:
                break
        if found:
            ok += 1
            print(f"{ticker:6} {announced} SEC-OK  {found[0]} {found[1]} {found[2]}")
        else:
            print(f"{ticker:6} {announced} SEC-MISS filings={len(in_window)}")
    print(f"\nSEC sufficiency: {ok}/{total} incidents have a filing stating record+payment dates")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
