"""Vendor-surrogate adapter: builds the CLAIM to be verified.

Role in the architecture
------------------------
In the real system the claim arrives from AMC / Aspire vendor feeds. Those are
licensed and not reachable here, so a public market-data site plays the same
structural role: a secondary source that is usually right, sometimes wrong, and
is never itself acceptable as evidence.

Bloomberg / Reuters are deliberately not used: their data is licensed and
paywalled, and the project's own data-governance section flags redistribution
and caching restrictions. A public dividend table gives the same experimental
signal without those issues.
"""

import re
from decimal import Decimal
from urllib.parse import quote

from ..model import Claim, SourceType
from ..net import Fetcher, now_iso
from ..textutil import html_inline_text, parse_date

SITE = "https://stockanalysis.com/stocks/{ticker}/dividend/"

_TABLE_RX = re.compile(r"<table\b.*?</table>", re.I | re.S)
_ROW_RX = re.compile(r"<tr\b[^>]*>(.*?)</tr>", re.I | re.S)
_CELL_RX = re.compile(r"<t[hd]\b[^>]*>(.*?)</t[hd]>", re.I | re.S)

_HEADER_MAP = {
    "ex-dividend date": "ex_date",
    "ex-div date": "ex_date",
    "cash amount": "distribution_amount",
    "amount": "distribution_amount",
    "record date": "record_date",
    "pay date": "pay_date",
    "payment date": "pay_date",
}


def _cells(row_html: str) -> list[str]:
    return [html_inline_text(c) for c in _CELL_RX.findall(row_html)]


def parse_dividend_table(raw_html: str) -> list[dict]:
    """Deterministically parse the dividend history table into row dicts."""
    tables = _TABLE_RX.findall(raw_html)
    for tbl in tables:
        rows = _ROW_RX.findall(tbl)
        if not rows:
            continue
        header = [h.lower().strip() for h in _cells(rows[0])]
        cols = [_HEADER_MAP.get(h) for h in header]
        if "distribution_amount" not in cols or "ex_date" not in cols:
            continue
        out = []
        for r in rows[1:]:
            vals = _cells(r)
            if len(vals) != len(cols):
                continue
            rec: dict = {}
            for key, v in zip(cols, vals):
                if key is None:
                    continue
                if key == "distribution_amount":
                    m = re.search(r"(US\$|C\$|\$)?\s*(\d*\.\d+|\d+(?:\.\d+)?)", v)
                    if not m:
                        continue
                    rec["distribution_amount"] = Decimal(m.group(2))
                    rec["distribution_amount_raw"] = m.group(2)
                    sym = (m.group(1) or "").upper()
                    rec["currency"] = {"US$": "USD", "C$": "CAD", "$": "USD"}.get(sym, "")
                else:
                    d = parse_date(v)
                    if d:
                        rec[key] = d
            if "distribution_amount" in rec and "ex_date" in rec:
                out.append(rec)
        if out:
            return out
    return []


def build_claim(fetcher: Fetcher, ticker: str, as_of_date: str,
                case_id: str | None = None, index: int = 0) -> tuple[Claim | None, dict]:
    """Fetch the public dividend table and turn one row into a Claim.

    index selects which historical row to use (0 = most recent).
    Returns (claim, info). claim is None when the site reports no dividend history.
    """
    from datetime import date as _date

    url = SITE.format(ticker=quote(ticker.lower()))
    doc = fetcher.fetch(url, source_type=SourceType.VENDOR, step="vendor_claim")
    info = {"url": url, "ok": doc.ok, "rows": 0, "doc_id": doc.doc_id}
    if not doc.ok:
        info["error"] = doc.error or f"http {doc.http_status}"
        return None, info

    # The adapter needs the raw markup for table structure; re-read the snapshot.
    raw = ""
    if doc.snapshot_path:
        from pathlib import Path
        raw = Path(doc.snapshot_path).read_bytes().decode("utf-8", "replace")
    rows = parse_dividend_table(raw)
    info["rows"] = len(rows)
    if not rows:
        info["error"] = "no dividend history table found"
        return None, info

    cutoff = _date.fromisoformat(as_of_date)
    eligible = [r for r in rows if r["ex_date"] <= cutoff]
    if not eligible:
        info["error"] = f"no dividend with ex_date on or before {as_of_date}"
        return None, info
    row = eligible[min(index, len(eligible) - 1)]

    fields = {k: v for k, v in row.items() if not k.endswith("_raw")}
    claim = Claim(
        case_id=case_id or f"{ticker.upper()}-{row['ex_date'].isoformat()}",
        ticker=ticker.upper(), as_of_date=as_of_date,
        event_type="CASH_DISTRIBUTION", fields=fields,
        source_url=url, source_type=SourceType.VENDOR, retrieved_at=now_iso(),
        note="secondary public market-data site; claim only, never evidence")
    info["row"] = {k: (v.isoformat() if isinstance(v, _date) else
                       str(v) if isinstance(v, Decimal) else v)
                   for k, v in row.items()}
    claim.provenance = {
        "source_url": url,
        "source_type": SourceType.VENDOR.value,
        "vendor_doc_id": doc.doc_id,
        "vendor_sha256": doc.sha256,
        "retrieved_at": claim.retrieved_at,
        "as_of_date": as_of_date,
        "verbatim_row": info["row"],
        "role": "CLAIM_ONLY_NEVER_EVIDENCE",
    }
    return claim, info