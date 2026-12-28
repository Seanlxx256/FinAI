"""Build a claim from a public dividend table.

The claim is a secondary record to check against documentary evidence.
Authorized structured feeds use the separate event-store import interface.
"""

import re
from decimal import Decimal
from urllib.parse import quote

from ..model import Claim, SourceType
from ..net import Fetcher
from ..content.decode import snapshot_markup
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


def parse_dividend_table(raw_html: str, *, diagnostics=None) -> list[dict]:
    """Deterministically parse the dividend history table into row dicts."""
    tables = _TABLE_RX.findall(raw_html)
    diag = diagnostics if diagnostics is not None else {}
    diag.update(rejected_rows=[], matching_tables=0)
    all_rows = []
    for tbl in tables:
        rows = _ROW_RX.findall(tbl)
        if not rows:
            continue
        header = [h.lower().strip() for h in _cells(rows[0])]
        cols = [_HEADER_MAP.get(h) for h in header]
        if "distribution_amount" not in cols or "ex_date" not in cols:
            continue
        diag["matching_tables"] += 1
        if any(cols.count(key)>1 for key in set(cols) if key):
            diag["rejected_rows"].append({"reason":"duplicate_mapped_column","ex_date":None})
            continue
        out = []
        for r in rows[1:]:
            vals = _cells(r)
            if len(vals) != len(cols):
                diag["rejected_rows"].append({"reason":"column_count_changed","ex_date":None})
                continue
            rec: dict = {}
            for key, v in zip(cols, vals):
                if key is None:
                    continue
                if key == "distribution_amount":
                    m = re.fullmatch(r"\s*(US\$|C\$|\$|USD|CAD)?\s*(\d*\.\d+|\d+)\s*(USD|CAD)?\s*", v,re.I)
                    if not m:
                        continue
                    codes = {"US$":"USD","C$":"CAD","$":"USD","USD":"USD","CAD":"CAD"}
                    prefix, suffix = codes.get((m.group(1) or "").upper()), (m.group(3) or "").upper()
                    if prefix and suffix and prefix!=suffix:
                        continue
                    rec["distribution_amount"] = Decimal(m.group(2))
                    rec["distribution_amount_raw"] = m.group(2)
                    rec["currency"] = prefix or suffix
                else:
                    d = parse_date(v)
                    if d:
                        rec[key] = d
            if "distribution_amount" in rec and "ex_date" in rec:
                if diagnostics is not None:
                    rec["_source_cells"] = dict(zip(header,vals))
                out.append(rec)
            else:
                diag["rejected_rows"].append({"reason":"unreadable_amount_or_date","ex_date":
                                              rec["ex_date"].isoformat() if rec.get("ex_date") else None})
        all_rows.extend(out)
    return all_rows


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
    raw = snapshot_markup(doc)
    rows = parse_dividend_table(raw,diagnostics=info)
    info["rows"] = len(rows)
    if not rows:
        info["error"] = "vendor table or rows require review" if info["rejected_rows"] else "no dividend history table found"
        return None, info

    cutoff = _date.fromisoformat(as_of_date)
    eligible = sorted((r for r in rows if r["ex_date"] <= cutoff),key=lambda r:r["ex_date"],reverse=True)
    if not eligible:
        info["error"] = f"no dividend with ex_date on or before {as_of_date}"
        return None, info
    if index<0 or index>=len(eligible):
        info["error"] = "requested vendor row outside eligible range"
        return None,info
    row = eligible[index]
    if (len([r for r in eligible if r["ex_date"]==row["ex_date"]])>1
            or any(not bad["ex_date"] or row["ex_date"].isoformat()<=bad["ex_date"]<=as_of_date
                   for bad in info["rejected_rows"])):
        info["error"] = "vendor component or row selection requires review"
        return None,info

    fields = {k: v for k, v in row.items() if not k.startswith("_") and not k.endswith("_raw")}
    claim = Claim(
        case_id=case_id or f"{ticker.upper()}-{row['ex_date'].isoformat()}",
        ticker=ticker.upper(), as_of_date=as_of_date,
        event_type="CASH_DISTRIBUTION", fields=fields,
        source_url=url, source_type=SourceType.VENDOR, retrieved_at=doc.fetched_at,
        note="secondary public market-data site; claim only, never evidence")
    info["row"] = {k: (v.isoformat() if isinstance(v, _date) else
                       str(v) if isinstance(v, Decimal) else v)
                   for k, v in row.items() if not k.startswith("_")}
    claim.provenance = {
        "source_url": url,
        "source_type": SourceType.VENDOR.value,
        "vendor_doc_id": doc.doc_id,
        "vendor_sha256": doc.sha256,
        "retrieved_at": claim.retrieved_at,
        "as_of_date": as_of_date,
        "normalized_row": info["row"], "verbatim_row":row["_source_cells"],
        "role": "CLAIM_ONLY_NEVER_EVIDENCE",
    }
    return claim, info
