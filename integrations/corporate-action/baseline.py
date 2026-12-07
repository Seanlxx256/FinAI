"""Replay the two curated US-DIST cases from checksummed official snapshots."""

import argparse
import hashlib
import json
import re
import sqlite3
from datetime import date, datetime
from decimal import Decimal
from html.parser import HTMLParser
from pathlib import Path

from fetch import CASE_FILE, ROOT, SNAPSHOTS, require_official_url


RULE_VERSION = "us-dist-stage1-v1"
MONTH = r"(?:Jan(?:uary)?|Feb(?:ruary)?|Mar(?:ch)?|Apr(?:il)?|May|Jun(?:e)?|Jul(?:y)?|Aug(?:ust)?|Sept?(?:ember)?|Oct(?:ober)?|Nov(?:ember)?|Dec(?:ember)?)"
US_DATE = rf"{MONTH}\.? \d{{1,2}}, \d{{4}}"
DAY_FIRST = rf"\d{{1,2}} {MONTH} \d{{4}}"
AMOUNT = r"(?:US)?\$\s*(?P<amount>\d+\.\d+) per share"
PATTERNS = {
    "microsoft_release": (
        rf"REDMOND, Wash\.\s*[—–-]\s*(?P<announcement>{US_DATE})"
        rf".*?declared a quarterly dividend of {AMOUNT}\. "
        rf"The dividend is payable (?P<pay>{US_DATE}), to shareholders of record on "
        rf"(?P<record>{US_DATE})\. The ex-dividend date will be (?P<ex>{US_DATE})\."
    ),
    "apple_release": (
        rf"Apple[’']s board of directors has declared a cash dividend of {AMOUNT}"
        rf" of the Company[’']s common stock.*?The dividend is payable on "
        rf"(?P<pay>{US_DATE}) to shareholders of record as of the close of business on (?P<record>{US_DATE})\."
    ),
    "apple_release_currency": (
        rf"Apple[’']s board of directors has declared a cash dividend of {AMOUNT}"
        rf" of the Company[’']s common stock.*?The dividend is payable on "
        rf"(?P<pay>{DAY_FIRST}) PT to shareholders of record as of the close of business on (?P<record>{DAY_FIRST}) PT\."
    ),
}
REQUIRED = ("announcement_date", "amount_per_share", "currency", "record_date", "pay_date", "ex_date")


class PageText(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.parts = []
        self.hidden = None

    def handle_starttag(self, tag, attrs):
        if tag in {"script", "style"}:
            self.hidden = tag
        if tag in {"p", "div", "br", "tr", "td", "time"}:
            self.parts.append(" ")

    def handle_endtag(self, tag):
        if tag == self.hidden:
            self.hidden = None
        if tag in {"p", "div", "tr", "td", "time"}:
            self.parts.append(" ")

    def handle_data(self, data):
        if self.hidden is None:
            self.parts.append(data)


def date_value(value):
    value = value.replace(".", "").replace("Sept ", "Sep ")
    for fmt in ("%B %d, %Y", "%b %d, %Y", "%d %B %Y", "%d %b %Y"):
        try:
            return datetime.strptime(value, fmt).date().isoformat()
        except ValueError:
            continue
    raise ValueError(f"Unrecognized date: {value}")


def load_snapshot(doc):
    role = doc["role"]
    require_official_url(doc["url"])
    manifest = SNAPSHOTS / f"{role}.json"
    if not manifest.exists():
        attempt = SNAPSHOTS / f"{role}.attempt.json"
        details = json.loads(attempt.read_text(encoding="utf-8")) if attempt.exists() else {}
        return {"role": role, "url": doc["url"], "availability": "MISSING", "attempt": details}, None
    metadata = json.loads(manifest.read_text(encoding="utf-8"))
    require_official_url(metadata["final_url"])
    digest = metadata["sha256"]
    if metadata["url"] != doc["url"] or not re.fullmatch(r"[a-f0-9]{64}", digest):
        raise ValueError(f"Invalid snapshot manifest: {role}")
    suffix = "json" if metadata.get("content_type") == "application/json" else "html"
    snapshot = SNAPSHOTS / f"{digest}.{suffix}"
    body = snapshot.read_bytes()
    if hashlib.sha256(body).hexdigest() != digest:
        raise ValueError(f"Snapshot checksum mismatch: {role}")
    source = {"role": role, "availability": "ARCHIVED", "file": str(snapshot.relative_to(ROOT)), **metadata}
    return source, body.decode(metadata["charset"])


def evidence(source, quote, locator, method="DIRECT"):
    return {"url": source["url"], "sha256": source["sha256"], "locator": locator, "quote": quote, "method": method}


def release_fields(source, html, cutoff):
    parser = PageText()
    parser.feed(html)
    text = " ".join("".join(parser.parts).split())
    role = source["role"]
    match = re.search(PATTERNS[role], text)
    if role.startswith("apple"):
        date_format = DAY_FIRST if role.endswith("currency") else US_DATE
        published = re.search(rf"PRESS RELEASE\s+({date_format})", text, re.IGNORECASE)
    else:
        published = None
    if not match or (role.startswith("apple") and not published):
        return {}, "DECLARATION_OR_DATE_NOT_PARSED"
    release_date = date_value(published[1] if published else match["announcement"])
    source["published_date"] = release_date
    if release_date > cutoff:
        return {}, "AFTER_CUTOFF"
    if role == "microsoft_release" and not re.search(r"Nasdaq\s+[“\"']?MSFT", text):
        return {}, "TICKER_NOT_FOUND_IN_RELEASE"
    proof = evidence(source, match[0], {"normalized_html_chars": [match.start(), match.end()]})
    values = {"amount_per_share": str(Decimal(match["amount"]))}
    for group, field in (("record", "record_date"), ("pay", "pay_date"), ("ex", "ex_date")):
        if match.groupdict().get(group):
            values[field] = date_value(match[group])
    fields = {name: (value, proof) for name, value in values.items()}
    if published and role == "apple_release":
        fields["announcement_date"] = (release_date, evidence(
            source, published[0], {"normalized_html_chars": [published.start(), published.end()]}
        ))
    if role == "microsoft_release":
        fields["announcement_date"] = (release_date, proof)
    if role == "apple_release_currency" and re.search(r"US\$\s*\d", match[0]):
        fields["currency"] = ("USD", proof)
    return fields, "EXTRACTED"


def microsoft_currency(source, payload, fields, cutoff):
    """Use XBRL's explicit currency only for the matching declared quarter."""
    data = json.loads(payload, parse_float=Decimal)
    if data.get("cik") != 789019 or data.get("tag") != "CommonStockDividendsPerShareDeclared":
        return None
    if not {"announcement_date", "amount_per_share"} <= fields.keys():
        return None
    declared = date.fromisoformat(fields["announcement_date"]["value"])
    units = data.get("units", {})
    matches = []
    for unit, facts in units.items():
        if not re.fullmatch(r"[A-Z]{3}/shares", unit):
            continue
        for index, fact in enumerate(facts):
            start, end = fact.get("start"), fact.get("end")
            if not start or not end or not fact.get("filed"):
                continue
            first, last = date.fromisoformat(start), date.fromisoformat(end)
            if first <= declared <= last and 75 <= (last - first).days <= 105 and fact["filed"] <= cutoff:
                matches.append((unit, index, fact))
    pairs = {(unit, Decimal(str(fact["val"]))) for unit, _, fact in matches}
    if len(pairs) != 1 or pairs.pop() != ("USD/shares", Decimal(fields["amount_per_share"]["value"])):
        return None
    unit, index, fact = min(matches, key=lambda row: (row[2]["filed"], row[1]))
    proof = evidence(source, f"unit={unit}; period={fact['start']}..{fact['end']}; value={fact['val']}; filing={fact['accn']}",
                     {"json_pointer": f"/units/USD~1shares/{index}", "filed": fact["filed"]},
                     "QUARTER_MATCH_WITH_ISSUER_DECLARATION")
    return "USD", proof


def verify(case):
    fields, documents, checks = {}, [], []
    conflicts = set()
    for doc in case["documents"]:
        source, payload = load_snapshot(doc)
        documents.append(source)
        if payload is None:
            checks.append({"document": doc["role"], "result": "SNAPSHOT_UNAVAILABLE"})
            continue
        role = doc["role"]
        if role in PATTERNS:
            candidates, outcome = release_fields(source, payload, case["as_of"])
            if role == "apple_release_currency":
                anchors = ("amount_per_share", "record_date", "pay_date")
                if any(name not in candidates or name not in fields or fields[name]["value"] != candidates[name][0]
                       for name in anchors):
                    candidates, outcome = {}, "LOCALIZED_RELEASE_NOT_ANCHORED"
        elif role == "microsoft_dividends_xbrl":
            currency = microsoft_currency(source, payload, fields, case["as_of"])
            candidates = {"currency": currency} if currency else {}
            outcome = "QUARTER_CURRENCY_CORROBORATED" if currency else "QUARTER_NOT_CORROBORATED"
        else:
            candidates, outcome = {}, "SUPPLEMENTAL_ARCHIVE"
        checks.append({"document": role, "result": outcome})
        for field, (value, proof) in candidates.items():
            record = fields.setdefault(field, {"value": value, "evidence": []})
            if record["value"] != value:
                conflicts.add(field)
                record.setdefault("other_values", []).append({"value": value, "evidence": proof})
            else:
                record["evidence"].append(proof)
    missing = [name for name in REQUIRED if name not in fields]
    ordering = [
        ("announcement_date", "ex_date"),
        ("announcement_date", "record_date"),
        ("record_date", "pay_date"),
        ("ex_date", "pay_date"),
    ]
    inconsistent = []
    for first, second in ordering:
        if first not in fields or second not in fields:
            result = "SKIP_MISSING"
        elif fields[first]["value"] > fields[second]["value"]:
            result = "FAIL"
            inconsistent.append([first, second])
        else:
            result = "PASS"
        checks.append({"rule": "DATE_ORDER", "fields": [first, second], "result": result})
    checks.extend({"field": name, "result": "CONFLICT" if name in conflicts else "MISSING" if name in missing else "SUPPORTED"}
                  for name in REQUIRED)
    return {
        "ticker": case["ticker"], "issuer": case["issuer"], "route": "US-DIST",
        "as_of": case["as_of"], "rule_version": RULE_VERSION, "scope": "CURATED_OFFICIAL_DOCUMENTS",
        "status": "BLOCKED" if missing or conflicts or inconsistent else "VERIFIED",
        "missing": missing, "conflicts": sorted(conflicts), "fields": fields,
        "documents": documents, "checks": checks,
    }


def replay(output, database):
    cases = json.loads(CASE_FILE.read_text(encoding="utf-8"))
    results = [verify(case) for case in cases]
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(results, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    database.parent.mkdir(parents=True, exist_ok=True)
    connection = sqlite3.connect(database)
    try:
        with connection:
            connection.execute("""CREATE TABLE IF NOT EXISTS case_results (
                ticker TEXT, as_of TEXT, rule_version TEXT, lineage TEXT, status TEXT, result_json TEXT,
                PRIMARY KEY (ticker, as_of, rule_version, lineage)
            )""")
            for result in results:
                payload = json.dumps(result, ensure_ascii=False, sort_keys=True)
                lineage = hashlib.sha256(payload.encode("utf-8")).hexdigest()
                connection.execute("INSERT OR IGNORE INTO case_results VALUES (?, ?, ?, ?, ?, ?)",
                                   (result["ticker"], result["as_of"], RULE_VERSION, lineage, result["status"], payload))
                print(result["ticker"], result["status"], "missing:", ", ".join(result["missing"]) or "-")
    finally:
        connection.close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=ROOT / "runs/stage1/results.json")
    parser.add_argument("--database", type=Path, default=ROOT / "data/ca.sqlite3")
    args = parser.parse_args()
    replay(args.output, args.database)
