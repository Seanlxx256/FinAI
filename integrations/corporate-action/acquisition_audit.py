"""Independently inspect issuer dividend tables and nominate unread SEC filings."""

import re
from collections import Counter, defaultdict
from decimal import Decimal, InvalidOperation
from urllib.parse import urljoin, urlsplit

from stage3 import TablesAndLinks, read_source, table_date
from stage3_collect import STORE


def amount_value(raw):
    if not isinstance(raw, (str, Decimal, int)) or isinstance(raw, bool):
        return None
    text = re.sub(r"^(?:USD\s*|US\$\s*|\$\s*)", "", str(raw).strip(), flags=re.I)
    if not re.fullmatch(r"\d+(?:\.\d+)?", text):
        return None
    try:
        return str(Decimal(text).normalize())
    except InvalidOperation:
        return None


def header_positions(cells):
    roles = {}
    for index, cell in enumerate(cells):
        label = re.sub(r"[^a-z ]", " ", cell.casefold())
        if "record" in label:
            roles["record_date"] = index
        elif re.search(r"\b(?:pay|payable|payment|paid)\b", label):
            roles["pay_date"] = index
        elif re.search(r"\b(?:amount|dividend|distribution|share)\b", label) and not re.search(
                r"\b(?:type|date|ex|declaration|declared|announcement|year)\b", label):
            roles["amount"] = index
        elif label.strip() in {"type", "dividend type", "distribution type"}:
            roles["distribution_type"] = index
    return roles


def table_candidates(html, lower, upper):
    parser = TablesAndLinks()
    parser.feed(html)
    for table_no, rows in enumerate(parser.tables):
        roles = {}
        leading_year = False
        for row_no, cells in enumerate(rows):
            columns = header_positions(cells)
            if {"record_date", "pay_date", "amount"} <= columns.keys():
                roles = columns
                leading_year = cells[0].strip().casefold() == "year"
                continue
            if not roles:
                continue
            row = ["", *cells] if leading_year and len(cells) == max(roles.values()) else cells
            if len(row) <= max(roles.values()):
                continue
            amount = amount_value(row[roles["amount"]])
            if amount is None:
                continue
            try:
                record = table_date(row[roles["record_date"]])
                payment = table_date(row[roles["pay_date"]])
            except ValueError:
                continue
            if not lower <= record <= upper or payment < record:
                continue
            category = row[roles["distribution_type"]].strip() if "distribution_type" in roles else None
            yield {"record_date": record, "pay_date": payment, "amount": amount, "distribution_type": category,
                   "locator": {"table_index": table_no, "row_index": row_no}, "cells": cells}


def dividend_records(events):
    result = defaultdict(list)
    for event in events:
        if event.get("event_type") != "CASH_DIVIDEND":
            continue
        fields = {name: value.get("value", value) if isinstance(value, dict) else value
                  for name, value in event["fields"].items()}
        for row in fields.get("cash_distributions", [fields]):
            amount = amount_value(row.get("amount_per_share", row.get("amount")))
            if amount is not None and row.get("record_date") and row.get("pay_date"):
                item = {**row, "amount": amount, "event_id": event["event_id"]}
                result[event["ticker"]].append(item)
    return result


def distribution_class(value):
    text = (value or "").casefold()
    for name in ("supplemental", "special", "regular"):
        if name in text:
            return name
    return None


def classify(candidate, records):
    dated = [row for row in records if (row["record_date"], row["pay_date"]) ==
             (candidate["record_date"], candidate["pay_date"])]
    want = distribution_class(candidate.get("distribution_type"))
    exact = [row for row in dated if row["amount"] == candidate["amount"] and
             (not want or distribution_class(row.get("distribution_type", row.get("type"))) in {None, want})]
    near = [row for row in records if row["amount"] == candidate["amount"] and
            (row["record_date"] == candidate["record_date"] or row["pay_date"] == candidate["pay_date"])]
    if len(exact) == 1:
        return "MATCHED", [exact[0]["event_id"]]
    if exact or dated or near:
        return "REVIEW_POSSIBLE_MATCH", sorted({row["event_id"] for row in (exact or dated or near)})
    return "POSSIBLE_OMISSION", []


def sec_index_url(row):
    url = urlsplit(row["url"])
    prefix = re.match(r"^/Archives/edgar/data/\d+/\d{18}/", url.path)
    accession = row["accession"]
    if url.netloc == "www.sec.gov" and prefix and re.fullmatch(r"\d{10}-\d{2}-\d{6}", accession):
        return f"https://www.sec.gov{prefix[0]}{accession}-index.htm"
    return None


def exhibit_links(index_url, html):
    index = urlsplit(index_url)
    directory = index.path.rsplit("/", 1)[0] + "/"
    parser = TablesAndLinks()
    parser.feed(html)
    exhibits = {}
    for table in parser.tables:
        for cells in table:
            exhibit = next((cell for cell in cells if re.match(r"^EX-(?:2|3|99)(?:\.|$)", cell, re.I)), None)
            if not exhibit:
                continue
            for href, label in parser.links:
                if not href or label not in cells:
                    continue
                url = urlsplit(urljoin(index_url, href))
                if (url.scheme, url.netloc) == ("https", index.netloc) and url.path.startswith(directory):
                    exhibits[url.geturl()] = {"url": url.geturl(), "type": exhibit}
    return list(exhibits.values())[:12]


def acquisition_audit(data, store=STORE, sec_per_ticker=2, archived_urls=()):
    lower, upper = data["summary"]["window"]
    records = dividend_records(data["events"])
    findings = []
    for security in data["coverage"]:
        ticker = security["ticker"]
        scanned = False
        for role, entry in security["sources"].items():
            if not role.startswith("ir_") or not entry["has_snapshot"]:
                continue
            source, html = read_source(store, ticker, role, expected_digest=entry.get("sha256"))
            if html is None or source["snapshot"]["sha256"] != entry.get("sha256"):
                continue
            snapshot = source["snapshot"]
            for row in table_candidates(html, lower, upper):
                scanned = True
                state, matches = classify(row, records[ticker])
                findings.append({"ticker": ticker, "kind": "ISSUER_DIVIDEND_ROW", "state": state,
                                 "url": snapshot["url"], "sha256": snapshot["sha256"], "role": role,
                                 "time_basis": "RETROSPECTIVE_ISSUER_PAGE", "matches": matches, **row})
        if not scanned:
            findings.append({"ticker": ticker, "kind": "ISSUER_DIVIDEND_COVERAGE",
                             "state": "COVERAGE_UNKNOWN", "reason": "NO_PARSEABLE_IN_WINDOW_DIVIDEND_TABLE"})

    archived = {row["url"] for row in data["followups"] if row["has_snapshot"]} | set(archived_urls)
    for event in data["events"]:
        archived.update(doc["url"] for doc in event.get("documents", []) if doc.get("availability") == "ARCHIVED")
    by_ticker = defaultdict(list)
    for row in data["candidates"]:
        if row["source"] == "SEC_INDEX" and row["score"] < 8 and row["url"] not in archived:
            by_ticker[row["ticker"]].append(row)
    for ticker, rows in sorted(by_ticker.items()):
        buckets = (
            [r for r in rows if r["form"] in {"8-K", "8-K/A", "6-K", "6-K/A"}],
            [r for r in rows if r["form"].startswith(("10-K", "10-Q"))],
        )
        picked = []
        for bucket in buckets:
            if bucket and len(picked) < sec_per_ticker:
                picked.append(max(bucket, key=lambda r: (r["filed"], r["accession"])))
        for row in picked:
            findings.append({"ticker": ticker, "kind": "SEC_UNREAD_SAMPLE", "state": "BODY_NOT_ARCHIVED",
                             "sample_method": "LATEST_CURRENT_REPORT_AND_LATEST_PERIODIC_REPORT",
                             **{k: row[k] for k in ("url", "accession", "form", "score", "filed", "items",
                                                   "index_url", "index_sha256")},
                             "filing_index": sec_index_url(row)})
    summary = {
        "states": dict(Counter(row["state"] for row in findings)),
        "issuer_table_securities": len({r["ticker"] for r in findings if r["kind"] == "ISSUER_DIVIDEND_ROW"}),
        "sec_sample_securities": len({r["ticker"] for r in findings if r["kind"] == "SEC_UNREAD_SAMPLE"}),
        "sec_eligible_unarchived": sum(map(len, by_ticker.values())),
        "scope": "Issuer dividend rows use record date. SEC low-score review is a bounded sample.",
    }
    return findings, summary
