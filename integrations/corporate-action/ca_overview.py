"""Point-in-time, evidence-linked CA activity and latest known milestones per security."""

import argparse
import hashlib
import json
from datetime import date, datetime, timedelta
from decimal import Decimal, InvalidOperation
from functools import lru_cache
from pathlib import Path
from urllib.parse import urlsplit
from zoneinfo import ZoneInfo

from stage3_collect import put_json


SNAPSHOT = "ca_activity.json"
FAMILIES = {"CASH_DIVIDEND", "STOCK_SPLIT", "REVERSE_STOCK_SPLIT", "SPIN_OFF", "CASH_MERGER"}
DATE_ROLES = (
    "announcement_date", "disclosure_date", "filing_date", "ex_date", "record_date",
    "distribution_date", "pay_date", "effective_date", "legal_effective_date",
    "market_effective_date", "scheduled_trade_date", "scheduled_legal_effective_date",
    "completion_report_date", "completion_date", "cancellation_date",
)
ALIASES = {"payment_date": "pay_date", "amount": "amount_per_share"}
HISTORY_TERMS = ("amount_per_share", "currency", "currency_symbol", "split_ratio", "share_class",
                 "target", "state", "distribution_type", "new_per_old")


def read_json(path):
    return json.loads(path.read_text(encoding="utf-8-sig"))


def iso_day(value):
    if not isinstance(value, str) or len(value) != 10:
        return None
    try:
        return date.fromisoformat(value).isoformat()
    except ValueError:
        return None


def http_url(value):
    try:
        parts = urlsplit(value or "")
        return bool(parts.scheme == "https" and parts.hostname and not parts.username and not parts.password)
    except ValueError:
        return False


def source_item(raw, access):
    return {
        "url": raw["url"], "access": access, "sha256": raw.get("sha256"),
        "locator": raw.get("locator"), "quote": raw.get("quote") or " | ".join(raw.get("cells", [])),
        "title": raw.get("title"), "published_date": raw.get("published_date"),
        "observed_on": raw.get("observed_on"),
    }


def make_row(identifier, ticker, family, fields, sources, status, origin, basis, missing=()):
    terms = {ALIASES.get(k, k): v for k, v in fields.items() if v is not None}
    milestones = [{"role": role, "date": terms[role]} for role in DATE_ROLES if iso_day(terms.get(role))]
    milestones.sort(key=lambda m: m["date"])
    return {
        "id": identifier, "ticker": ticker, "family": family, "status": status, "origin": origin,
        "library_id": None, "time_basis": basis, "milestones": milestones,
        "terms": {k: v for k, v in terms.items() if k not in DATE_ROLES},
        "missing": list(missing), "sources": sources, "cell_id": None, "run_id": None, "check_date": None,
    }


def archived_day(versions, ticker, digest):
    if not digest:
        return None
    days = []
    for path in versions.glob(f"{ticker}-*-{digest}.json"):
        timestamp = read_json(path).get("snapshot", {}).get("retrieved_at")
        if timestamp:
            days.append(datetime.fromisoformat(timestamp).astimezone(ZoneInfo("America/New_York")).date().isoformat())
    return min(days, default=None)


def library_row(raw, as_of, observed):
    basis = raw.get("time_basis")
    if basis == "HISTORICAL_CUTOFF" and (raw.get("as_of") or "9999") > as_of:
        return None
    documents = {d["url"]: d for d in raw.get("documents", [])
                 if d.get("availability") == "ARCHIVED" and http_url(d.get("url"))
                 and (d.get("published_date") or "9999") <= as_of}
    fields, source_map = {}, {}
    evidence = raw.get("evidence") or {}
    if http_url(evidence.get("url")):
        observed_on = observed(raw["ticker"], evidence.get("sha256"))
        published = raw["fields"].get("announcement_date") if basis == "DATED_ANNOUNCEMENT" else None
        available = iso_day(published) or observed_on
        if not available or available > as_of:
            return None
        source_map[evidence["url"]] = source_item({**evidence, "published_date": published,
                                                   "observed_on": observed_on}, "ARCHIVED")
    for name, field in raw["fields"].items():
        if name in raw.get("conflicts", []):
            continue
        if not isinstance(field, dict) or "evidence" not in field:
            if source_map or documents:
                fields[name] = field
            continue
        eligible = [item for item in field["evidence"] if item.get("url") in documents]
        if eligible:
            fields[name] = field["value"]
        for item in eligible:
            url = item["url"]
            source_map.setdefault(url, source_item({**documents[url], **item}, "ARCHIVED"))
    if not source_map:
        return None
    row = make_row(raw["event_id"], raw["ticker"], raw["event_type"], fields, list(source_map.values()),
                   raw["status"], "EVENT_LIBRARY", basis, raw.get("missing", []))
    row["conflicts"] = raw.get("conflicts", [])
    row["review_fields"] = raw.get("review_fields", [])
    row["library_id"] = row["id"]
    return row


def supplemental_row(raw, as_of):
    if not http_url(raw.get("source_url")) or raw.get("event_type") not in FAMILIES:
        return None
    public = iso_day(raw.get("public_date"))
    observation = iso_day(raw.get("observed_on"))
    if not (public or observation) or (public or observation) > as_of:
        return None
    access = raw.get("source_access", "UNKNOWN")
    fields = dict(raw.get("fields", {}))
    fields.update({k: raw[k] for k in (*DATE_ROLES, *HISTORY_TERMS, "payment_date")
                   if raw.get(k) is not None})
    source = source_item({"url": raw["source_url"], "title": raw.get("source_title"),
                          "quote": raw.get("evidence_text"), "published_date": public,
                          "observed_on": observation, "sha256": raw.get("sha256"),
                          "locator": raw.get("locator")}, access)
    checked = access in {"WEB_INSPECTED", "ARCHIVED"} and bool(source["quote"] or source["locator"])
    status = "SOURCE_SUPPORTED" if checked and raw.get("status") != "LEAD_REVIEW" else "LEAD_REVIEW"
    missing = list(raw.get("missing", []))
    if raw["event_type"] == "CASH_DIVIDEND" and not missing:
        for name in ("announcement_date", "record_date", "pay_date", "ex_date", "amount_per_share", "currency"):
            if fields.get(name) is None and not (name == "pay_date" and fields.get("payment_date")):
                missing.append(name)
    return make_row(raw["event_id"], raw["ticker"], raw["event_type"], fields, [source], status,
                    "OFFICIAL_SOURCE_REVIEW", "DATED_OFFICIAL_SOURCE" if public else "OBSERVED_OFFICIAL_PAGE", missing)


def date_map(row):
    return {m["role"]: m["date"] for m in row["milestones"]}


def amount_value(row):
    try:
        return Decimal(str(row["terms"].get("amount_per_share", "")).strip().lstrip("$"))
    except InvalidOperation:
        return None


def same_event(first, other):
    if (first["ticker"], first["family"]) != (other["ticker"], other["family"]):
        return False
    if first["id"] == other["id"]:
        return True
    shared_urls = {s["url"] for s in first["sources"]} & {s["url"] for s in other["sources"]}
    if first["family"] == "CASH_DIVIDEND":
        left, right = date_map(first), date_map(other)
        amount = amount_value(first)
        if amount is None or amount != amount_value(other):
            return False
        for field in ("distribution_type", "share_class", "currency"):
            a, b = first["terms"].get(field), other["terms"].get(field)
            if a and b and a != b:
                return False
        key_roles = {"record_date", "pay_date", "ex_date"}
        common = key_roles & left.keys() & right.keys()
        if any(left[r] != right[r] for r in common):
            return False
        return len(common) >= 2 or bool(common and shared_urls)
    target = first["terms"].get("target")
    return bool(shared_urls and target and target == other["terms"].get("target"))


def matrix_lead(cell, candidate, run_id):
    url = candidate["url"]
    archive = candidate.get("archive") or {}
    source = source_item({"url": url, "sha256": archive.get("sha256"),
                          "locator": (archive.get("located_quote") or {}).get("locator"),
                          "quote": candidate.get("quote")}, archive.get("status", "SEARCH_RESULT"))
    fields = candidate.get("terms") or {}
    identity = json.dumps([cell["ticker"], cell["family"], url, fields], sort_keys=True, ensure_ascii=False)
    identifier = "lead-" + hashlib.sha256(identity.encode()).hexdigest()[:20]
    row = make_row(identifier, cell["ticker"], cell["family"], fields, [source],
                   "LEAD_REVIEW", "DAILY_SEARCH", "DAILY_SEARCH")
    row.update(cell_id=cell["cell_id"], run_id=run_id, check_date=cell["check_date"],
               search_window=cell["search_window"])
    return row


def add_row(catalog, row):
    matches = [old for old in catalog if same_event(old, row)]
    if len(matches) != 1:
        catalog.append(row)
        return
    old = matches[0]
    weight = {"VERIFIED": 5, "BLOCKED": 4, "INDICATIVE": 3, "SOURCE_SUPPORTED": 2, "LEAD_REVIEW": 1}
    # Keep the strongest primary event identity; a later daily observation supplies its own receipt.
    def preference(event):
        dated = any(source["published_date"] for source in event["sources"])
        return (event["status"] != "LEAD_REVIEW", event["status"] == "VERIFIED", dated,
                weight.get(event["status"], 0), event["origin"] != "DAILY_SEARCH")

    prefer_row = preference(row) >= preference(old)
    chosen, extra = (row.copy(), old) if prefer_row else (old.copy(), row)
    sources = list(chosen["sources"])
    for source in extra["sources"]:
        if not any((s["url"], s["sha256"], s["access"]) == (source["url"], source["sha256"], source["access"])
                   for s in sources):
            sources.append(source)
        else:
            for i, s in enumerate(sources):
                if (s["url"], s["sha256"], s["access"]) == (source["url"], source["sha256"], source["access"]):
                    sources[i] = {k: value or source.get(k) for k, value in s.items()}
                    break
    chosen["sources"] = sources
    chosen["library_id"] = chosen["library_id"] or extra["library_id"]
    receipt = max((r for r in (old, row) if r.get("cell_id")),
                  key=lambda r: (r.get("check_date") or "", r.get("run_id") or ""), default=None)
    if receipt:
        for key in ("cell_id", "run_id", "check_date", "search_window"):
            chosen[key] = receipt.get(key)
    catalog[catalog.index(old)] = chosen


def previous_snapshot(run_dir, as_of, started_at):
    dates_root = run_dir.parent.parent
    eligible = sorted((p for p in dates_root.glob("????-??-??/latest.json") if p.parent.name <= as_of),
                      reverse=True)
    for pointer in eligible:
        previous = pointer.parent / read_json(pointer)["run_id"]
        if previous == run_dir or not (previous / SNAPSHOT).is_file():
            continue
        if read_json(previous / "run_manifest.json")["started_at"] <= started_at:
            return read_json(previous / SNAPSHOT)
    return {}


def render_window(snapshot, days):
    if not isinstance(days, int) or not 1 <= days <= 31:
        raise ValueError("The activity window must be between 1 and 31 calendar days.")
    end = snapshot["as_of"]
    start = (date.fromisoformat(end) - timedelta(days=days - 1)).isoformat()
    companies = [{**company, "latest": [], "leads": []} for company in snapshot["companies"]]
    by_ticker = {c["ticker"]: c for c in companies}
    recent, leads = [], []
    for item in snapshot["catalog"]:
        company = by_ticker[item["ticker"]]
        milestones = [m for m in item["milestones"] if m["date"] <= end]
        last = max((m["date"] for m in milestones), default=None)
        event = {**item, "date": last, "date_roles": [m["role"] for m in milestones if m["date"] == last],
                 "window_milestones": [m for m in milestones if m["date"] >= start]}
        if event["status"] == "LEAD_REVIEW":
            company["leads"].append(event)
            # A window-wide candidate without a documented event date is visible on its company,
            # but it cannot be asserted to fall inside a smaller display window.
            if event["window_milestones"] or (not last and event.get("search_window") and
                    start <= event["search_window"][0] <= event["search_window"][1] <= end):
                leads.append(event)
            continue
        if not last:
            continue
        if event["window_milestones"]:
            recent.append(event)
        latest = company["latest"]
        if not latest or last > latest[0]["date"]:
            company["latest"] = [event]
        elif latest[0]["date"] == last:
            latest.append(event)
    def order(row):
        return (-(date.fromisoformat(row["date"]).toordinal() if row["date"] else 0),
                row["ticker"], row["family"], row["id"])
    for company in companies:
        company["leads"].sort(key=order)
        company["latest"].sort(key=order)
    return {**snapshot, "window_start": start, "window_days": days,
            "companies": companies, "recent": sorted(recent, key=order), "recent_leads": sorted(leads, key=order),
            "counts": {"companies": len(companies), "with_latest": sum(bool(c["latest"]) for c in companies),
                       "recent": len(recent), "recent_leads": len(leads)}}


def build_overview(root, window_days=None, *, run_dir=None, reports=None, universe=None):
    root = Path(root)
    if run_dir is None:
        base = root / "runs/daily-matrix"
        pointer = read_json(base / "latest.json")
        run_dir = base / pointer["day"] / pointer["run_id"]
        if (run_dir / SNAPSHOT).is_file():
            frozen = read_json(run_dir / SNAPSHOT)
            return frozen if window_days is None else render_window(frozen, window_days)
    run_dir = Path(run_dir)
    manifest = read_json(run_dir / "run_manifest.json")
    as_of = manifest["check_date"]
    evidence_as_of = manifest.get("disclosure_through", as_of)
    default_days = (date.fromisoformat(as_of) - date.fromisoformat(manifest["search_window"][0])).days + 1
    reports = Path(reports) if reports is not None else root / "runs/stage3"
    universe = universe if universe is not None else read_json(root / "cases/stage3-universe.json")
    companies = {s["ticker"]: {"ticker": s["ticker"], "issuer": s.get("holding") or s.get("issuer") or s["ticker"],
                               "cik": s.get("cik"), "search_notes": []} for s in universe["securities"]}
    previous = previous_snapshot(run_dir, as_of, manifest["started_at"])
    previous_ciks = {c["ticker"]: c.get("cik") for c in previous.get("companies", [])}
    catalog = [r for r in previous.get("catalog", []) if r["ticker"] in companies and
               previous_ciks.get(r["ticker"]) == companies[r["ticker"]]["cik"]]
    # Carry previous versions across empty days; a library correction to the same ID overrides old terms.
    observed = lru_cache(maxsize=None)(lambda ticker, digest: archived_day(root / "data/stage3/versions", ticker, digest))
    for raw in read_json(reports / "events.json"):
        if raw["ticker"] in companies and raw["event_type"] in FAMILIES:
            row = library_row(raw, as_of, observed)
            if row is not None:
                old = next((r for r in catalog if r["id"] == row["id"]), None)
                if old and old.get("cell_id"):
                    for field in ("cell_id", "run_id", "check_date", "search_window"):
                        row[field] = old.get(field)
                catalog = [old for old in catalog if old["id"] != row["id"]]
                add_row(catalog, row)
    for path in sorted((root / "data/ca-overview").glob("*.json")):
        content = read_json(path)
        for note in content.get("search_notes", []) if isinstance(content, dict) else []:
            if (note["ticker"] in companies and (note.get("as_of") or as_of) <= as_of and
                    (note.get("public_date") or as_of) <= as_of):
                companies[note["ticker"]]["search_notes"].append(note)
        for raw in content.get("events", []) if isinstance(content, dict) else content:
            if raw["ticker"] in companies:
                row = supplemental_row(raw, evidence_as_of)
                if row is not None:
                    add_row(catalog, row)
    for cell in read_json(run_dir / "matrix.json")["cells"]:
        if cell["ticker"] not in companies or cell["family"] not in FAMILIES:
            continue
        for lead in cell.get("typed_filing_leads", []):
            if http_url(lead.get("url")) and iso_day(lead.get("filed")) and lead["filed"] <= evidence_as_of:
                if any(r["ticker"] == cell["ticker"] and r["family"] == cell["family"] and
                       lead["url"] in {s["url"] for s in r["sources"]} for r in catalog):
                    continue
                stub = {"url": lead["url"], "terms": {"filing_date": lead["filed"], "form": lead.get("form")},
                        "quote": lead.get("label"), "archive": {"status": "INDEX_ONLY"}}
                proposal = matrix_lead(cell, stub, manifest["run_id"])
                proposal["origin"] = "SEC_INDEX"
                add_row(catalog, proposal)
        for candidate in (cell.get("ai") or {}).get("candidates", []):
            if http_url(candidate.get("url")):
                add_row(catalog, matrix_lead(cell, candidate, manifest["run_id"]))
    if lower := manifest.get("reporting_window_start"):
        catalog = [row for row in catalog if row.get("check_date", "") == as_of
                   or any(lower <= item["date"] for item in row["milestones"])
                   or any(lower <= (s.get("published_date") or "") <= evidence_as_of for s in row["sources"])]
    snapshot = {"schema_version": 1, "run_id": manifest["run_id"], "as_of": as_of,
                "time_zone": "America/New_York", "matrix_window": manifest["search_window"],
                "universe_name": universe.get("universe_name"), "companies": list(companies.values()),
                "catalog": catalog}
    return render_window(snapshot, default_days if window_days is None else window_days)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=Path(__file__).resolve().parent)
    parser.add_argument("--run-dir", type=Path, help="Rebuild from the selected matrix run and current evidence inputs.")
    parser.add_argument("--window-days", type=int)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    result = build_overview(args.root, args.window_days, run_dir=args.run_dir)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    put_json(args.output, result)
