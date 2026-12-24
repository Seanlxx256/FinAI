"""Audit announcement-day source reads from captured snapshots and reviewed official equivalents."""

import argparse
from collections import Counter
from hashlib import sha256
from html.parser import HTMLParser
import json
from pathlib import Path
import re
from urllib.parse import urlsplit


class VisibleText(HTMLParser):
    def __init__(self):
        super().__init__()
        self.parts = []
        self.hidden = 0

    def handle_starttag(self, tag, attrs):
        if tag in {"script", "style"}:
            self.hidden += 1

    def handle_endtag(self, tag):
        if tag in {"script", "style"} and self.hidden:
            self.hidden -= 1

    def handle_data(self, data):
        if not self.hidden:
            self.parts.append(data)


def read_json(path):
    return json.loads(path.read_bytes())


def url_key(url):
    parsed = urlsplit(url)
    return (parsed.scheme.lower(), parsed.netloc.lower(), parsed.path.rstrip("/"), parsed.query)


def text_key(text):
    return " ".join(text.split()).casefold()


def checked_snapshot(case_dir, issuer, attempt, expected_day):
    doc = attempt.get("document") or {}
    digest = doc.get("sha256") or ""
    if (
        attempt.get("source_type") not in {"ISSUER", "REGULATOR"}
        or attempt.get("outcome") not in {"OK", "CACHED"}
        or doc.get("content_quality") != "ok"
        or not re.fullmatch(r"[a-f0-9]{64}", digest)
    ):
        return None

    dated = issuer.get("ir", {}).get("dated_articles", [])
    published = doc.get("published") or next(
        (article["published"] for article in dated
         if article["sha256"] == digest and url_key(article["url"]) == url_key(attempt["url"])),
        None,
    )
    if published != expected_day:
        return None
    for path in (case_dir / "snapshots").rglob(digest + ".body"):
        content = path.read_bytes()
        if sha256(content).hexdigest() != digest:
            continue
        parser = VisibleText()
        parser.feed(content.decode("utf-8", errors="replace"))
        visible = text_key(" ".join(parser.parts))
        if visible:
            evidence = dict(url=attempt["url"], sha256=digest, source_type=attempt["source_type"],
                            published=published, snapshot=path.relative_to(case_dir).as_posix())
            return evidence, visible
    return None


def find_snapshot(case_dir, issuer, attempts, expected_day, review=None):
    for attempt in attempts:
        if review and (attempt.get("document") or {}).get("sha256") != review["sha256"]:
            continue
        found = checked_snapshot(case_dir, issuer, attempt, expected_day)
        if not found:
            continue
        evidence, visible = found
        if review:
            quote = text_key(review["quote"])
            if not quote or quote not in visible:
                continue
            evidence["reviewed_quote"] = review["quote"]
        return evidence
    return None


def grade(run, reviews):
    summary = read_json(run / "summary.json")
    indexed = {(row["task_id"], row["reference_id"]): row for row in reviews}
    if len(indexed) != len(reviews):
        raise ValueError("Duplicate reviewed equivalent for a reference event")
    rows = []
    for result in summary["tasks"]:
        task = result["task"]
        if not task["type"].startswith("ann") or not result["finished"]:
            continue
        case_dir = run / task["id"]
        issuer = read_json(case_dir / "issuers" / (task["ticker"] + ".json"))["securities"][0]
        attempts = [attempt for attempt in issuer["attempts"] if attempt.get("url")]
        for ref in result["references"]:
            exact_attempts = [a for a in attempts if url_key(a["url"]) == url_key(ref["reference_url"])]
            review = indexed.pop((task["id"], ref["reference_id"]), None)
            evidence = None
            basis = "existing_read_credit" if ref["read_source"] else "not_read"
            if not ref["read_source"]:
                evidence = find_snapshot(case_dir, issuer, exact_attempts, task["start"])
                if evidence:
                    basis = "exact_reference_snapshot"
            if review:
                matching = [a for a in attempts if url_key(a["url"]) == url_key(review["url"])]
                equivalent = find_snapshot(case_dir, issuer, matching, task["start"], review)
                if not equivalent:
                    raise ValueError(f"Reviewed equivalent could not be reproduced: {task['id']} / {ref['reference_id']}")
                if basis == "not_read":
                    basis, evidence = "reviewed_official_equivalent", equivalent
            rows.append(dict(task_id=task["id"], ticker=task["ticker"], date=task["start"],
                             reference_id=ref["reference_id"], reference_url=ref["reference_url"],
                             reference_requested=bool(exact_attempts),
                             reference_request_outcomes=[a["outcome"] for a in exact_attempts],
                             previous_read=ref["read_source"], corrected_read=basis != "not_read",
                             read_basis=basis, evidence=evidence, event_matched=ref["found_event"],
                             field_result=ref["field_result"]))
    if indexed:
        raise ValueError("Reviewed equivalent did not match a completed announcement-day reference")
    return dict(scope="announcement_day_only", completed_questions=len({r["task_id"] for r in rows}),
                reference_events=len(rows), previous_reads=sum(r["previous_read"] for r in rows),
                corrected_reads=sum(r["corrected_read"] for r in rows),
                event_matches=sum(r["event_matched"] for r in rows),
                read_bases=dict(Counter(r["read_basis"] for r in rows)), rows=rows)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run", type=Path, required=True)
    parser.add_argument("--reviewed-equivalents", type=Path)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    reviews = read_json(args.reviewed_equivalents) if args.reviewed_equivalents else []
    result = grade(args.run, reviews)
    with args.out.open("x", encoding="utf-8") as output:
        json.dump(result, output, ensure_ascii=False, indent=2)
        output.write("\n")
    print(json.dumps({key: value for key, value in result.items() if key != "rows"}))


if __name__ == "__main__":
    main()
