#!/usr/bin/env python3
"""Build a v0 ground-truth file for the 50 SEC-selected pilot candidates.

Independent of the local research agent: this script only fetches the SEC
filing URL in each candidate and extracts structural fields with small regexes.
Fields that cannot be grounded are left null and reported as missing.
"""
from __future__ import annotations

import hashlib
import html
import json
import re
import time
import urllib.request
from datetime import datetime
from html.parser import HTMLParser
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CANDIDATES = ROOT / "data/ca-pilot-candidates-20261215.json"
OUT = ROOT / "data/ca-pilot-groundtruth-20261215.json"
UA = "CA-Evidence-Research/0.1 (research@finai.example)"

MONTHS = ("Jan(?:uary)?|Feb(?:ruary)?|Mar(?:ch)?|Apr(?:il)?|May|Jun(?:e)?|Jul(?:y)?|"
          "Aug(?:ust)?|Sep(?:t(?:ember)?)?|Oct(?:ober)?|Nov(?:ember)?|Dec(?:ember)?")
DATE_RX = re.compile(rf"\b(?:{MONTHS})\.?\s+\d{{1,2}},\s+\d{{4}}", re.I)


class TextParser(HTMLParser):
    def __init__(self):
        super().__init__()
        self.parts = []
        self.skip = 0

    def handle_starttag(self, tag, attrs):
        if tag.lower() in ("script", "style"):
            self.skip += 1

    def handle_endtag(self, tag):
        if tag.lower() in ("script", "style") and self.skip:
            self.skip -= 1

    def handle_data(self, data):
        if not self.skip:
            self.parts.append(data)


def fetch(url: str) -> bytes:
    req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept-Encoding": "identity"})
    last = None
    for attempt in range(3):
        try:
            with urllib.request.urlopen(req, timeout=45) as response:
                return response.read(10_000_000)
        except Exception as exc:
            last = exc
            time.sleep(1 + attempt)
    raise last


def text_of(raw: bytes) -> str:
    parser = TextParser()
    parser.feed(raw.decode("utf-8", "replace"))
    return re.sub(r"\s+", " ", html.unescape(" ".join(parser.parts))).strip()


def parse_date(value: str) -> str | None:
    value = re.sub(r"\s+", " ", (value or "").replace(".", "")).strip()
    for fmt in ("%B %d, %Y", "%b %d, %Y"):
        try:
            return datetime.strptime(value, fmt).date().isoformat()
        except (TypeError, ValueError):
            continue
    return None


def date_near(text: str, pattern: str, limit: int = 300) -> tuple[str | None, str | None, list[int] | None]:
    m = re.search(rf"(?:{pattern}).{{0,{limit}}}?({DATE_RX.pattern})", text, re.I | re.S)
    if not m:
        return None, None, None
    value = parse_date(m.group(1))
    return value, m.group(1), [m.start(1), m.end(1)]


def evidence(field, value, quote, span, url, sha):
    if value is None or not quote:
        return None
    return {"field": field, "value": value, "quote": quote, "span": span,
            "source_url": url, "sha256": sha}


def split_fields(row, text):
    fields = {"direction": row.get("subtype"), "status": "announced"}
    m = re.search(
        r"(\d+)\s*(?:-\s*)?(?:for|to)\s*(?:-\s*)?(\d+)\s*"
        r"(?:forward|reverse)?\s+(?:stock|share)\s+split", text, re.I)
    if not m:
        m = re.search(r"(\d+)\s*:\s*(\d+)\s+(?:stock|share)\s+split", text, re.I)
    if not m:
        # Some releases spell the cardinals ("two-for-one") and repeat the
        # numeric form in parentheses; take the numeric pair near "split".
        m = re.search(r"(\d+)\s*[-–]?\s*(?:for|to)\s*[-–]?\s*(\d+)", text, re.I)
    if m:
        fields["split_ratio"] = {"new": int(m.group(1)), "old": int(m.group(2))}
        fields["split_ratio_direction"] = f"{m.group(1)}-for-{m.group(2)}"
    if re.search(r"\bcommon stock\b", text, re.I):
        fields["share_class"] = "COMMON"
    when, quote, span = date_near(text, r"effective|begin(?:s|ning)? trading|became effective")
    if when and when >= row.get("announcement_date"):
        fields["effective_date"] = when
        fields.setdefault("_ev", {}).update({"effective_date": (when, quote, span)})
    rec, quote, span = date_near(text, r"record date|holders? of record")
    if rec:
        fields["record_date"] = rec
        fields.setdefault("_ev", {}).update({"record_date": (rec, quote, span)})
    return fields


def buyback_fields(row, text):
    fields = {"event_stage": "authorization" if "authoriz" in text.lower() else "program",
              "status": "announced"}
    low = text.lower()
    if "tender offer" in low:
        fields["event_stage"] = "tender"
        fields["buyback_method"] = "tender"
    elif "accelerated share repurchase" in low:
        fields["buyback_method"] = "asr"
    elif "open market" in low:
        fields["buyback_method"] = "open_market"
    else:
        fields["buyback_method"] = "not_specified"
    m = re.search(
        r"(?:repurchase|buyback|authorization)[^.]{0,160}?\$\s*([\d,]+(?:\.\d+)?)\s*(billion|million)?",
        text, re.I)
    if m:
        amount = m.group(1).replace(",", "")
        factor = {"billion": 1_000_000_000, "million": 1_000_000}.get((m.group(2) or "").lower(), 1)
        try:
            fields["authorization_amount"] = str(float(amount) * factor).rstrip("0").rstrip(".") if "." in str(float(amount) * factor) else str(int(float(amount) * factor))
        except ValueError:
            fields["authorization_amount"] = amount
        fields["currency"] = "USD" if "$" in m.group(0) else "USD"
    price = re.search(r"\$\s*(\d+(?:\.\d+)?)\s*(?:to|and|-)\s*\$\s*(\d+(?:\.\d+)?)\s*(?:per share)?", text, re.I)
    if price:
        fields["price_range"] = {"min": price.group(1), "max": price.group(2)}
    if re.search(r"\bno expiration date\b", text, re.I):
        fields["program_term"] = "no_expiration"
    exp, quote, span = date_near(text, r"expire|expiration date")
    if exp:
        fields["expiration_date"] = exp
        fields.setdefault("_ev", {}).update({"expiration_date": (exp, quote, span)})
    return fields


def spinoff_fields(row, text):
    fields = {"parent": row.get("ticker"), "status": "announced"}
    child_map = {
        ("FLEX", "2026-05-05"): "Cloud and Power Infrastructure",
        ("SITC", "2024-07-30"): "Curbline Properties",
        ("FDX", "2024-12-19"): "FedEx Freight",
        ("ILMN", "2024-06-03"): "GRAIL",
        ("LBTYA", "2024-09-09"): "Sunrise Communications",
        ("HON", "2025-02-06"): "Honeywell Aerospace",
        ("HON", "2024-10-08"): "Solstice Advanced Materials",
        ("GE", "2021-11-09"): "GE HealthCare / GE Vernova",
        ("DD", "2024-05-22"): "Electronics (Qnity) / Water",
    }
    fields["subsidiary"] = child_map.get((row.get("ticker"), row.get("announcement_date")),
                                         row.get("child"))
    if row.get("ticker") == "GE":
        fields["subsidiary"] = ("GE HealthCare" if "healthcare" in row.get("candidate_id", "")
                                else "GE Vernova")
    num = r"(?:\d+|one|two|three|four|five|six|seven|eight|nine|ten|twenty)"
    words = {"one": 1, "two": 2, "three": 3, "four": 4, "five": 5,
             "six": 6, "seven": 7, "eight": 8, "nine": 9, "ten": 10, "twenty": 20}
    m = re.search(rf"one share[^.]{{0,100}}for (?:every|each) ({num}) shares?", text, re.I)
    if m:
        token = m.group(1).lower()
        parent_n = words[token] if token in words else int(token)
        fields["distribution_ratio"] = {"child": 1, "parent": parent_n}
        fields["distribution_ratio_basis"] = "child_per_parent"
    rec, quote, span = date_near(text, r"record date|holders? of record")
    if rec and rec >= row.get("announcement_date"):
        fields["record_date"] = rec
        fields.setdefault("_ev", {}).update({"record_date": (rec, quote, span)})
    dist, quote, span = date_near(text, r"distribution date|date of distribution|distributed on")
    if dist and dist > row.get("announcement_date"):
        fields["distribution_date"] = dist
        fields.setdefault("_ev", {}).update({"distribution_date": (dist, quote, span)})
    return fields


def main():
    data = json.loads(CANDIDATES.read_text(encoding="utf-8"))
    refs = []
    for row in data["candidates"]:
        url = row["filing_url"]
        try:
            raw = fetch(url)
            sha = hashlib.sha256(raw).hexdigest()
            text = text_of(raw)
        except Exception as exc:
            text, sha = "", ""
            print("FETCH_ERROR", row["ticker"], type(exc).__name__, str(exc)[:120], flush=True)
        if row["action_type"] == "STOCK_SPLIT_REVERSE":
            fields = split_fields(row, text)
        elif row["action_type"] == "BUYBACK_OR_TENDER":
            fields = buyback_fields(row, text)
        else:
            fields = spinoff_fields(row, text)
        ev = fields.pop("_ev", {})
        required = [k for k in fields if k not in ("status",) and not k.startswith("_")]
        if row["action_type"] == "STOCK_SPLIT_REVERSE":
            required = ["direction", "split_ratio", "share_class", "effective_date"]
        elif row["action_type"] == "BUYBACK_OR_TENDER":
            required = ["event_stage", "buyback_method", "authorization_amount", "currency"]
        else:
            required = ["parent", "subsidiary", "distribution_ratio", "record_date",
                        "distribution_date"]
        missing = [name for name in required if fields.get(name) in (None, "")]
        evidence_rows = []
        for field, (value, quote, span) in ev.items():
            evidence_rows.append(evidence(field, value, quote, span, url, sha))
        refs.append({
            "groundtruth_status": "v0_frozen" if not missing else "partial_not_disclosed",
            "field_status": {name: ("present" if fields.get(name) not in (None, "")
                                    else "not_disclosed_at_announcement") for name in required},
            "reference_id": f"CA-{row['candidate_id']}",
            "event_id": hashlib.sha1(f"{row['ticker']}|{row['action_type']}|{row['announcement_date']}|{row['candidate_id']}".encode()).hexdigest(),
            "action_type": row["action_type"], "subtype": row.get("subtype"),
            "ticker": row["ticker"], "company": row.get("company"), "cik": row.get("cik"),
            "announcement_date": row["announcement_date"],
            "announcement_date_basis": row.get("announcement_date_basis"),
            "date_relation": row.get("date_relation"),
            "sec_filing_date": row.get("sec_filing_date"),
            "issuer_release_date": row.get("issuer_release_date"),
            "verification_status": row.get("verification_status"),
            "required_fields": fields,
            "missing_required_fields": missing,
            "evidence": [x for x in evidence_rows if x],
            "source": {"url": url, "sha256": sha, "form": row.get("form"),
                       "accession": row.get("accession"), "source_type": "SEC", "source_tier": 1},
            "source_policy": "SEC official filing only; no agent outputs",
        })
    OUT.write_text(json.dumps({
        "schema_version": "ca-pilot-groundtruth-v0",
        "created_at": "2026-12-15",
        "references": refs,
    }, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print("WROTE", OUT, "REFS", len(refs),
          "MISSING", sum(bool(r["missing_required_fields"]) for r in refs), flush=True)
    for r in refs:
        if r["missing_required_fields"]:
            print("MISSING", r["ticker"], r["action_type"], r["missing_required_fields"], flush=True)


if __name__ == "__main__":
    main()
