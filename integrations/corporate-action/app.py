"""Local CA dashboard for the Stage 3 evidence library."""

import argparse
import csv
import hashlib
import io
import json
import re
import secrets
import sqlite3
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlsplit

from flask import Flask, Response, abort, g, redirect, render_template, request, session, url_for

from ca_overview import SNAPSHOT, render_window
from ca_lifecycle import OUTPUT as LIFECYCLE
from fetch import ROOT


STATUSES = ("VERIFIED", "INDICATIVE", "BLOCKED")
DECISIONS = {
    "CONFIRMED": "Confirm evidence",
    "DISCREPANCY": "Flag discrepancy",
    "NEEDS_EVIDENCE": "Request more evidence",
    "REOPENED": "Reopen review",
}
SOURCE_LABELS = {
    "submissions": "SEC submissions", "successor_submissions": "SEC successor",
    "dividend_facts": "SEC dividend facts",
}


def load_json(path):
    return json.loads(path.read_text(encoding="utf-8"))


def official_link(value):
    parsed = urlsplit(value or "")
    return value if parsed.scheme == "https" and parsed.hostname and not parsed.username and not parsed.password else ""


def source_name(value):
    parsed = urlsplit(value or "")
    if parsed.hostname in {"www.sec.gov", "sec.gov"}:
        return "SEC filing index" if parsed.path.endswith("-index.htm") else "SEC filing"
    if parsed.hostname == "data.sec.gov":
        return "SEC XBRL data" if "/xbrl/" in parsed.path else "SEC submissions data"
    if parsed.hostname == "www.nasdaqtrader.com":
        return "Nasdaq notice"
    return "Issuer disclosure"


def sec_filing_index(url, accession):
    parsed = urlsplit(url)
    prefix = re.match(r"^/Archives/edgar/data/\d+/\d{18}/", parsed.path)
    if parsed.hostname == "www.sec.gov" and prefix and re.fullmatch(r"\d{10}-\d{2}-\d{6}", accession):
        return f"https://www.sec.gov{prefix[0]}{accession}-index.htm"
    return ""


def field_label(value):
    return value.replace("_", " ").capitalize()


def display_value(value):
    if value is None or value == "":
        return "—"
    if isinstance(value, dict):
        if set(value) == {"new", "old"}:
            return f"{value['new']} new / {value['old']} old"
        if set(value) == {"child", "parent"}:
            return f"{value['child']} child / {value['parent']} parent"
        if "amount" in value:
            return " ".join(str(value[key]) for key in ("currency_symbol", "amount", "basis", "pay_date") if value.get(key))
        return " · ".join(f"{field_label(key)}: {display_value(item)}" for key, item in value.items())
    if isinstance(value, bool):
        return "Yes" if value else "No"
    return str(value)


def field_rows(event):
    rows = []
    for name, record in event.get("fields", {}).items():
        wrapped = isinstance(record, dict) and "value" in record and "evidence" in record
        if name != "cash_distributions":
            rows.append((name, record["value"] if wrapped else record, record["evidence"] if wrapped else []))
    rows.extend((name, None, []) for name in event.get("missing", []) if name not in event.get("fields", {}))
    return rows


def event_evidence(event):
    evidence = [event["evidence"]] if event.get("evidence") else []
    evidence.extend(item["evidence"] for item in event.get("retrospective_evidence", []) if item.get("evidence"))
    return evidence


def date_role(event):
    if event.get("anchor_role"):
        return field_label(event["anchor_role"])
    fields = event.get("fields", {})
    for name in ("ex_date", "effective_date", "market_effective_date", "completion_date",
                 "record_date", "announcement_date"):
        item = fields.get(name)
        value = item.get("value") if isinstance(item, dict) else item
        if value is not None and value == event["effective_anchor"]:
            return field_label(name)
    if "cash_distributions" in fields:
        return "First component ex date"
    return "Event date"


def create_app(database=None, reports=None, reviews=None, ai_report=None, ai_batch=None, daily_matrix=None):
    app = Flask(__name__)
    app.config.update(
        SECRET_KEY=secrets.token_hex(32), MAX_CONTENT_LENGTH=16_384,
        DATABASE=Path(database or ROOT / "data/stage3.sqlite3"),
        REPORTS=Path(reports or ROOT / "runs/stage3"),
        REVIEWS=Path(reviews or ROOT / "data/reviews.sqlite3"),
        AI_REPORT=Path(ai_report or ROOT / "runs/stage5/comparison.json"),
        AI_BATCH=Path(ai_batch or ROOT / "runs/ai-batch"),
        DAILY_MATRIX=Path(daily_matrix or ROOT / "runs/daily-matrix"),
    )
    app.jinja_env.filters.update(official_link=official_link, label=field_label, value=display_value,
                                 date_role=date_role, source_name=source_name)
    app.jinja_env.globals.update(source_labels=SOURCE_LABELS, statuses=STATUSES, decisions=DECISIONS)

    @app.context_processor
    def ai_navigation():
        local = not app.config.get("PUBLIC_EXPORT")
        daily_root = app.config["DAILY_MATRIX"]
        has_daily = local and (daily_root / "latest.json").is_file()
        latest = load_json(daily_root / "latest.json") if has_daily else {}
        has_activity = has_daily and (daily_root / latest["day"] / latest["run_id"] / SNAPSHOT).is_file()
        return {"has_ai_report": local and app.config["AI_REPORT"].is_file(),
                "has_daily_matrix": has_daily, "has_activity": has_activity}

    def connection(name):
        if name not in g:
            connection_path = app.config[name]
            if name == "DATABASE":
                if not connection_path.is_file():
                    abort(503, "Build the event library first with python stage3.py.")
                db = sqlite3.connect(connection_path.resolve().as_uri() + "?mode=ro", uri=True)
            else:
                connection_path.parent.mkdir(parents=True, exist_ok=True)
                db = sqlite3.connect(connection_path)
                db.execute("""CREATE TABLE IF NOT EXISTS reviews (
                    id INTEGER PRIMARY KEY, event_id TEXT NOT NULL, version_id TEXT NOT NULL,
                    action TEXT NOT NULL, note TEXT NOT NULL, created_at TEXT NOT NULL
                )""")
                db.execute("CREATE INDEX IF NOT EXISTS reviews_event ON reviews(event_id, id)")
            db.row_factory = sqlite3.Row
            setattr(g, name, db)
        return getattr(g, name)

    @app.teardown_appcontext
    def close_connections(error):
        for name in ("DATABASE", "REVIEWS"):
            if db := g.pop(name, None):
                db.close()

    @app.after_request
    def security_headers(response):
        response.headers["Content-Security-Policy"] = (
            "default-src 'none'; style-src 'self'; img-src 'self'; form-action 'self'; "
            "base-uri 'none'; frame-ancestors 'none'"
        )
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["Referrer-Policy"] = "no-referrer"
        return response

    def report(name):
        path = app.config["REPORTS"] / f"{name}.json"
        if not path.is_file():
            abort(503, "Build Stage 3 reports first with python stage3.py.")
        return load_json(path)

    def catalog():
        rows = connection("DATABASE").execute("""SELECT versions.* FROM current_events
            JOIN event_versions AS versions USING (event_id, version_id)
            ORDER BY effective_date DESC, ticker, event_id""")
        return [{**json.loads(row["payload"]), "version_id": row["version_id"]} for row in rows]

    def lookup(event_id, version_id=None):
        if version_id:
            row = connection("DATABASE").execute(
                "SELECT payload, version_id FROM event_versions WHERE event_id=? AND version_id=?",
                (event_id, version_id),
            ).fetchone()
        else:
            row = connection("DATABASE").execute("""SELECT payload, version_id FROM current_events
                JOIN event_versions USING (event_id, version_id) WHERE event_id=?""", (event_id,)).fetchone()
        if row is None:
            abort(404)
        return {**json.loads(row["payload"]), "version_id": row["version_id"]}

    def latest_reviews():
        rows = connection("REVIEWS").execute(
            "SELECT * FROM reviews WHERE id IN (SELECT max(id) FROM reviews GROUP BY event_id, version_id)"
        )
        return {(r["event_id"], r["version_id"]): r["action"] for r in rows}

    def pending(event, actions):
        return bool(
            (event["status"] != "VERIFIED" or event.get("review_fields") or event.get("flags"))
            and actions.get((event["event_id"], event["version_id"])) not in {"CONFIRMED", "DISCREPANCY"}
        )

    @app.get("/")
    def dashboard():
        summary = report("summary")
        events = catalog()
        reviews = latest_reviews()
        counts = summary["events_by_status"]
        total = sum(counts.values())
        latest = next((run for run in reversed(summary.get("collection_runs", []))
                       if run["mode"] == "incremental"), None)
        return render_template(
            "dashboard.html", active="dashboard", summary=summary, events=events[:5],
            pending_count=sum(pending(event, reviews) for event in events),
            latest=latest, total=total, counts=counts,
        )

    def filtered_events():
        rows = catalog()
        query = request.args.get("q", "").strip()[:80]
        status = request.args.get("status", "")
        kind = request.args.get("type", "")
        exact_ticker = query.upper() if any(row["ticker"] == query.upper() for row in rows) else None
        eligible = [event for event in rows if
                    (not status or event["status"] == status) and (not kind or event["event_type"] == kind)
                    and (event["ticker"] == exact_ticker if exact_ticker else
                         not query or query.casefold() in " ".join(str(event.get(name, "")) for name in
                         ("ticker", "issuer", "event_type_label", "effective_anchor")).casefold())]
        return eligible, rows, {"q": query, "status": status, "type": kind}

    @app.get("/events")
    def events():
        results, rows, filters = filtered_events()
        kinds = sorted({row["event_type"] for row in rows})
        return render_template("events.html", active="events", page_title="Event library",
                               events=results, filters=filters, kinds=kinds, queue=False)

    @app.get("/reviews")
    def review_queue():
        actions = latest_reviews()
        results = [event for event in catalog() if pending(event, actions)]
        results.sort(key=lambda row: row["status"] != "BLOCKED")
        return render_template("events.html", active="reviews", page_title="Review queue",
                               events=results, queue=True)

    @app.get("/events/<event_id>")
    def detail(event_id):
        current = lookup(event_id)
        version = request.args.get("version")
        event = lookup(event_id, version) if version else current
        versions = connection("DATABASE").execute(
            "SELECT version_id FROM event_versions WHERE event_id=? ORDER BY rowid DESC", (event_id,)
        ).fetchall()
        history = connection("REVIEWS").execute("SELECT * FROM reviews WHERE event_id=? ORDER BY id DESC",
                                                (event_id,)).fetchall()
        csrf = session.setdefault("csrf", secrets.token_urlsafe(24))
        return render_template("event.html", active="events", event=event, current=current,
                               field_rows=field_rows(event), extra=event_evidence(event),
                               versions=versions, history=history, csrf=csrf,
                               distributions=event.get("fields", {}).get("cash_distributions", {}).get("value", []))

    @app.post("/events/<event_id>/review")
    def save_review(event_id):
        token = request.form.get("csrf", "")
        if not token or not secrets.compare_digest(token, session.get("csrf", "")):
            abort(400, "Review session expired. Reload the event.")
        event = lookup(event_id)
        if request.form.get("version") != event["version_id"]:
            abort(409, "The evidence version changed. Reload the event before reviewing.")
        action = request.form.get("action", "")
        note = request.form.get("note", "").strip()
        if action not in DECISIONS or not 1 <= len(note) <= 2000:
            abort(400, "Select a review action and enter a reason of up to 2,000 characters.")
        db = connection("REVIEWS")
        with db:
            db.execute(
                "INSERT INTO reviews(event_id, version_id, action, note, created_at) VALUES (?, ?, ?, ?, ?)",
                (event_id, event["version_id"], action, note, datetime.now(timezone.utc).isoformat(timespec="seconds")),
            )
        return redirect(url_for("detail", event_id=event_id, _anchor="review"), code=303)

    @app.get("/coverage")
    def coverage():
        query = request.args.get("q", "").strip().upper()[:15]
        rows = [row for row in report("coverage") if not query or query in row["ticker"]]
        return render_template("coverage.html", active="coverage", rows=rows, query=query, summary=report("summary"))

    @app.get("/runs")
    def runs():
        return render_template("runs.html", active="runs", summary=report("summary"), followups=report("followups"))

    @app.get("/ai-retrieval")
    def ai_retrieval():
        location = app.config["AI_REPORT"]
        if app.config.get("PUBLIC_EXPORT") or not location.is_file():
            abort(404)
        return render_template("ai_retrieval.html", active="ai", comparison=load_json(location),
                               has_batch=(app.config["AI_BATCH"] / "latest.json").is_file(),
                               current_event_ids={row["event_id"] for row in catalog()})

    def daily_folder():
        root = app.config["DAILY_MATRIX"]
        if app.config.get("PUBLIC_EXPORT") or not (root / "latest.json").is_file():
            abort(404)
        day = request.args.get("day") or load_json(root / "latest.json")["day"]
        if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", day) or not (root / day / "latest.json").is_file():
            abort(404)
        run_id = request.args.get("run") or load_json(root / day / "latest.json")["run_id"]
        if not re.fullmatch(r"\d{8}T\d{6}Z-[0-9a-f]{10}", run_id):
            abort(404)
        return root / day / run_id

    @app.get("/ca-activity", defaults={"latest": False})
    @app.get("/ca-activity/latest", defaults={"latest": True})
    def ca_activity(latest):
        folder = daily_folder()
        if not (folder / SNAPSHOT).is_file():
            abort(404, "No event snapshot is available for this run.")
        result = load_json(folder / SNAPSHOT)
        if not latest and request.args.get("window") == "day":
            result = render_window(result, 1)
        query = request.args.get("q", "").strip()[:80].casefold()
        companies = sorted((row for row in result["companies"] if not query or
                            query in (row["ticker"] + " " + row["issuer"]).casefold()),
                           key=lambda row: row["ticker"])
        tickers = {row["ticker"] for row in companies}
        return render_template("ca_activity.html", active="activity", result=result, latest=latest,
                               companies=companies, query=query,
                               recent=[row for row in result["recent"] if row["ticker"] in tickers],
                               leads=[row for row in result["recent_leads"] if row["ticker"] in tickers])

    @app.get("/daily-ca")
    def daily_ca():
        folder = daily_folder()
        root, day, run_id = folder.parent.parent, folder.parent.name, folder.name
        if not (folder / "metrics.json").is_file():
            abort(404)
        cells = load_json(folder / "matrix.json")["cells"]
        metrics = load_json(folder / "metrics.json")
        manifest = load_json(folder / "run_manifest.json")
        db = connection("REVIEWS")
        db.execute("""CREATE TABLE IF NOT EXISTS daily_ca_reviews (
            id INTEGER PRIMARY KEY, run_id TEXT NOT NULL, cell_id TEXT NOT NULL,
            candidate_url TEXT NOT NULL, snapshot_sha256 TEXT NOT NULL, public_date TEXT NOT NULL,
            event_key TEXT NOT NULL, note TEXT NOT NULL, created_at TEXT NOT NULL,
            UNIQUE(run_id, cell_id, candidate_url, snapshot_sha256)
        )""")
        lineage = [run_id]
        parent = manifest.get("resumed_from")
        while parent and parent not in lineage and re.fullmatch(r"\d{8}T\d{6}Z-[0-9a-f]{10}", parent):
            source = root / day / parent / "run_manifest.json"
            if not source.is_file():
                break
            lineage.append(parent)
            parent = load_json(source).get("resumed_from")
        slots = ",".join("?" for _ in lineage)
        recorded = db.execute(
            f"SELECT * FROM daily_ca_reviews WHERE run_id IN ({slots}) ORDER BY id DESC", lineage
        ).fetchall()
        reviews_by_cell = {}
        for review in recorded:
            reviews_by_cell.setdefault(review["cell_id"], []).append(review)
        for row in cells:
            accepted = reviews_by_cell.get(row["cell_id"], [])
            candidate_urls = {candidate["url"] for candidate in row["ai"].get("candidates", [])}
            if (accepted and candidate_urls <= {r["candidate_url"] for r in accepted}
                    and not row["typed_filing_leads"] and not row["unverified_event_ids"]):
                row["state"] = "AI_VERIFIED"
        metrics["states"] = dict(Counter(row["state"] for row in cells))
        metrics["closed"]["numerator"] += metrics["states"].get("AI_VERIFIED", 0)
        metrics["closed"]["value"] = metrics["closed"]["numerator"] / metrics["expected"]
        metrics["ai_verified_event_count"] = len({r["event_key"] for r in recorded})
        selected = request.args.get("cell")
        detail = next((row for row in cells if row["cell_id"] == selected), None) if selected else None
        if selected and detail is None:
            abort(404)
        tickers = {}
        for row in cells:
            tickers.setdefault(row["ticker"], []).append(row)
        attempts = [row for row in load_json(folder / "attempts.json") if row["cell_id"] == selected] if detail else []
        return render_template("daily_ca.html", active="daily", metrics=metrics,
                               manifest=manifest, tickers=tickers, day=day,
                               run_id=run_id, detail=detail, attempts=attempts,
                               csrf=session.setdefault("csrf", secrets.token_urlsafe(24)) if detail else None,
                               verification_reviews=reviews_by_cell.get(selected, []),
                               available_days=sorted((path.name for path in root.iterdir()
                                   if path.is_dir() and (path / "latest.json").is_file()), reverse=True))

    @app.get("/ca-t1")
    def ca_t1():
        folder = daily_folder()
        path = folder / LIFECYCLE
        if not path.is_file():
            abort(404, "No business-date report for this run.")
        return render_template("ca_t1.html", active="t1", report=load_json(path))

    @app.post("/daily-ca/<day>/<run_id>/<cell_id>/verify")
    def verify_daily_candidate(day, run_id, cell_id):
        if app.config.get("PUBLIC_EXPORT"):
            abort(404)
        token = request.form.get("csrf", "")
        if not token or not secrets.compare_digest(token, session.get("csrf", "")):
            abort(400)
        if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", day) or not re.fullmatch(r"\d{8}T\d{6}Z-[0-9a-f]{10}", run_id):
            abort(404)
        folder = app.config["DAILY_MATRIX"] / day / run_id
        if not (folder / "matrix.json").is_file():
            abort(404)
        cells = load_json(folder / "matrix.json")["cells"]
        cell = next((row for row in cells if row["cell_id"] == cell_id), None)
        if cell is None or not cell["ai_search_executed"]:
            abort(404)
        url = request.form.get("url", "")
        candidate = next((row for row in cell["ai"].get("candidates", []) if row["url"] == url), None)
        archive = candidate.get("archive", {}) if candidate else {}
        digest = archive.get("sha256", "")
        if not archive.get("located_quote") or not re.fullmatch(r"[0-9a-f]{64}", digest):
            abort(409, "Archive and locate the source passage before verifying.")
        blob = ROOT / "data/ai-batch/blobs" / digest
        if not blob.is_file() or hashlib.sha256(blob.read_bytes()).hexdigest() != digest:
            abort(409, "The archived source failed its checksum.")
        public_date, event_key, note = (request.form.get(key, "").strip()
                                        for key in ("public_date", "event_key", "note"))
        try:
            public_date = datetime.strptime(public_date, "%Y-%m-%d").date().isoformat()
        except ValueError:
            abort(400, "Enter the official public date.")
        milestone_date = request.form.get("milestone_date", "").strip()
        if milestone_date:
            try:
                milestone_date = datetime.strptime(milestone_date, "%Y-%m-%d").date().isoformat()
            except ValueError:
                abort(400, "Enter a valid date for the event milestone.")
        relevant_date = milestone_date or public_date
        if (not public_date <= day or not cell["search_window"][0] <= relevant_date <= day
                or not 1 <= len(event_key) <= 100
                or not 1 <= len(note) <= 2000):
            abort(400, "Check the historical window and supply an event identifier and evidence reason.")
        if milestone_date:
            note = f"In-window milestone {milestone_date}. {note}"
        event_key = "|".join((cell["ticker"], cell["family"], event_key.casefold()))
        try:
            db = connection("REVIEWS")
            with db:
                db.execute("""INSERT INTO daily_ca_reviews
                    (run_id,cell_id,candidate_url,snapshot_sha256,public_date,event_key,note,created_at)
                    VALUES (?,?,?,?,?,?,?,?)""",
                    (run_id, cell_id, url, digest, public_date, event_key, note,
                     datetime.now(timezone.utc).isoformat(timespec="seconds")))
        except sqlite3.IntegrityError:
            abort(409, "This exact evidence version is already verified.")
        return redirect(url_for("daily_ca", day=day, run=run_id, cell=cell_id, _anchor="check"), code=303)

    def batch_folder(run_id=None):
        root = app.config["AI_BATCH"]
        if app.config.get("PUBLIC_EXPORT") or not (root / "latest.json").is_file():
            abort(404)
        run_id = run_id or load_json(root / "latest.json")["run_id"]
        if not re.fullmatch(r"\d{8}T\d{6}Z-[0-9a-f]{10}", run_id):
            abort(404)
        folder = root / run_id
        if not (folder / "metrics.json").is_file():
            abort(404)
        return folder

    def batch_records(folder, name):
        with (folder / f"{name}.jsonl").open(encoding="utf-8") as stream:
            return [json.loads(line) for line in stream]

    def batch_review_db():
        db = connection("REVIEWS")
        db.execute("""CREATE TABLE IF NOT EXISTS ai_task_reviews (
            id INTEGER PRIMARY KEY, run_id TEXT NOT NULL, task_id TEXT NOT NULL, action TEXT NOT NULL,
            note TEXT NOT NULL, created_at TEXT NOT NULL
        )""")
        return db

    @app.get("/ai-retrieval/batch")
    def ai_batch_report():
        folder = batch_folder(request.args.get("run"))
        run_id = folder.name
        ticker = request.args.get("ticker", "").strip().upper()[:12]
        kind = request.args.get("kind", "").strip()[:24]
        task_id = request.args.get("task", "")
        tasks = batch_records(folder, "tasks")
        selected = next((row for row in tasks if row["task_id"] == task_id), None) if task_id else None
        if task_id and selected is None:
            abort(404)
        matching = [row for row in tasks if (not ticker or row["ticker"] == ticker)
                    and (not kind or row["kind"] == kind)]
        page = max(1, min(request.args.get("page", 1, type=int), (len(matching) + 49) // 50))
        attempts = [row for row in batch_records(folder, "attempts") if row["task_id"] == task_id] if selected else []
        coverage = [row for row in batch_records(folder, "coverage") if row["ticker"] == ticker] if ticker else []
        audit = [row for row in batch_records(folder, "acquisition_audit") if row["ticker"] == ticker] if (
            ticker and (folder / "acquisition_audit.jsonl").is_file()) else []
        history = batch_review_db().execute(
            "SELECT * FROM ai_task_reviews WHERE run_id=? AND task_id=? ORDER BY id DESC",
            (run_id, task_id),
        ).fetchall() if selected else []
        return render_template("ai_batch.html", active="ai", run_id=run_id, metrics=load_json(folder / "metrics.json"),
                               manifest=load_json(folder / "run_manifest.json"), rows=matching[(page-1)*50:page*50],
                               total=len(matching), ticker=ticker, kind=kind, page=page,
                               selected=selected, attempts=attempts, coverage=coverage, audit=audit, history=history,
                               csrf=session.setdefault("csrf", secrets.token_urlsafe(24)) if selected else None)

    @app.post("/ai-retrieval/batch/<run_id>/<task_id>/review")
    def save_ai_batch_review(run_id, task_id):
        token = request.form.get("csrf", "")
        if not token or not secrets.compare_digest(token, session.get("csrf", "")):
            abort(400)
        folder = batch_folder(run_id)
        if not any(row["task_id"] == task_id for row in batch_records(folder, "tasks")):
            abort(404)
        action = request.form.get("action", "")
        note = request.form.get("note", "").strip()
        if action not in DECISIONS or not 1 <= len(note) <= 2000:
            abort(400)
        db = batch_review_db()
        with db:
            db.execute("INSERT INTO ai_task_reviews(run_id,task_id,action,note,created_at) VALUES (?,?,?,?,?)",
                       (run_id, task_id, action, note, datetime.now(timezone.utc).isoformat(timespec="seconds")))
        return redirect(url_for("ai_batch_report", run=run_id, task=task_id), code=303)

    @app.get("/filings")
    def filings():
        query = request.args.get("q", "").strip().upper()[:80]
        requested_form = request.args.get("form", "").strip().upper()[:16]
        entries = connection("DATABASE").execute(
            """SELECT payload FROM candidates WHERE source = 'SEC_INDEX'
               ORDER BY filing_date DESC, ticker, id"""
        )
        followups = {row["url"]: row for row in report("followups")}
        rows = [json.loads(entry["payload"]) for entry in entries]
        forms = sorted({row["form"] for row in rows})
        exact_ticker = query if any(row["ticker"] == query for row in rows) else None
        filtered = []
        for row in rows:
            searchable = " ".join(row.get(name) or "" for name in ("ticker", "accession", "label")).upper()
            if requested_form and requested_form != row["form"]:
                continue
            if query and (row["ticker"] != exact_ticker if exact_ticker else query not in searchable):
                continue
            row["filing_index"] = sec_filing_index(row["url"], row["accession"])
            row["followup"] = followups.get(row["url"], {}).get("status", "INDEXED")
            filtered.append(row)
        return render_template("filings.html", active="filings", rows=filtered, forms=forms,
                               query=query, requested_form=requested_form)

    @app.get("/export/events.csv")
    def export_events():
        rows, _, _ = filtered_events()
        stream = io.StringIO()
        writer = csv.writer(stream)
        writer.writerow(("ticker", "event_type", "event_type_label", "date", "status", "missing", "event_id"))
        writer.writerows((row["ticker"], row["event_type"], row["event_type_label"],
                          row["effective_anchor"], row["status"], "; ".join(row.get("missing", [])),
                          row["event_id"]) for row in rows)
        return Response(stream.getvalue(), mimetype="text/csv",
                        headers={"Content-Disposition": 'attachment; filename="ca-events.csv"'})

    @app.get("/snapshots/<digest>")
    def snapshot(digest):
        if not re.fullmatch("[a-f0-9]{64}", digest):
            abort(404)
        paths = [ROOT / "data" / store / "blobs" / digest for store in ("stage3", "stage5", "ai-batch")]
        paths.extend((ROOT / "data/snapshots").glob(f"{digest}.*"))
        matching = next((path for path in paths if path.is_file()), None)
        if matching is None:
            abort(404)
        payload = matching.read_bytes()
        if hashlib.sha256(payload).hexdigest() != digest:
            abort(409, "Snapshot checksum mismatch.")
        is_pdf = payload.startswith(b"%PDF-")
        suffix = "pdf" if is_pdf else "txt"
        return Response(payload, content_type="application/pdf" if is_pdf else "text/plain; charset=utf-8",
                        headers={"Content-Disposition": f'attachment; filename="{digest}.{suffix}"'})

    return app


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--port", type=int, default=8050)
    args = cli.parse_args()
    create_app().run(host="127.0.0.1", port=args.port)

