"""Measure what SEC XBRL alone can answer for the ground-truth incidents.

The XBRL adapter exists (d2d/sources/xbrl.py) but was never wired into
discovery. Before wiring it, measure coverage: for each GT incident, does
data.sec.gov/api/xbrl/companyconcept give the declared per-share amount in the
right quarter? Uses SEC's fair-access rules: declared UA with contact, <=10 rps.
"""
from __future__ import annotations
import datetime as dt, json, ssl, sys, time, urllib.request
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from tools.run_incident_tasks import load_incidents, ROOT  # noqa: E402
from d2d.transport import verified_tls_context  # noqa: E402

_CTX, _ = verified_tls_context()

UA = "FinAI research slxx256@example.com"
BASE = "https://data.sec.gov/api/xbrl/companyconcept/CIK{cik}/us-gaap/{concept}.json"
CONCEPT = "CommonStockDividendsPerShareDeclared"


def get(url: str):
    req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept-Encoding": "identity"})
    with urllib.request.urlopen(req, timeout=20, context=_CTX) as resp:
        return json.loads(resp.read().decode("utf-8", "replace"))


def cik_map() -> dict[str, str]:
    data = get("https://www.sec.gov/files/company_tickers.json")
    return {row["ticker"].upper(): str(row["cik_str"]).zfill(10) for row in data.values()}


def amount_near(facts: list[dict], day: dt.date) -> tuple[float, str] | None:
    """Nearest quarterly declared amount within 120 days, as (value, end date)."""
    best = None
    for fact in facts:
        end = fact.get("end")
        if not end:
            continue
        try:
            when = dt.date.fromisoformat(end)
        except ValueError:
            continue
        delta = abs((when - day).days)
        if delta > 120:
            continue
        val = fact.get("val")
        if val is None:
            continue
        if best is None or delta < best[0]:
            best = (delta, float(val), end)
    return (best[1], best[2]) if best else None


def main() -> int:
    incidents = load_incidents(ROOT / "data/ground-truth.sqlite",
                              dt.date(2026, 8, 1), dt.date(2027, 8, 1))
    cmap = cik_map()
    hits = misses = errors = 0
    rows = []
    for inc in incidents:
        ticker = inc["ticker"].upper()
        announced = dt.date.fromisoformat(inc["announcement_date"])
        expected = inc["core"].get("amount_per_share")
        cik = cmap.get(ticker)
        if not cik:
            rows.append((ticker, "no-cik", None, expected)); errors += 1; continue
        try:
            payload = get(BASE.format(cik=cik, concept=CONCEPT))
            got = amount_near(payload.get("units", {}).get("USD/shares", []), announced)
        except Exception as exc:  # network/404: record, do not fail the audit
            rows.append((ticker, f"err:{type(exc).__name__}", None, expected)); errors += 1
            time.sleep(0.12); continue
        time.sleep(0.12)
        got_val = got[0] if got else None
        ok = expected is not None and got_val is not None and abs(float(expected) - got_val) < 0.0005
        rows.append((ticker, "hit" if ok else ("miss" if got_val is not None else "no-fact"), got_val, expected))
        hits += ok; misses += not ok
    print(f"XBRL coverage: {hits} hit / {len(incidents)} incidents "
          f"({hits/len(incidents):.0%}); misses={misses} errors={errors}")
    for row in rows:
        if row[1] != "hit":
            print(" ", row)
    (ROOT / "runs/sec-xbrl-audit.json").parent.mkdir(parents=True, exist_ok=True)
    (ROOT / "runs/sec-xbrl-audit.json").write_text(json.dumps(rows, ensure_ascii=False, indent=1))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
