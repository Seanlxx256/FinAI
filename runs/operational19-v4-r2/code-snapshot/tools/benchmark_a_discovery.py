"""Build discovery tasks from ground truth and replay the shipped research index."""

import argparse
from collections import Counter, defaultdict
from datetime import date
from hashlib import sha256
from itertools import groupby
import json
from pathlib import Path
import sqlite3
import sys
from urllib.parse import urlsplit, urlunsplit


def iso_day(value):
    if not value:
        return None
    try:
        return date.fromisoformat(value).isoformat()
    except (TypeError, ValueError):
        return None


def references(db_path, cutoff):
    query = """
        SELECT e.id, s.ticker, s.share_class, e.family, e.component, v.status,
               v.version, v.dates, v.published_at, doc.url
        FROM events e JOIN securities s ON s.id = e.security_id
        JOIN event_versions v ON v.event_id = e.id
        LEFT JOIN documents doc ON doc.id = 'doc:' || e.id
        WHERE substr(v.published_at, 1, 10) <= ?
           OR v.published_at IS NULL OR v.published_at = ''
        ORDER BY e.id, v.version DESC
    """
    with sqlite3.connect(db_path.as_uri() + "?mode=ro&immutable=1", uri=True) as db:
        db.row_factory = sqlite3.Row
        rows = db.execute(query, (cutoff,)).fetchall()
    for _, versions in groupby(rows, key=lambda row: row["id"]):
        ref = dict(next(versions))
        ref["dates"] = json.loads(ref["dates"])
        yield ref


def build_tasks(refs, cutoff):
    groups = defaultdict(list)
    excluded = defaultdict(Counter)
    for ref in refs:
        dates = ref["dates"]
        announced = iso_day(dates.get("announcement_date"))
        published = iso_day((ref["published_at"] or "")[:10])
        for mode, role, target in (
            ("announcement", "disclosed", announced),
            ("settlement", "settlement_date", iso_day(dates.get("settlement_date"))),
            ("scheduled_payment", "pay_date", iso_day(dates.get("payment_date"))
             if ref["family"] == "CASH_DIVIDEND" else None),
        ):
            reason = None
            if ref["status"] in {"withdrawn", "cancelled", "canceled"}:
                reason = "withdrawn_or_cancelled"
            elif not target:
                reason = "missing_target_date"
            elif target > cutoff:
                reason = "future_target"
            elif not ref["url"] or not published:
                reason = "missing_dated_source"
            elif published > target and mode != "announcement":
                reason = "source_published_after_target"
            if reason:
                excluded[mode][reason] += 1
                continue
            groups[mode, role, ref["ticker"], target].append(ref)

    tasks = []
    answers = {}
    for (mode, role, ticker, target), rows in sorted(groups.items()):
        task_id = f"{mode}:{ticker}:{target}"
        tasks.append(dict(task_id=task_id, mode=mode, ticker=ticker, target_date=target,
                          date_role=role, date_basis="America/New_York", as_of_date=target))
        answers[task_id] = rows
    return tasks, answers, excluded


def normalized_url(value):
    parts = urlsplit(value or "")
    return urlunsplit((parts.scheme.lower(), parts.netloc.lower(),
                      parts.path.rstrip("/"), parts.query, ""))


def same_dividend(ref, prediction):
    # In the shipped archive ticker identifies one scoped security. Missing or
    # ambiguous event dates do not establish identity from ticker and date alone.
    if prediction["event_type"] != "cash_dividend":
        return False
    if ref["share_class"] and ref["share_class"].lower() not in {"common", "common stock"}:
        return False
    candidate_component = prediction["terms"].get("component")
    if ref["component"] and candidate_component and ref["component"] != candidate_component:
        return False
    ref_dates = ref["dates"]
    keys = (("payment_date", "pay_date"), ("record_date", "record_date"), ("ex_date", "ex_date"))
    comparable = [(ref_dates[ref_role], prediction["dates"][role]) for ref_role, role in keys
                  if ref_dates.get(ref_role) and prediction["dates"].get(role)]
    same_day = ref_dates.get("announcement_date") == prediction["disclosed_on"]
    same_url = normalized_url(ref["url"]) == normalized_url(prediction["url"])
    return bool((same_day or same_url) and any(value in values for value, values in comparable)
                and all(value in values for value, values in comparable))


def replay(history, archive_path, tasks, answers):
    archive = json.loads(archive_path.read_bytes())
    with sqlite3.connect(":memory:") as db:
        db.executescript(history.SCHEMA)
        for item in sorted(archive["versions"], key=lambda row: history.stamp(row["observed_at"])):
            row = item["payload"]
            body = json.dumps(row, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
            if sha256(body.encode()).hexdigest() != item["sha256"]:
                raise ValueError(f"Archive digest mismatch for {row['event_id']}")
            history.put(db, [row], item["observed_at"])

        for task in tasks:
            # Replay what is currently archived and stated to have been public
            # by the task date. Historical system-known replay is a different test.
            supported = task["date_role"] in ("disclosed", *history.ROLES)
            rows = history.query(
                db, ticker=task["ticker"], on=task["date_role"],
                start=task["target_date"], end=task["target_date"],
                published_through=task["as_of_date"],
            ) if supported else []
            refs = answers[task["task_id"]]
            links = {ref["id"]: [index for index, row in enumerate(rows) if same_dividend(ref, row)]
                     for ref in refs if supported and ref["family"] == "CASH_DIVIDEND"}
            usage = Counter(index for candidates in links.values() for index in candidates)
            for ref in refs:
                candidates = links.get(ref["id"], [])
                unique_match = len(candidates) == 1 and usage[candidates[0]] == 1
                match = rows[candidates[0]] if unique_match else None
                if ref["id"] not in links:
                    outcome = "workflow_scope_unscored"
                elif match:
                    outcome = "matched"
                elif candidates:
                    outcome = "ambiguous"
                else:
                    outcome = "missing_or_unconfirmed_in_archive"
                direct_source = any(normalized_url(row["url"]) == normalized_url(ref["url"])
                                    for row in rows)
                published_day = (ref["published_at"] or "")[:10]
                yield dict(task_id=task["task_id"], mode=task["mode"], ticker=task["ticker"],
                           date=task["target_date"], reference_id=ref["id"], family=ref["family"],
                           outcome=outcome, matched_id=match["event_id"] if match else None,
                           archived_url=match["url"] if match else None,
                           exact_reference_url_in_results=direct_source,
                           reference_source_day_differs=(task["mode"] == "announcement"
                                                         and published_day != task["target_date"]),
                           returned_candidates=[{k: row[k] for k in
                                                 ("event_id", "event_type", "disclosed_on", "url", "dates")}
                                                for row in rows])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repo", type=Path, default=Path(__file__).resolve().parents[1])
    parser.add_argument("--out", required=True, type=Path)
    parser.add_argument("--cutoff", required=True, type=date.fromisoformat)
    parser.add_argument("--source-commit", required=True)
    args = parser.parse_args()
    repo = args.repo.resolve()
    db_path = repo / "data/ground-truth.sqlite"
    archive_path = repo / "reports/jglo-us-46/latest-2026-12-03/history.json"
    sys.path.insert(0, str(repo))
    from d2d import history

    refs = list(references(db_path, args.cutoff.isoformat()))
    tasks, answers, excluded = build_tasks(refs, args.cutoff.isoformat())
    results = list(replay(history, archive_path, tasks, answers))
    summary = {}
    for mode in ("announcement", "settlement", "scheduled_payment"):
        group = [row for row in results if row["mode"] == mode]
        outcomes = Counter(row["outcome"] for row in group)
        summary[mode] = dict(tasks=sum(task["mode"] == mode for task in tasks),
                             references=len(group), families=Counter(row["family"] for row in group),
                             scored=len(group) - outcomes["workflow_scope_unscored"],
                             outcomes=outcomes, excluded=excluded[mode],
                             exact_reference_urls=sum(row["exact_reference_url_in_results"] for row in group),
                             source_day_review=sum(row["reference_source_day_differs"] for row in group))
    args.out.mkdir(parents=True, exist_ok=False)
    artifacts = dict(tasks=tasks, reference_answers=answers, replay_results=results,
                     summary=dict(reference_events=len(refs), cutoff=args.cutoff.isoformat(),
                                  source_commit=args.source_commit,
                                  mode="offline_research_index_replay", groups=summary,
                                  ground_truth_sha256=sha256(db_path.read_bytes()).hexdigest(),
                                  archive_sha256=sha256(archive_path.read_bytes()).hexdigest()))
    for name, content in artifacts.items():
        (args.out / f"{name}.json").write_text(
            json.dumps(content, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(json.dumps(artifacts["summary"], indent=2))


if __name__ == "__main__":
    main()
