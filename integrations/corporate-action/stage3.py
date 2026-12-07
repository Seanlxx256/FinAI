"""Index Stage 3 archives, persist evidence versions and report real coverage."""

import argparse
import hashlib
import json
import re
import sqlite3
from collections import Counter
from contextlib import closing
from datetime import datetime
from decimal import Decimal
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import urljoin, urlsplit

from baseline import PageText, US_DATE, date_value
from fetch import ROOT
from stage3_collect import STORE, TAG, jobs_for, load_universe, put_json, read_json


RUN = ROOT / "runs/stage3"
DATABASE = ROOT / "data/stage3.sqlite3"
LABELS = ROOT / "cases/stage3-filing-labels.json"
CA_ITEMS = {"1.01", "2.01", "3.01", "3.03", "5.03"}
CURRENT_REPORTS = {"8-K", "8-K/A", "6-K", "6-K/A", "25", "25-NSE"}
CA_LINK = re.compile(r"\b(?:dividend|spin[- ]off|stock split|merger|acquisition|distribution)\b", re.I)
RANK_LIMIT = 10
DISCOVERY_CAP = 12
EVENT_TYPES = {
    "US-DIST": ("CASH_DIVIDEND", "Cash Dividend"),
    "CASH_DIVIDEND_HISTORY": ("CASH_DIVIDEND", "Cash Dividend"),
    "REGULAR_AND_SUPPLEMENTAL_DIVIDENDS": ("CASH_DIVIDEND", "Cash Dividend (Regular and Supplemental)"),
    "FORWARD_SPLIT": ("STOCK_SPLIT", "Forward Stock Split"),
    "REVERSE_SPLIT": ("REVERSE_STOCK_SPLIT", "Reverse Stock Split"),
    "SPLIT_ANNOUNCEMENT": ("STOCK_SPLIT", "Stock Split Announcement"),
    "SPIN_OFF": ("SPIN_OFF", "Spin-off"),
    "CASH_MERGER": ("CASH_MERGER", "Cash Merger"),
}


def key(*values):
    return hashlib.sha256(json.dumps(values, sort_keys=True, ensure_ascii=False).encode()).hexdigest()


def read_source(store, ticker, role, expected_digest=None):
    if expected_digest is not None and not re.fullmatch(r"[a-f0-9]{64}", expected_digest):
        raise ValueError(f"Invalid requested snapshot ID for {ticker}/{role}")
    path = store / "sources" / f"{ticker}-{role}.json"
    source = read_json(path) if path.is_file() else {"ticker": ticker, "role": role, "status": "NOT_RUN"}
    if expected_digest and (source.get("snapshot") or {}).get("sha256") != expected_digest:
        path = store / "versions" / f"{ticker}-{role}-{expected_digest}.json"
        if not path.is_file():
            return source, None
        source = read_json(path)
    snapshot = source.get("snapshot")
    if not snapshot:
        return source, None
    digest = snapshot["sha256"]
    if expected_digest and digest != expected_digest:
        raise ValueError(f"Archived snapshot ID mismatch for {ticker}/{role}")
    if not re.fullmatch(r"[a-f0-9]{64}", digest):
        raise ValueError(f"Invalid snapshot ID for {ticker}/{role}")
    body = (store / "blobs" / digest).read_bytes()
    if hashlib.sha256(body).hexdigest() != digest:
        raise ValueError(f"Checksum mismatch for {ticker}/{role}")
    return source, body.decode(snapshot["charset"])


def sec_candidates(ticker, cik, payload, lower, upper):
    recent = payload["filings"]["recent"] if "filings" in payload else payload
    columns = ("accessionNumber", "filingDate", "reportDate", "form", "items", "primaryDocument", "primaryDocDescription")
    source_rows = zip(*(recent[name] for name in columns), strict=True)
    for accession, filed, period, form, items, document, description in source_rows:
        if not lower <= filed <= upper:
            continue
        item_set = {item.strip() for item in (items or "").split(",")}
        if form not in CURRENT_REPORTS and not form.startswith(("10-K", "10-Q", "DEFM14A")):
            continue
        # SEC item codes nominate documents. They are not event/type evidence.
        score = (12 if form in {"25", "25-NSE", "DEFM14A"} else 0)
        score += len(item_set & CA_ITEMS) * 4
        score += 4 if CA_LINK.search(description or "") else 0
        url = f"https://www.sec.gov/Archives/edgar/data/{int(cik)}/{accession.replace('-', '')}/{document}"
        yield {"id": f"{ticker}:sec:{accession}", "ticker": ticker, "source": "SEC_INDEX", "filed": filed,
               "period": period, "form": form, "items": items, "label": description,
               "accession": accession, "url": url, "score": score}


def dividend_signals(ticker, cik, source, payload, lower, upper):
    if int(payload["cik"]) != int(cik) or payload["tag"] != TAG:
        raise ValueError("Dividend fact identity mismatch")
    # Multiple filings repeat the same fact. Keep provenance for every in-window observation.
    groups = {}
    for unit, observations in payload.get("units", {}).items():
        for index, row in enumerate(observations):
            first, last, filed = row.get("start"), row.get("end"), row.get("filed")
            if not first or not last or not filed or not lower <= last <= upper or filed > upper:
                continue
            days = (datetime.fromisoformat(last) - datetime.fromisoformat(first)).days
            if not 75 <= days <= 105:
                continue
            unit_pointer = unit.replace("~", "~0").replace("/", "~1")
            group = groups.setdefault((first, last, unit), [])
            group.append({"amount": str(row["val"]), "filed": filed, "accession": row.get("accn"),
                          "locator": f"/units/{unit_pointer}/{index}"})
    return [
        {"id": key(ticker, first, last, unit), "ticker": ticker, "period_start": first, "period_end": last,
         "unit": unit, "type": "QUARTERLY_DIVIDEND_FACT", "status": "CANDIDATE_ONLY",
         "url": source["url"], "snapshot": source["sha256"], "observations": group}
        for (first, last, unit), group in sorted(groups.items())
    ]


class TablesAndLinks(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.tables = []
        self.links = []
        self.table = self.row = self.cell = self.link = None

    def handle_starttag(self, tag, attrs):
        if tag == "table":
            self.table = []
        elif tag == "tr" and self.table is not None:
            self.row = []
        elif tag in {"td", "th"} and self.row is not None:
            self.cell = []
        elif tag == "a":
            self.link = (dict(attrs).get("href"), [])

    def handle_endtag(self, tag):
        if tag in {"td", "th"} and self.cell is not None:
            self.row.append(" ".join("".join(self.cell).split()))
            self.cell = None
        elif tag == "tr" and self.row is not None:
            self.table.append(self.row)
            self.row = None
        elif tag == "table" and self.table is not None:
            self.tables.append(self.table)
            self.table = self.row = self.cell = None
        elif tag == "a" and self.link is not None:
            self.links.append((self.link[0], " ".join("".join(self.link[1]).split())))
            self.link = None

    def handle_data(self, data):
        if self.cell is not None:
            self.cell.append(data)
        if self.link is not None:
            self.link[1].append(data)


def table_date(value):
    # Issuer tables sometimes put the space before the comma in month-name dates.
    value = re.sub(r"\s*,\s*", ", ", value.strip())
    if re.fullmatch(r"\d{4}-\d{2}-\d{2}", value):
        return datetime.strptime(value, "%Y-%m-%d").date().isoformat()
    if re.fullmatch(r"\d{1,2}[-./]\d{1,2}[-./]\d{2,4}", value):
        for pattern in ("%m/%d/%Y", "%m/%d/%y", "%m-%d-%Y", "%m-%d-%y", "%m.%d.%Y"):
            try:
                return datetime.strptime(value, pattern).date().isoformat()
            except ValueError:
                continue
        raise ValueError(value)
    return date_value(value)


def header_role(header):
    label = re.sub(r"[-_]", " ", header.casefold())
    if "record" in label:
        return "record_date"
    if re.search(r"\bex\b|exdividend", label):
        return "ex_date"
    if re.search(r"\bpay(?:able|ment)?\b", label):
        return "pay_date"
    if "declar" in label or "announcement" in label:
        return "announcement_date"
    if label in {"amount", "dividend", "amount per share", "dividend per share", "per share amount"}:
        return "amount"
    if label in {"dividend type", "type"}:
        return "distribution_type"
    return None


def issuer_rows(ticker, snapshot, html, lower, upper, rejected_rows=None):
    parsed = TablesAndLinks()
    parsed.feed(html)
    for table_index, table in enumerate(parsed.tables):
        roles = {}
        optional_year = False
        for row_index, cells in enumerate(table):
            header = {index: header_role(cell) for index, cell in enumerate(cells)}
            semantics = set(header.values())
            if {"amount", "record_date", "pay_date"} <= semantics:
                roles = {i: field for i, field in header.items() if field}
                optional_year = bool(cells and cells[0].casefold() == "year")
                continue
            aligned = ["", *cells] if optional_year and roles and len(cells) == max(roles) else cells
            if not roles or max(roles) >= len(aligned):
                continue
            raw = {field: aligned[i] for i, field in roles.items() if aligned[i]}
            amount = re.fullmatch(r"(?:(USD|US\$|\$)\s*)?(\d+\.\d+)", raw.get("amount", ""), re.I)
            if not amount:
                continue
            proof = {"url": snapshot["url"], "sha256": snapshot["sha256"],
                     "locator": {"table_index": table_index, "row_index": row_index}, "cells": cells}
            required_dates = ("record_date", "pay_date")
            dates, checks = {}, []
            for field in (*required_dates, "ex_date", "announcement_date"):
                if field not in raw:
                    if field in required_dates:
                        checks.append({"field": field, "result": "MISSING_REQUIRED_DATE"})
                    continue
                try:
                    dates[field] = table_date(raw[field])
                except ValueError:
                    checks.append({"field": field, "result": "DATE_PARSE_ERROR", "raw_value": raw[field]})
            missing_required = any(field not in dates for field in required_dates)
            if missing_required or dates["record_date"] > dates["pay_date"]:
                if rejected_rows is not None:
                    if not missing_required:
                        checks.append({"rule": "RECORD_AFTER_PAYMENT", "result": "FAIL"})
                    rejected_rows.append({"evidence": proof, "checks": checks})
                continue
            effective = dates.get("ex_date", dates["record_date"])
            if not lower <= effective <= upper:
                continue
            currency = "USD" if (amount[1] or "").upper() in {"USD", "US$"} else None
            fields = {"amount": str(Decimal(amount[2])), "currency": currency, "currency_symbol": amount[1], **dates}
            if raw.get("distribution_type"):
                fields["distribution_type"] = raw["distribution_type"]
            event = {
                "event_id": key(ticker, "CA_HISTORY", dates["record_date"], dates["pay_date"], raw.get("distribution_type")),
                "ticker": ticker, "route": "CASH_DIVIDEND_HISTORY", "status": "INDICATIVE",
                "effective_anchor": effective, "fields": fields,
                "missing": [name for name in ("ex_date", "announcement_date", "currency") if not fields.get(name)],
                "time_basis": "RETROSPECTIVE_ISSUER_PAGE",
                "evidence": proof,
            }
            if checks:
                event["checks"] = checks
            yield event


def find_ir_links(ticker, snapshot, html):
    parsed = TablesAndLinks()
    parsed.feed(html)
    target_host = urlsplit(snapshot["final_url"]).hostname
    seen = set()
    for href, label in parsed.links:
        if not href or not label or not CA_LINK.search(label):
            continue
        url = urljoin(snapshot["final_url"], href).split("#")[0]
        target = urlsplit(url)
        if target.scheme != "https" or target.netloc != target_host or url in seen:
            continue
        seen.add(url)
        yield {"id": key(ticker, "IR_LINK", url), "ticker": ticker, "source": "ISSUER_INDEX",
               "label": label, "url": url}


def discovery_jobs(universe, store):
    """Follow a bounded set of scoped candidates without using evaluation labels."""
    lower, upper = universe["window_start"], universe["as_of_date"]
    government, issuer = [], []
    for security in universe["securities"]:
        ticker, cik = security["ticker"], security["cik"]
        _, content = read_source(store, ticker, "submissions")
        if content:
            payload = json.loads(content)
            if int(payload["cik"]) == int(cik) and (ticker in payload.get("tickers", []) or security.get("historical")):
                filings = [row for row in sec_candidates(ticker, cik, payload, lower, upper) if row["score"] >= 8]
                if filings:
                    government.append(max(filings, key=lambda row: (row["score"], row["filed"], row["accession"])))
        for i, _ in enumerate(security.get("ir", []), 1):
            source, html = read_source(store, ticker, f"ir_{i}")
            if not html:
                continue
            links = [row for row in find_ir_links(ticker, source["snapshot"], html)
                     if len(row["label"]) >= 24 and not urlsplit(row["url"]).path.lower().endswith(".pdf")
                     and row["url"] != source["snapshot"]["final_url"]]
            issuer.extend(links[:1])
    government.sort(key=lambda row: (row["score"], row["filed"], row["ticker"]), reverse=True)
    selected = issuer[:DISCOVERY_CAP // 2] + government[:DISCOVERY_CAP - min(len(issuer), DISCOVERY_CAP // 2)]
    return [(row["ticker"], "discovered_" + key(row["url"])[:20], row["url"]) for row in selected]


def overlapping_shards(payload, lower, upper):
    return [row for row in payload["filings"].get("files", [])
            if row["filingFrom"] <= upper and row["filingTo"] >= lower]


def shard_job(ticker, cik, part):
    name = part["name"]
    if not re.fullmatch(rf"CIK{cik}-submissions-\d+\.json", name):
        raise ValueError(f"Unexpected submissions shard for {ticker}: {name}")
    return ticker, f"shard_{name.removesuffix('.json')}", f"https://data.sec.gov/submissions/{name}"


def shard_jobs(universe, store):
    jobs = []
    for row in universe["securities"]:
        for role, cik in (("submissions", row["cik"]), ("successor_submissions", row.get("successor_cik"))):
            if not cik:
                continue
            _, content = read_source(store, row["ticker"], role)
            if content:
                payload = json.loads(content)
                if int(payload["cik"]) == int(cik):
                    jobs.extend(shard_job(row["ticker"], cik, part)
                                for part in overlapping_shards(payload, universe["window_start"], universe["as_of_date"]))
    return jobs


def add_sec_index(report, row, security, payload, snapshot, store, lower, upper, candidates):
    ticker, cik = security["ticker"], security["cik"]
    row["issuer_name"] = payload.get("name")
    row["cik"] = cik
    row["ticker_confirmed"] = ticker in payload.get("tickers", [])
    row["historical_mapping"] = security.get("historical", False)
    if not row["ticker_confirmed"] and not row["historical_mapping"]:
        row["state"] = "TICKER_NOT_CONFIRMED"
        return
    inputs = [(payload, snapshot)]
    row["historical_shards"] = []
    for part in overlapping_shards(payload, lower, upper):
        _, role, url = shard_job(ticker, cik, part)
        source, content = read_source(store, ticker, role)
        shard = {"url": url, "from": part["filingFrom"], "to": part["filingTo"],
                 "state": source["status"], "has_snapshot": bool(content)}
        if content:
            inputs.append((json.loads(content), source["snapshot"]))
            shard["sha256"] = source["snapshot"]["sha256"]
        row["historical_shards"].append(shard)
    filings = {}
    filing_dates = []
    for index_payload, proof in inputs:
        rows = index_payload["filings"]["recent"] if "filings" in index_payload else index_payload
        filing_dates.extend(rows["filingDate"])
        for entry in sec_candidates(ticker, cik, index_payload, lower, upper):
            filings.setdefault(entry["id"], {**entry, "index_url": proof["url"], "index_sha256": proof["sha256"]})
    candidates.extend(filings.values())
    report["gov_candidates"] += len(filings)
    row["index_earliest"] = min(filing_dates, default=None)
    row["index_latest"] = max((item for item in filing_dates if item <= upper), default=None)
    row["frontier"] = row["index_latest"]
    row["missing_shards"] = sum(not entry["has_snapshot"] for entry in row["historical_shards"])


def split_notice(ticker, snapshot, text, lower, upper):
    # Require a dated issuer release and a split expression tied to the common stock.
    anchor = re.search(rf"({US_DATE})\s*(?:[—–-]|/PRNewswire/ --)\s*.{{0,180}}?"
                       rf"\((?:NYSE|NASDAQ):\s*{re.escape(ticker)}\)", text, re.I)
    if not anchor:
        return None
    announced = date_value(anchor[1])
    if not lower <= announced <= upper:
        return None
    context = text[anchor.end():anchor.end() + 2700]
    match = re.search(r"split of its outstanding shares of common stock at a ratio of (\d+):(\d+)"
                      r"|a (ten)-for-(one) forward stock split of Broadcom.s common stock", context, re.I)
    if not match:
        return None
    new, old = (int(match[1]), int(match[2])) if match[1] else (10, 1)
    return {"event_id": key(ticker, "SPLIT_NOTICE", announced), "ticker": ticker, "route": "SPLIT_ANNOUNCEMENT",
            "status": "INDICATIVE", "effective_anchor": announced, "anchor_role": "announcement_date",
            "time_basis": "DATED_ANNOUNCEMENT", "fields": {
                "announcement_date": announced, "new_per_old": {"new": new, "old": old},
            }, "missing": ["completion_evidence"], "evidence": {
                "url": snapshot["url"], "sha256": snapshot["sha256"], "quote": match[0],
                "publication_quote": anchor[0],
                "locator": {"normalized_html_chars": [anchor.end() + match.start(), anchor.end() + match.end()]},
            }}


def stage2_events(lower, upper):
    location = ROOT / "runs/stage2/results.json"
    if not location.exists():
        return []
    events = []
    for row in read_json(location):
        fields = {name: value["value"] for name, value in row["fields"].items()}
        anchor = next((fields[name] for name in (
            "ex_date", "effective_date", "market_effective_date", "completion_date", "record_date",
            "announcement_date",
        ) if name in fields), None)
        if not anchor and fields.get("cash_distributions"):
            anchor = min(div["ex_date"] for div in fields["cash_distributions"])
        if anchor and lower <= anchor <= upper:
            events.append({"event_id": key(row["case_id"], row["as_of"]), "effective_anchor": anchor,
                           **row, "time_basis": "HISTORICAL_CUTOFF"})
    return events


def dated_dividend_identity(row):
    if row["route"] == "US-DIST":
        fields = {name: obj["value"] for name, obj in row["fields"].items()}
        amount = fields.get("amount_per_share")
    elif row["route"] == "CASH_DIVIDEND_HISTORY":
        fields = row["fields"]
        amount = fields.get("amount")
    else:
        return None
    if amount and fields.get("record_date") and fields.get("pay_date"):
        return row["ticker"], fields["record_date"], fields["pay_date"], Decimal(amount)
    return None


def supplemental_dividends(events, candidates, lower, upper):
    """Replay reviewed issuer documents from the daily search evidence archive."""
    archive = ROOT / "data/ai-batch"
    file = archive / "verified-dividends.json"
    if not file.is_file():
        return
    from ai_batch import pdf_page_text
    identity = {dated_dividend_identity(event) for event in events}
    filings = {(row["ticker"], row.get("accession")): row for row in candidates if row["source"] == "SEC_INDEX"}
    approved = {row["ticker"] for row in load_universe()["securities"]}
    for receipt in read_json(file):
        ticker = receipt["ticker"]
        if ticker not in approved:
            continue
        filing = filings.get((ticker, receipt.get("accession")))
        digest = receipt["sha256"]
        if not re.fullmatch(r"[a-f0-9]{64}", digest):
            raise ValueError("Invalid supplemental evidence hash")
        path = archive / "blobs" / digest
        if hashlib.sha256(path.read_bytes()).hexdigest() != digest:
            raise ValueError("Supplemental event evidence failed integrity verification")
        proof = {"url": receipt["url"], "sha256": digest, "method": "REVIEWED_ISSUER_REPORT"}
        if page := receipt.get("pdf_page"):
            if not filing or not lower <= filing["filed"] <= upper:
                continue
            text = pdf_page_text(path, page)
            terms = re.search(rf"On ({US_DATE}), the Board of Directors of Group Inc\. declared a dividend of "
                              rf"\$(\d+\.\d+) per common share to be paid on ({US_DATE}) "
                              rf"to common shareholders of record on ({US_DATE})", text)
            if ticker != "GS" or not terms:
                raise ValueError("The reviewed Goldman Sachs dividend no longer matches the archive")
            announced, amount, pay, record = terms.groups()
            announced, pay, record = map(date_value, (announced, pay, record))
            public_date = filing["filed"]
            proof["locator"] = {"pdf_page": page, "normalized_page_chars": list(terms.span())}
            dates = {}
        else:
            source, html = read_source(archive, ticker, receipt["role"])
            if not html or source["snapshot"]["sha256"] != digest or source["snapshot"]["url"] != receipt["url"]:
                raise ValueError("The reviewed issuer release does not match its archived source")
            from stage5 import normalized_html
            text = normalized_html(html)
            match = receipt["pattern"]
            terms = re.search(match, text, re.I)
            if not terms:
                raise ValueError(f"The reviewed {ticker} dividend no longer matches the archive")
            announced, record, pay = [date_value(terms[name]) for name in ("announced", "record", "pay")]
            amount = str(Decimal(terms["amount"]))
            public_date = announced
            proof["locator"] = {"normalized_html_chars": list(terms.span())}
            dates = {"ex_date": date_value(terms["ex"])} if terms.groupdict().get("ex") else {}
        if not (lower <= public_date <= upper and announced <= public_date <= record <= pay):
            continue
        match = ticker, record, pay, Decimal(amount)
        if match in identity:
            continue
        identity.add(match)
        anchor = record if lower <= record <= upper else announced
        yield {
            "event_id": key(ticker, "CA_HISTORY", record, pay, None),
            "ticker": ticker, "issuer": receipt.get("issuer", "Goldman Sachs"), "route": "US-DIST", "status": "INDICATIVE",
            "as_of": upper, "effective_anchor": anchor, "anchor_role": "record_date" if anchor == record else "announcement_date",
            "time_basis": "DATED_ISSUER_FILING", "missing": [field for field in ("ex_date", "currency") if field not in dates],
            "fields": {field: {"value": value, "evidence": [proof]} for field, value in {
                "announcement_date": announced, "record_date": record, "pay_date": pay,
                "amount_per_share": amount, **dates,
            }.items()},
            "documents": [{**proof, "role": "issuer_filing", "availability": "ARCHIVED",
                           "published_date": public_date}],
        }


def label_report(candidates, securities):
    if not LABELS.exists():
        return []
    grouped = {}
    for row in candidates:
        if row["source"] == "SEC_INDEX":
            grouped.setdefault(row["ticker"], []).append(row)
    results = []
    for label in read_json(LABELS):
        if label["ticker"] not in securities:
            continue
        issuer = sorted(grouped.get(label["ticker"], []), key=lambda r: (r["score"], r["filed"], r["accession"]), reverse=True)
        rank = next((i for i, row in enumerate(issuer, 1) if row["accession"] == label["accession"]), None)
        results.append({**label, "segment": securities[label["ticker"]]["segment"], "rank": rank,
                        "indexed": rank is not None, "top_10_hit": rank is not None and rank <= RANK_LIMIT})
    return results


def collection_history(store):
    runs = []
    for path in sorted((store / "runs").glob("*.json")):
        run = read_json(path)
        sources = run["sources"]
        runs.append({name: run[name] for name in ("mode", "started_at", "finished_at")} | {
            "input_scope": "discoveries" if run.get("candidate_followup") else
                           "historical_indexes" if run.get("historical_shards") else "base_sources",
            "tickers": len({row["ticker"] for row in sources}),
            "statuses": dict(sorted(Counter(row["status"] for row in sources).items())),
            "log_file": path.name,
        })
    return runs


def write_database(database, candidates, signals, events, coverage, texts):
    database.parent.mkdir(parents=True, exist_ok=True)
    with closing(sqlite3.connect(database)) as conn, conn:
        conn.executescript("""
            CREATE TABLE IF NOT EXISTS candidates (id TEXT PRIMARY KEY, ticker TEXT, source TEXT, filing_date TEXT, payload TEXT);
            CREATE INDEX IF NOT EXISTS candidates_ticker_date ON candidates(ticker, filing_date);
            CREATE TABLE IF NOT EXISTS dividend_signals (id TEXT PRIMARY KEY, ticker TEXT, period_end TEXT, payload TEXT);
            CREATE TABLE IF NOT EXISTS event_versions (
                event_id TEXT, version_id TEXT, ticker TEXT, route TEXT, effective_date TEXT, payload TEXT,
                PRIMARY KEY(event_id, version_id)
            );
            CREATE TABLE IF NOT EXISTS current_events (event_id TEXT PRIMARY KEY, version_id TEXT);
            CREATE TABLE IF NOT EXISTS source_coverage (ticker TEXT PRIMARY KEY, payload TEXT);
            CREATE VIRTUAL TABLE IF NOT EXISTS official_fts USING fts5(ticker UNINDEXED, kind UNINDEXED, url UNINDEXED, text);
        """)
        conn.execute("DELETE FROM official_fts")
        conn.execute("DELETE FROM candidates")
        conn.execute("DELETE FROM dividend_signals")
        conn.execute("DELETE FROM current_events")
        def dump(row):
            return json.dumps(row, ensure_ascii=False, sort_keys=True)
        conn.executemany("INSERT INTO candidates VALUES (?, ?, ?, ?, ?)", [
            (r["id"], r["ticker"], r["source"], r.get("filed"), dump(r)) for r in candidates
        ])
        conn.executemany("INSERT INTO dividend_signals VALUES (?, ?, ?, ?)", [
            (r["id"], r["ticker"], r["period_end"], dump(r)) for r in signals
        ])
        conn.executemany("INSERT OR REPLACE INTO source_coverage VALUES (?, ?)", [(r["ticker"], dump(r)) for r in coverage])
        for row in events:
            values = dump(row)
            # Source and field provenance are part of the archived conclusion.
            version = key(row["event_id"], values)
            conn.execute("INSERT OR IGNORE INTO event_versions VALUES (?, ?, ?, ?, ?, ?)",
                         (row["event_id"], version, row["ticker"], row["route"], row["effective_anchor"], values))
            conn.execute("INSERT INTO current_events VALUES (?, ?)", (row["event_id"], version))
        conn.executemany("INSERT INTO official_fts VALUES (?, ?, ?, ?)", texts)


def index(store=STORE, run=RUN, database=DATABASE, as_of=None, window_start=None):
    manifest = load_universe()
    if as_of is not None:
        datetime.strptime(as_of, "%Y-%m-%d")
        manifest = {**manifest, "window_end": as_of, "as_of_date": as_of}
    if window_start is not None:
        datetime.strptime(window_start, "%Y-%m-%d")
        if window_start > manifest["as_of_date"]:
            raise ValueError("The start of the history window must be on or before the cutoff.")
        manifest["window_start"] = window_start
    lower, upper = manifest["window_start"], min(manifest["window_end"], manifest["as_of_date"])
    securities = {row["ticker"]: row for row in manifest["securities"]}
    candidates, signals, coverage, texts = [], [], [], []
    events = [row for row in stage2_events(lower, upper) if row["ticker"] in securities]
    event_ids = {row["event_id"] for row in events}
    historical_matches = {identity: row for row in events if (identity := dated_dividend_identity(row))}
    for ticker, security in securities.items():
        report = {"ticker": ticker, "cik": security["cik"], "segment": security["segment"], "sources": {},
                  "gov_candidates": 0, "quarterly_signals": 0, "issuer_history_rows": 0}
        for _, role, url in jobs_for({"securities": [security]}):
            source, content = read_source(store, ticker, role)
            row = {"state": source["status"], "url": url, "has_snapshot": content is not None}
            snapshot = source.get("snapshot")
            if snapshot:
                row["sha256"] = snapshot["sha256"]
                row["retrieved_at"] = snapshot["retrieved_at"]
            if source.get("error"):
                row["error"] = source["error"]
            report["sources"][role] = row
            if content is None:
                continue
            if role.endswith("submissions"):
                payload = json.loads(content)
                profile = security if role == "submissions" else {
                    **security, "cik": security["successor_cik"], "historical": False,
                }
                if int(payload["cik"]) != int(profile["cik"]):
                    row["state"] = "IDENTITY_MISMATCH"
                    continue
                add_sec_index(report, row, profile, payload, snapshot, store, lower, upper, candidates)
                if security.get("history_source"):
                    row["identity_history_source"] = security["history_source"]
            elif role == "dividend_facts":
                payload = json.loads(content, parse_float=Decimal)
                facts = dividend_signals(ticker, security["cik"], snapshot, payload, lower, upper)
                signals.extend(facts)
                report["quarterly_signals"] = len(facts)
            else:
                rejected_rows = []
                history = list(issuer_rows(ticker, snapshot, content, lower, upper, rejected_rows=rejected_rows))
                if rejected_rows:
                    row["issuer_row_rejections"] = rejected_rows
                for event in history:
                    match = historical_matches.get(dated_dividend_identity(event))
                    if match is not None:
                        match.setdefault("retrospective_evidence", []).append(event)
                    elif event["event_id"] not in event_ids:
                        event_ids.add(event["event_id"])
                        events.append(event)
                report["issuer_history_rows"] += len(history)
                ir_links = list(find_ir_links(ticker, snapshot, content))
                candidates.extend(ir_links)
                page = PageText()
                page.feed(content)
                text = " ".join("".join(page.parts).split())
                texts.append((ticker, "OFFICIAL_IR_PAGE", url, text))
                notice = split_notice(ticker, snapshot, text, lower, upper)
                if notice and notice["event_id"] not in event_ids:
                    event_ids.add(notice["event_id"])
                    events.append(notice)
        coverage.append(report)
    candidates = list({row["id"]: row for row in candidates}.values())
    events.extend(supplemental_dividends(events, candidates, lower, upper))
    followups = []
    for path in sorted((store / "sources").glob("*-discovered_*.json")):
        item = read_json(path)
        ticker, role = item["ticker"], item["role"]
        if ticker not in securities:
            continue
        entry, html = read_source(store, ticker, role)
        followups.append({"ticker": ticker, "url": entry["url"], "status": entry["status"],
                          "has_snapshot": bool(html), "error": entry.get("error")})
        if html and entry["snapshot"]["content_type"] == "text/html":
            page = PageText()
            page.feed(html)
            texts.append((ticker, "DISCOVERED_OFFICIAL_DOCUMENT", entry["url"], " ".join("".join(page.parts).split())))
    texts.extend((r["ticker"], r["source"], r["url"], " ".join(str(r.get(k, "")) for k in (
        "form", "items", "filed", "period", "accession", "label"
    ))) for r in candidates)
    for event in events:
        event_type, event_type_label = EVENT_TYPES[event["route"]]
        event["event_type"] = event_type
        event["event_type_label"] = event_type_label
        proof = event.get("evidence", {})
        fields = event.get("fields", {})
        source_url = proof.get("url") or next((d["url"] for d in event.get("documents", [])
                                               if d["availability"] == "ARCHIVED"), "")
        searchable_kind = event["route"].replace("_", " ")
        if "SPLIT" in event["route"]:
            searchable_kind += " stock split"
        texts.append((event["ticker"], event["route"], source_url,
                      f"{searchable_kind} {event_type_label} {event['status']} {event['effective_anchor']} "
                      f"{proof.get('quote', '')} {json.dumps(fields, ensure_ascii=False)}"))
    labels = label_report(candidates, securities)
    state_counts = Counter(src["state"] for item in coverage for src in item["sources"].values())
    historical_shards = [shard for r in coverage for src in r["sources"].values()
                         for shard in src.get("historical_shards", [])]
    report = {
        "window": [lower, upper], "window_manifest_sha256": key(manifest),
        "securities": len(coverage), "tracked_sources": sum(state_counts.values()),
        "snapshot_sources": sum(s["has_snapshot"] for row in coverage for s in row["sources"].values()),
        "source_states": dict(sorted(state_counts.items())),
        "sec_indexed_securities": sum(row["gov_candidates"] > 0 for row in coverage),
        "historical_index_shards": {"required": len(historical_shards),
                                    "archived": sum(s["has_snapshot"] for s in historical_shards)},
        "issuer_history_securities": sum(row["issuer_history_rows"] > 0 for row in coverage),
        "discovered_documents": {"attempted": len(followups), "archived": sum(x["has_snapshot"] for x in followups),
                                  "states": dict(Counter(x["status"] for x in followups))},
        "candidates": dict(Counter(row["source"] for row in candidates)),
        "quarterly_signals": len(signals),
        "events_by_status": dict(Counter(row["status"] for row in events)),
        "events_by_type": dict(Counter(row["event_type_label"] for row in events)),
        "collection_runs": collection_history(store),
        "label_evaluation": {"sample": len(labels), "indexed_hits": sum(r["indexed"] for r in labels),
                             "top_10_hits": sum(r["top_10_hit"] for r in labels), "cases": labels},
        "metric_scope": {
            "filing_label_hits": "SEC metadata only; separate from downloading the primary filing or verifying its terms",
            "dividend_facts": "quarterly signals; cannot establish ex-date or individual events",
            "retrospective_issuer_history": "dated rows on current pages; publication at historical cutoff is unverified",
            "historical_coverage": "source scoped; absence in the archive does not establish no CA",
        },
    }
    write_database(database, candidates, signals, events, coverage, texts)
    run.mkdir(parents=True, exist_ok=True)
    for filename, payload in (("summary", report), ("coverage", coverage), ("events", events),
                              ("candidates", candidates), ("dividend-signals", signals), ("followups", followups)):
        put_json(run / f"{filename}.json", payload)
    print(json.dumps({key: value for key, value in report.items()
                      if key not in {"label_evaluation", "metric_scope", "collection_runs"}},
                     ensure_ascii=False, indent=2))
    return report


def search(database, query, ticker):
    terms = re.findall(r"[\w]+", query)
    if not terms:
        raise ValueError("Search requires at least one term")
    expression = " AND ".join(f'"{term}"' for term in terms)
    with closing(sqlite3.connect(database)) as conn:
        rows = conn.execute(
            """SELECT ticker, kind, url, snippet(official_fts, 3, '[', ']', ' … ', 18)
               FROM official_fts WHERE official_fts MATCH ? AND (? IS NULL OR ticker = ?)
               ORDER BY bm25(official_fts), ticker LIMIT 25""", (expression, ticker, ticker),
        )
        for row in rows:
            print(*row, sep=" | ")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--search", help="Search the local SQLite FTS index")
    parser.add_argument("--ticker", help="Limit search to this ticker")
    args = parser.parse_args()
    if args.search:
        search(DATABASE, args.search, args.ticker)
    else:
        index()

