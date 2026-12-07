"""Stage 2: verify curated events across a mixed batch of official snapshots."""

import argparse
import hashlib
import json
import re
import sqlite3
from contextlib import closing
from datetime import datetime
from decimal import Decimal
from fractions import Fraction
from pathlib import Path

from baseline import CASE_FILE, ROOT, US_DATE, PageText, date_value, evidence, load_snapshot, verify


MANIFEST = ROOT / "cases/multi-event.json"
TRADING_DAY = rf"(?:Monday|Tuesday|Wednesday|Thursday|Friday), ({US_DATE})"
HEADERS = "Declared Ex-Dividend Date Record Date Payment Date Amount Per Share"
DATE = r"(\d{1,2}/\d{1,2}/\d{4})"
DIVIDEND_ROW = re.compile(rf"{DATE} {DATE} {DATE} {DATE} \$(\d+\.\d+)")
REQUIRED = {
    "FORWARD_SPLIT": ("share_class", "new_per_old", "effective_date", "scheduled_trade_date"),
    "REVERSE_SPLIT": ("share_class", "new_per_old", "market_effective_date"),
    "SPIN_OFF": ("parent_ticker", "child_ticker", "child_per_parent", "record_date", "effective_date"),
    "CASH_MERGER": ("target_ticker", "acquirer_ticker", "cash_per_share", "completion_date"),
    "REGULAR_AND_SUPPLEMENTAL_DIVIDENDS": ("cash_distributions", "currency"),
}

PUBLICATION = {
    "nvda_terms": rf"({US_DATE}) Record quarterly revenue",
    "nvda_complete": rf"({US_DATE}) Download this Press Release",
    "lcid_terms": rf"({US_DATE}) PDF Version",
    "lcid_market": rf"({US_DATE}) Equity Corporate Actions Alert",
    "ge_terms": rf"({US_DATE}) \| by",
    "ge_complete": rf"({US_DATE})\s*[—–-]\s*GE Aerospace \(NYSE: GE\)",
    "gev_complete": rf"({US_DATE})\s+\d+\s*min read",
    "splk_terms": rf"({US_DATE})\s*[—–-]\s*Cisco \(NASDAQ: CSCO\) and Splunk",
    "splk_complete": rf"({US_DATE})\s*[—–-]\s*Cisco \(NASDAQ: CSCO\) today announced it completed",
    "splk_complete_ir": rf"({US_DATE}) /PRNewswire/ -- Cisco \(NASDAQ: CSCO\) today announced it completed",
    "main_terms": rf"({US_DATE}) /PRNewswire/ -- Main Street Capital Corporation \(NYSE: MAIN\)",
}

ORIGIN = {
    "splk_terms": "CISCO_PROPOSAL_2023",
    "splk_complete": "CISCO_COMPLETION_2024",
    "splk_complete_ir": "CISCO_COMPLETION_2024",
}


def parsed_date(value):
    return date_value(value) if "/" not in value else datetime.strptime(value, "%m/%d/%Y").date().isoformat()


class Claims:
    def __init__(self, source, text, published):
        self.source, self.text, self.published = source, text, published
        self.fields = []

    def match(self, pattern):
        return re.search(pattern, self.text, re.IGNORECASE)

    def add(self, name, value, match, method="DIRECT"):
        proof = evidence(
            self.source, match[0], {"normalized_html_chars": [match.start(), match.end()]}, method,
        )
        self.fields.append((name, value, proof))


def splits(role, data):
    if role == "nvda_terms":
        terms = data.match(r"announced a ten-for-one forward stock split of NVIDIA\S* issued common stock")
        if terms:
            data.add("share_class", "COMMON", terms)
            data.add("new_per_old", {"new": 10, "old": 1}, terms)
        trading = data.match(rf"Trading is expected to commence on a split-adjusted basis at market open on {TRADING_DAY}")
        if trading:
            data.add("scheduled_trade_date", parsed_date(trading[1]), trading)
        dividend = data.match(rf"equivalent to \$(\d+\.\d+) per share on a post-split basis and will be paid on {TRADING_DAY}")
        if dividend:
            data.add("separate_dividend_candidate",
                     {"amount": dividend[1], "currency_symbol": "$", "basis": "POST_SPLIT", "pay_date": parsed_date(dividend[2])},
                     dividend)
    elif role == "nvda_complete":
        match = data.match(rf"On ({US_DATE}), NVIDIA completed a ten-for-one forward stock split")
        if match:
            data.add("new_per_old", {"new": 10, "old": 1}, match)
            data.add("effective_date", parsed_date(match[1]), match)
    elif role == "lcid_market":
        match = data.match(r"Lucid Group, Inc\. \(LCID\) will effect a one-for-ten \(1-10\) reverse split of its Common Stock")
        if match:
            data.add("share_class", "COMMON", match)
            data.add("new_per_old", {"new": 1, "old": 10}, match)
        match = data.match(rf"reverse stock split will become effective on {TRADING_DAY}")
        if match:
            data.add("market_effective_date", parsed_date(match[1]), match)
        match = data.match(r"CUSIP number will change to (\d{9})")
        if match:
            data.add("new_cusip", match[1], match)
    elif role == "lcid_terms":
        match = data.match(rf"expected to be effective at 5:00 p\.m\., Eastern Time on ({US_DATE})")
        if match:
            data.add("scheduled_legal_effective_date", parsed_date(match[1]), match)


def spinoff(role, data):
    if role == "ge_terms":
        match = data.match(r"GE shareholders as of (March \d{1,2}) will be entitled to receive one share of GE Vernova for every four shares of GE owned")
        if match:
            data.add("record_date", parsed_date(f"{match[1]}, {data.published[:4]}"), match, "YEAR_FROM_RELEASE_DATE")
            data.add("child_per_parent", {"child": 1, "parent": 4}, match)
        match = data.match(r"Trading will start on the NYSE under the ticker [“\"'](GEV)[”\"']")
        if match:
            data.add("child_ticker", match[1], match)
    elif role == "ge_complete":
        match = data.match(
            rf"({US_DATE})\s*[—–-]\s*GE Aerospace \(NYSE: (GE)\) today announced its official launch"
            r".*?following the completion of the GE Vernova spin-off"
        )
        if match:
            data.add("parent_ticker", match[2], match)
            data.add("completion_report_date", parsed_date(match[1]), match)
    elif role == "gev_complete":
        match = data.match(r"This morning before market open, GE Vernova completed its spin-off from GE")
        if match:
            data.add("effective_date", data.published, match, "SAME_DAY_COMPLETION_RELEASE")
        match = data.match(r"receive[d]? one share of GE Vernova common stock for every four shares of GE common stock held")
        if match:
            data.add("child_per_parent", {"child": 1, "parent": 4}, match)


def merger(role, data):
    if role == "splk_terms":
        match = data.match(r"Cisco \(NASDAQ: (CSCO)\) and Splunk \(NASDAQ: (SPLK)\)")
        if match:
            data.add("acquirer_ticker", match[1], match)
            data.add("target_ticker", match[2], match)
        match = data.match(r"definitive agreement under which Cisco intends to acquire Splunk for \$(\d+(?:\.\d+)?) per share in cash")
        if match:
            data.add("proposed_cash_per_share", {"amount": str(Decimal(match[1])), "currency_symbol": "$"}, match)
    elif role in {"splk_complete", "splk_complete_ir"}:
        match = data.match(r"Cisco \(NASDAQ: (CSCO)\) today announced it completed the acquisition of Splunk")
        if match:
            data.add("completion_date", data.published, match, "DATED_COMPLETION_RELEASE")
            data.add("acquirer_ticker", match[1], match)
            cash = data.match(r"Cisco acquired Splunk for \$(\d+(?:\.\d+)?) per share in cash")
            if cash:
                data.add("cash_per_share", {"amount": str(Decimal(cash[1])), "currency_symbol": "$"}, cash)


def distributions(data):
    rows = []
    for category, title in (
        ("REGULAR_MONTHLY", r"Summary of Fourth Quarter 2025 Regular Monthly Dividends"),
        ("SUPPLEMENTAL", r"Supplemental Cash Dividend Payable in September 2025"),
    ):
        section = data.match(rf"{title} {HEADERS} ((?:{DIVIDEND_ROW.pattern} ?)+)")
        if section:
            for row in DIVIDEND_ROW.finditer(section[1]):
                rows.append({
                    "type": category, "announced_date": parsed_date(row[1]), "ex_date": parsed_date(row[2]),
                    "record_date": parsed_date(row[3]), "pay_date": parsed_date(row[4]),
                    "amount_per_share": row[5], "currency_symbol": "$",
                    "evidence": evidence(data.source, row[0], {
                        "section": title,
                        "normalized_html_chars": [section.start(1) + row.start(), section.start(1) + row.end()],
                    }),
                })
    marker = data.match(r"In addition to the regular monthly dividends.*?Board of Directors declared a supplemental cash dividend")
    if marker and {row["type"] for row in rows} == {"REGULAR_MONTHLY", "SUPPLEMENTAL"}:
        data.add("cash_distributions", rows, marker)


def extract(doc, cutoff):
    source, html = load_snapshot(doc)
    if html is None:
        return source, [], "SNAPSHOT_UNAVAILABLE"
    role = doc["role"]
    if role in ORIGIN:
        source["statement_group"] = ORIGIN[role]
    page = PageText()
    page.feed(html)
    text = " ".join("".join(page.parts).split())
    pub_pattern = PUBLICATION.get(role)
    publication = re.search(pub_pattern, text, re.IGNORECASE) if pub_pattern else None
    if not publication:
        return source, [], "PUBLICATION_DATE_UNVERIFIED"
    source["published_date"] = published = parsed_date(publication[1])
    source["publication_evidence"] = evidence(
        source, publication[0], {"normalized_html_chars": [publication.start(), publication.end()]}
    )
    if published > cutoff:
        return source, [], "AFTER_CUTOFF"
    claims = Claims(source, text, published)
    if role.startswith(("nvda_", "lcid_")):
        splits(role, claims)
    elif role.startswith(("ge_", "gev_")):
        spinoff(role, claims)
    elif role.startswith("splk_"):
        merger(role, claims)
    elif role == "main_terms":
        distributions(claims)
    return source, claims.fields, "EXTRACTED" if claims.fields else "UNPARSED"


def verify_event(case, cutoff):
    route = case["route"]
    fields, documents, checks, conflicts = {}, [], [], set()
    for doc in case["documents"]:
        source, candidates, outcome = extract(doc, cutoff)
        documents.append(source)
        checks.append({"document": doc["role"], "result": outcome})
        for field, value, proof in candidates:
            previous = fields.setdefault(field, {"value": value, "evidence": []})
            if previous["value"] == value:
                previous["evidence"].append(proof)
            else:
                conflicts.add(field)
                previous.setdefault("other_values", []).append({"value": value, "evidence": proof})

    if "new_per_old" in fields:
        ratio = fields["new_per_old"]["value"]
        fraction = Fraction(ratio["new"], ratio["old"])
        if (route == "FORWARD_SPLIT" and fraction <= 1) or (route == "REVERSE_SPLIT" and fraction >= 1):
            conflicts.add("new_per_old")
    if "cash_distributions" in fields:
        rows = fields["cash_distributions"]["value"]
        if any(row["announced_date"] > min(row["record_date"], row["ex_date"])
               or row["pay_date"] < max(row["record_date"], row["ex_date"]) for row in rows):
            conflicts.add("cash_distributions")
    missing = [field for field in REQUIRED[route] if field not in fields]
    checks.extend({"field": field, "result": "CONFLICT" if field in conflicts else "MISSING" if field in missing else "SUPPORTED"}
                  for field in REQUIRED[route])
    notes = []
    flags = []
    if route == "CASH_MERGER":
        notes.extend(field for field in ("currency", "share_conversion_filing") if field not in fields)
    if route == "REVERSE_SPLIT" and "legal_effective_date" not in fields:
        notes.append("legal_effective_date")
    if "separate_dividend_candidate" in fields:
        flags.append("SEPARATE_DIVIDEND_IN_SPLIT_RELEASE")
    if "cash_distributions" in fields:
        flags.append("REGULAR_AND_SUPPLEMENTAL_DISCLOSED_TOGETHER")
    return {
        "case_id": case["id"], "ticker": case["ticker"], "issuer": case["issuer"], "route": route,
        "as_of": cutoff, "rule_version": "multi-event-v1", "scope": "CURATED_OFFICIAL_DOCUMENTS",
        "verified_contract": list(REQUIRED[route]),
        "status": "BLOCKED" if missing or conflicts else "VERIFIED",
        "fields": fields, "missing": missing, "conflicts": sorted(conflicts),
        "flags": flags, "review_fields": notes, "documents": documents, "checks": checks,
    }


def replay(output, database):
    batch = []
    for case in json.loads(CASE_FILE.read_text(encoding="utf-8")):
        batch.append({"case_id": f"{case['ticker'].lower()}-dist", **verify(case)})
    for case in json.loads(MANIFEST.read_text(encoding="utf-8")):
        batch.append(verify_event(case, case["as_of"]))
        if "control_cutoff" in case:
            batch.append(verify_event(case, case["control_cutoff"]))
    output.parent.mkdir(parents=True, exist_ok=True)
    database.parent.mkdir(parents=True, exist_ok=True)
    with closing(sqlite3.connect(database)) as conn, conn:
        conn.execute("""CREATE TABLE IF NOT EXISTS event_replays (
            case_id TEXT, as_of TEXT, rule_version TEXT, lineage TEXT, ticker TEXT, route TEXT, status TEXT,
            result_json TEXT, PRIMARY KEY (case_id, as_of, rule_version, lineage)
        )""")
        for row in batch:
            payload = json.dumps(row, ensure_ascii=False, sort_keys=True)
            lineage = hashlib.sha256(payload.encode("utf-8")).hexdigest()
            conn.execute("INSERT OR IGNORE INTO event_replays VALUES (?, ?, ?, ?, ?, ?, ?, ?)", (
                row["case_id"], row["as_of"], row["rule_version"], lineage, row["ticker"], row["route"],
                row["status"], payload,
            ))
    output.write_text(json.dumps(batch, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    for row in batch:
        print(row["ticker"], row["route"], row["as_of"], row["status"], "missing:", ", ".join(row["missing"]) or "-")
    return batch


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=ROOT / "runs/stage2/results.json")
    parser.add_argument("--database", type=Path, default=ROOT / "data/ca.sqlite3")
    args = parser.parse_args()
    replay(args.output, args.database)

