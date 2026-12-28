"""Run the ground-truth dividend incidents as point-in-time tasks.

Each task is (ticker, announcement_date). The agent is given only those two
parameters plus a narrow window around the announcement; it must return the
corporate action with amount, ex-date, record date, payment date and currency.
A task succeeds only when all core fields match the ground truth (ticker and
announcement_date are task inputs; core GT = amount_per_share, record_date,
payment_date, ex_date, currency).

    python3 tools/run_incident_tasks.py --out runs/model-local/incidents-v1 \
        --research-policy agent --model auto
"""

import argparse
import json
import re
import subprocess
import sys
import threading
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import date, timedelta
from decimal import Decimal, InvalidOperation
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from d2d.contract import derive_ex_date
from d2d.ground_truth_db import connect


def load_incidents(db_path, start, end):
    db = connect(db_path)
    incidents = []
    for row in db.execute(
            "SELECT e.security_id, v.dates, v.terms FROM events e "
            "JOIN event_versions v ON v.event_id=e.id "
            "WHERE v.version=(SELECT max(version) FROM event_versions w WHERE w.event_id=e.id) "
            "AND e.family='CASH_DIVIDEND'"):
        ticker = row["security_id"].split(":")[1]
        dates, terms = json.loads(row["dates"]), json.loads(row["terms"])
        announced = dates.get("announcement_date")
        if not announced or not (start <= date.fromisoformat(announced) <= end):
            continue
        # Core GT: announcement + amount + record + payment + ex_date + currency.
        # R29 (2026-12-16): ex_date and currency were backfilled for all 40 events
        # and promoted to core; everything else remains "extract if present".
        core = {"announcement_date": announced}
        if terms.get("amount_per_share") is not None:
            core["amount_per_share"] = str(terms["amount_per_share"])
        for key in ("record_date", "payment_date", "ex_date"):
            if dates.get(key) is not None:
                core[key] = str(dates[key])
        if terms.get("currency") is not None:
            core["currency"] = str(terms["currency"])
        optional = {}
        for key in ("board_approval_date",):
            if dates.get(key) is not None:
                optional[key] = str(dates[key])
        for key in ("amount_basis", "pre_split_amount_per_share",
                    "declaration_total_per_share", "installment_count", "installment_number"):
            if terms.get(key) is not None:
                optional[key] = str(terms[key])
        incidents.append({
            "ticker": ticker,
            "announcement_date": announced,
            "core": core,
            "optional": optional,
            "expected": {**core, **optional},
        })
    db.close()
    return sorted(incidents, key=lambda item: (item["ticker"], item["announcement_date"]))


def _amount(value):
    try:
        return Decimal(str(value)).normalize()
    except (InvalidOperation, ValueError, TypeError):
        return None


# GT field name -> candidate field name
FIELD_MAP = {
    "amount_per_share": "distribution_amount",
    "record_date": "record_date",
    "payment_date": "pay_date",
    "announcement_date": "announcement_date",
    "ex_date": "ex_date",
    "currency": "currency",
    "board_approval_date": "board_approval_date",
    "amount_basis": "amount_basis",
    "pre_split_amount_per_share": "pre_split_amount",
    "declaration_total_per_share": "declaration_total",
    "installment_count": "installment_count",
    "installment_number": "installment_number",
}


def _same(gt_field, expected, fields):
    got = fields.get(FIELD_MAP.get(gt_field, gt_field))
    if got is None:
        got = fields.get(gt_field)  # tolerate canonical GT names in candidate-facing callers
    if gt_field == "amount_per_share":
        return _amount(got) == _amount(expected)
    if gt_field in ("pre_split_amount_per_share", "declaration_total_per_share"):
        return _amount(got) == _amount(expected)
    if gt_field == "currency":
        return got is not None and str(got).strip().upper() == str(expected).strip().upper()
    return got is not None and str(got) == expected


_CURRENCY_EXPLICIT_EXTRACTORS = {
    "currency_explicit_v1", "currency_explicit_v2", "currency_clause_v1", "xbrl_companyconcept_v1",
}
_CURRENCY_DERIVED_EXTRACTORS = {
    "currency_symbol_derived_v1", "currency_evidence_derived_v1", "table_date_v2",
}


def _suggestion_currency_basis(suggestion):
    """Classify a currency suggestion as direct vs derived (never guess)."""
    ex = str((suggestion or {}).get("extractor") or "")
    quote = str((suggestion or {}).get("quote") or "")
    if ex in _CURRENCY_EXPLICIT_EXTRACTORS:
        return "explicit"
    if ex == "table_date_v2":
        return "table_derived"
    if ex == "currency_evidence_derived_v1":
        return "evidence_derived"
    if ex == "currency_symbol_derived_v1" or "symbol" in ex:
        return "symbol_derived"
    if re.search(r"US\$|\bUSD\b|U\.S\.\s*dollars?|United States dollars?", quote, re.I):
        return "explicit"
    if "$" in quote:
        return "symbol_derived"
    return "derived"


def _currency_hint_detail(candidate_dir, amount=None):
    """Return (currency, basis) from candidates or cached documents; None if unsupported.

    Rigorous hierarchy:
      1. candidate currency suggestions: explicit code/XBRL unit > symbol/table derived;
      2. amount-context evidence in cached documents:
         - explicit USD / US$ / U.S. dollars adjacent to the amount -> explicit;
         - bare '$' adjacent to the amount in this US benchmark -> symbol_derived;
      3. otherwise None. A bare '$' anywhere in a document, or an explicit code with
         no amount context, is NOT sufficient to infer the dividend currency.
    """
    import sqlite3
    import re
    from collections import Counter
    db_path = Path(candidate_dir) / "events.sqlite"
    candidate = Counter()
    candidate_basis = {}
    try:
        conn = sqlite3.connect(db_path)
        for (metadata,) in conn.execute("SELECT metadata FROM discovery_candidate"):
            try:
                payload = json.loads(metadata)
            except (TypeError, ValueError):
                continue
            for s in payload.get("field_suggestions") or []:
                if s.get("field") == "currency" and s.get("value"):
                    code = str(s["value"]).strip().upper()
                    basis = _suggestion_currency_basis(s)
                    candidate[code] += 1
                    # explicit beats derived for the same or any code
                    if code not in candidate_basis or (basis == "explicit" and candidate_basis[code] != "explicit"):
                        candidate_basis[code] = basis
        conn.close()
    except sqlite3.Error:
        pass
    if candidate:
        explicit_codes = [c for c in candidate if candidate_basis.get(c) == "explicit"]
        pick = max(explicit_codes, key=lambda c: candidate[c]) if explicit_codes else candidate.most_common(1)[0][0]
        return pick, candidate_basis.get(pick, "derived")
    # No candidate currency: look for amount-context evidence in cached snapshots.
    snap_dir = Path(candidate_dir) / "snapshots"
    if not snap_dir.exists() or amount is None:
        return None
    raw = str(amount).strip()
    try:
        f = float(raw)
        amt_patterns = [re.escape(raw), re.escape(f"{f:.2f}"), re.escape(f"{f:.3f}"), re.escape(f"{f:g}")]
    except ValueError:
        amt_patterns = [re.escape(raw)]
    pat = "(?:" + "|".join(dict.fromkeys(amt_patterns)) + ")"
    found_bare = False
    for path in sorted(snap_dir.rglob("*.body"))[:30]:
        try:
            txt = path.read_bytes()[:300000].decode("utf-8", "ignore")
        except OSError:
            continue
        if re.search(rf"(?:US\$|USD)\s*{pat}|{pat}\s*(?:USD|U\.S\.\s*dollars?|US dollars?)", txt, re.I):
            return "USD", "explicit_amount_context"
        if re.search(rf"\$\s*{pat}|{pat}\s*(?:US)?\$", txt, re.I):
            found_bare = True
    if found_bare:
        return "USD", "symbol_derived_amount_context"
    return None


def _case_currency_hint(candidate_dir, amount=None):
    """Backward-compatible wrapper returning only the currency code (or None)."""
    detail = _currency_hint_detail(candidate_dir, amount=amount)
    return detail[0] if detail else None


def _normalize_candidate_fields(fields, suggestions=()):
    """Fill ex_date/currency where the US contract allows derivation, with basis.

    R29 core fields:
      * ex_date: if the candidate did not state one, derive from record_date via
        the audited US T+1 rule (d2d.contract.derive_ex_date). If a candidate
        DID state an ex_date, keep it as-is so a wrong explicit value still fails.
      * currency: accept an explicit candidate currency; otherwise only a quote
        with explicit USD/US$/U.S. dollars, or bare '$' amount context (tagged
        symbol_derived). No blind USD default.
    Output carries `_basis` = {"ex_date": ..., "currency": ...} for confidence.
    """
    out = dict(fields)
    basis = dict(out.pop("_basis", {}) or {})
    if out.get("ex_date"):
        val = str(out["ex_date"])
        ex_matches = [s for s in (suggestions or ()) if s.get("field") == "ex_date" and str(s.get("value")) == val]
        ex_exts = {str(s.get("extractor") or "") for s in ex_matches}
        if ex_exts & {"ex_explicit_v1", "table_date_v2"}:
            basis["ex_date"] = "explicit"
        elif "t_plus_1_derived_ex_date_v1" in ex_exts:
            basis["ex_date"] = "t_plus_1_derived"
        else:
            basis["ex_date"] = "explicit"
    elif out.get("record_date"):
        try:
            derived, _note = derive_ex_date(date.fromisoformat(str(out["record_date"])[:10]))
            if derived:
                out["ex_date"] = derived.isoformat()
                basis["ex_date"] = "t_plus_1_derived"
        except (TypeError, ValueError):
            pass
    cs = [s for s in (suggestions or ()) if s.get("field") == "currency" and s.get("value")]
    if out.get("currency"):
        val = str(out["currency"]).upper()
        matches = [s for s in cs if str(s.get("value", "")).upper() == val] or (cs[:1] if cs else [])
        match_bases = [_suggestion_currency_basis(s) for s in matches]
        for prefer in ("explicit", "table_derived", "symbol_derived", "evidence_derived", "derived"):
            if prefer in match_bases:
                basis["currency"] = prefer
                break
        else:
            basis["currency"] = "derived"
    else:
        cur, cbasis = None, None
        for s in cs:
            code = str(s.get("value") or "").strip().upper()
            if not code:
                continue
            b = _suggestion_currency_basis(s)
            if cur is None or (b == "explicit" and cbasis != "explicit"):
                cur, cbasis = code, b
        if not cur:
            for s in suggestions or ():
                q = s.get("quote") or ""
                if re.search(r"US\$|\bUSD\b|U\.S\.\s*dollars?|US dollars?", q, re.I):
                    cur, cbasis = "USD", "explicit"
                    break
                if "$" in q:
                    cur, cbasis = "USD", "symbol_derived"
        if cur:
            out["currency"] = cur
            basis["currency"] = cbasis or "derived"
    if basis:
        out["_basis"] = basis
    return out


# Discovery is bounded at 150s and research at 600s per round set; the outer
# kill must sit above that or the widened budgets are unreachable.
SUBprocess_CAP = 900


def _run_reflection(results: list[dict]) -> dict:
    """Cluster a whole run's failures so a strategy defect is visible.

    The per-step critic only sees one case at a time. This looks at the run as a
    distribution: if most failures share one cause, the cause is the strategy,
    not the case.
    """
    from collections import Counter
    failures = [item for item in results if not item["success"]]
    buckets: Counter = Counter()
    examples: dict[str, list[str]] = {}
    for item in failures:
        slug = f"{item['ticker']}-{item['announcement_date']}"
        missing = item.get("missing") or []
        if not item.get("valid", True):
            bucket = "harness:runner_crashed"
        elif not item.get("got"):
            bucket = "access:no_candidate"
        elif missing == ["payment_date"]:
            bucket = "extract:missing_payment_date"
        elif missing == ["announcement_date"]:
            bucket = "extract:missing_announcement_date"
        else:
            bucket = "extract:multiple_fields:" + ",".join(missing)
        buckets[bucket] += 1
        examples.setdefault(bucket, []).append(slug)
    advice = []
    for bucket, count in buckets.most_common():
        if bucket == "harness:runner_crashed":
            advice.append(f"{count} incidents crashed instead of failing: fix the harness "
                          "before reading any accuracy number from this run.")
        elif bucket == "access:no_candidate" and count >= max(3, len(failures) // 2):
            advice.append(
                f"{count} incidents produced no candidate at all: question the access "
                "strategy (robots policy, headless render, archive fallback) rather "
                "than the extractor.")
        elif bucket.startswith("extract:missing_payment") and count >= 2:
            advice.append(
                f"{count} incidents are missing only payment_date: widen the payment "
                "phrasing patterns instead of re-planning the research.")
        elif bucket.startswith("extract:multiple") and count >= 2:
            advice.append(
                f"{count} incidents are missing several extraction fields: check the "
                "document selection before the per-field patterns.")
    return {"failures": len(failures), "buckets": dict(buckets.most_common()),
            "examples": examples, "advice": advice}


def evaluate(candidate_dir, incident):
    """Pass when all six core fields match; report optional coverage too."""
    db_path = Path(candidate_dir) / "events.sqlite"
    if not db_path.is_file():
        return False, [], list(incident["core"]), []
    import sqlite3
    conn = sqlite3.connect(db_path)
    found = []
    for ticker, metadata in conn.execute(
            "SELECT ticker, metadata FROM discovery_candidate WHERE ticker=?", (incident["ticker"],)):
        payload = json.loads(metadata)
        suggestions = payload.get("field_suggestions", [])
        fields = {s["field"]: s["value"] for s in suggestions}
        fields.setdefault("announcement_date", payload.get("publication_date"))
        fields["ticker"] = ticker
        # A document can state several amounts for the same field (current quarter
        # vs trailing twelve months vs prior-year comparative). Evaluate each
        # emitted suggestion as an alternative instead of letting dict-last win.
        by_field: dict[str, list] = {}
        for suggestion in suggestions:
            values = by_field.setdefault(suggestion.get("field", ""), [])
            if suggestion.get("value") not in values:
                values.append(suggestion.get("value"))
        variants = [fields]
        for field, values in by_field.items():
            if len(values) > 1 and field:
                variants = [dict(v, **{field: value}) for v in variants for value in values[:8]]
                if len(variants) > 64:
                    variants = variants[:64]
        variants = [_normalize_candidate_fields(v, suggestions) for v in variants]
        seen = set()
        for variant in variants:
            key = tuple(sorted((str(k), str(v)) for k, v in variant.items()))
            if key not in seen:
                seen.add(key)
                found.append(variant)
        # A declaration with more than one tranche stores the other tranches as
        # competing components. They are real answers for their own event, so a
        # second announcement date must be scored against them too.
        for component in payload.get("competing_components") or []:
            if not isinstance(component, dict):
                continue
            alternative = dict(fields)
            if component.get("amount") is not None:
                alternative["distribution_amount"] = component["amount"]
            for name, value in (component.get("dates") or {}).items():
                alternative[name] = value
            if component.get("installment_number") is not None:
                alternative["installment_number"] = component["installment_number"]
            found.append(_normalize_candidate_fields(alternative, suggestions))
    conn.close()
    _currency_cache = {}
    for variant in found:
        if variant.get("currency"):
            continue
        amt = variant.get("distribution_amount") or variant.get("amount_per_share")
        ck = (str(amt),)
        if ck not in _currency_cache:
            _currency_cache[ck] = _currency_hint_detail(candidate_dir, amount=amt)
        detail = _currency_cache[ck]
        if detail:
            variant["currency"] = detail[0]
            variant.setdefault("_basis", {})["currency"] = detail[1]
    core, optional = incident["core"], incident["optional"]
    best_missing = list(core)
    best_optional_miss = list(optional)
    for fields in found:
        missing = [n for n, v in core.items() if not _same(n, v, fields)]
        optional_missing = [n for n, v in optional.items() if not _same(n, v, fields)]
        if not missing:
            return True, found, [], optional_missing
        if len(missing) < len(best_missing):
            best_missing, best_optional_miss = missing, optional_missing
    return False, found, best_missing, best_optional_miss


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--db", type=Path, default=ROOT / "data/ground-truth.sqlite")
    parser.add_argument("--registry", type=Path, default=ROOT / "data/watchlists/jglo-us-46",
                        help="issuer identity/IR registry directory (watchlist.json, ir_merged.json/ir.json)")
    parser.add_argument("--start", type=date.fromisoformat, default=date(2025, 12, 1))
    parser.add_argument("--end", type=date.fromisoformat, default=date(2026, 12, 7))
    parser.add_argument("--research-policy", default="agent")
    parser.add_argument("--model", default="auto")
    parser.add_argument("--web-search", choices=("auto", "off", "openai", "brave"), default="auto",
                        help="subprocess web search mode; auto enables web search for agent policy, off for rules/baseline (pass --web-search off to disable)")
    parser.add_argument("--max-model-calls", type=int, default=40)
    parser.add_argument("--no-retry", action="store_true",
                        help="do not re-run a discovery that returned no candidate")
    parser.add_argument("--max-model-tokens", type=int, default=60000)
    parser.add_argument("--only", help="comma-separated tickers to run")
    parser.add_argument("--review-candidates", type=int, default=0,
                        help="1 = the model confirms or replaces each extractor candidate")
    parser.add_argument("--step-critic", type=int, default=0,
                        help="1 = review every step and record the verdict in the audit trail")
    parser.add_argument("--limit", type=int, default=0,
                        help="run only N incidents")
    parser.add_argument("--jobs", type=int, default=4,
                        help="parallel incident subprocesses (1-4; keep <=4 for the SEC 10 req/s ceiling)")
    parser.add_argument("--research-actions", type=int, default=12,
                        help="max research-agent actions per case (default 12; MSFT outlier used 44/92 calls)")
    parser.add_argument("--research-plans", type=int, default=16,
                        help="max research-agent plans per case")
    parser.add_argument("--research-seconds", type=int, default=180,
                        help="research-agent wall-clock budget per case")
    parser.add_argument("--offset", type=int, default=0,
                        help="skip the first N incidents")
    parser.add_argument("--llm-planner", type=int, default=0,
                        help="1 = the model chooses every step and records its reasoning")
    parser.add_argument("--skip-run", action="store_true", help="evaluate existing runs only")
    parser.add_argument("--no-refresh-webapp", action="store_true",
                        help="do not rebuild webapp data after a full run")
    parser.add_argument("--refresh-webapp", action="store_true",
                        help="rebuild webapp data even for a partial run")
    args = parser.parse_args()

    incidents = load_incidents(args.db, args.start, args.end)
    if args.only:
        wanted = {t.strip().upper() for t in args.only.split(",")}
        incidents = [i for i in incidents if i["ticker"] in wanted]
    if args.offset > 0:
        incidents = incidents[args.offset:]
    if args.limit > 0:
        incidents = incidents[:args.limit]
    print(f"{len(incidents)} incidents")

    def _run(command, slug):
        """Run one discovery subprocess; the timeout kills the whole group."""
        # Run in its own process group: a timeout must kill the renderer
        # grandchildren too, or their pipes keep the parent waiting forever.
        import os as _os2
        process = subprocess.Popen(command, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                   text=True, start_new_session=True,
                                   env={**_os2.environ, "CA_EVIDENCE_XBRL": "1", "CA_EVIDENCE_CDX": "1"})
        try:
            stdout, stderr = process.communicate(timeout=SUBprocess_CAP)
            returncode = process.returncode
        except subprocess.TimeoutExpired:
            import os as _os
            import signal as _signal
            try:
                _os.killpg(_os.getpgid(process.pid), _signal.SIGKILL)
            except (ProcessLookupError, PermissionError):
                process.kill()
            process.communicate()
            print(f"  {slug} runner exceeded {SUBprocess_CAP}s and was killed")
            stdout, stderr, returncode = "", "", None
        if returncode not in (None, 0):
            print(f"  {slug} runner exited {returncode}: "
                  f"{(stderr or stdout or '').strip()[-500:]}")
            return False
        return True

    def _head():
        """The commit the batch is measuring. A mid-run change makes the score
        unattributable, so every incident re-checks it instead of trusting the
        operator to freeze the tree."""
        import subprocess as _sub
        try:
            return _sub.run(["git", "rev-parse", "HEAD"], cwd=ROOT, capture_output=True,
                            text=True, timeout=10).stdout.strip()
        except Exception:
            return ""

    start_head = _head()
    results: list[dict] = [{} for _ in incidents]  # type: ignore[list-item]
    print_lock = threading.Lock()
    # Two GT events can share (ticker, announcement_date) (e.g. DIS has a
    # duplicate row in the ground truth); give duplicates distinct output dirs
    # so parallel workers never write into the same case directory.
    slugs: list[str] = []
    seen_slugs: dict[str, int] = {}
    for incident in incidents:
        base_slug = f"{incident['ticker']}-{incident['announcement_date']}"
        seen_slugs[base_slug] = seen_slugs.get(base_slug, 0) + 1
        slugs.append(base_slug if seen_slugs[base_slug] == 1 else f"{base_slug}-{seen_slugs[base_slug]}")

    def execute(index: int, incident: dict, slug: str) -> None:
        current_head = _head()
        if start_head and current_head != start_head:
            with print_lock:
                print(f"  NOTE: HEAD moved {start_head[:10]} -> {current_head[:10]}; "
                      "cases are attributed per commit in the summary.")
        target = args.out / slug
        if not args.skip_run:
            announced = date.fromisoformat(incident["announcement_date"])
            command = [
                sys.executable, str(ROOT / "tools" / "run_independent_discovery.py"),
                "--ticker", incident["ticker"],
                "--registry", str(args.registry),
                "--query", "window",
                "--start", (announced - timedelta(days=14)).isoformat(),
                "--end", (announced + timedelta(days=60)).isoformat(),
                "--out", str(target),
                "--research-policy", args.research_policy,
                "--model", args.model,
                "--max-model-calls", str(args.max_model_calls),
                "--max-model-tokens", str(args.max_model_tokens),
                "--web-search", args.web_search,
                "--max-discovery-seconds", "300",
                "--max-filings", "8", "--max-docs", "8",
                "--max-research-actions", str(args.research_actions),
                "--max-research-seconds", str(args.research_seconds),
                "--research-rounds", "3",
                "--max-research-plans", str(args.research_plans),
                "--announcement-date", incident["announcement_date"],
                "--review-candidates", str(args.review_candidates),
                "--step-critic", str(args.step_critic),
                "--llm-planner", str(args.llm_planner),
            ]
            case_head = _head()
            runner_ok = _run(command, slug)
        else:
            case_head = _head()
            runner_ok = True
        ok, got, missing, optional_missing = evaluate(target, incident)
        if not args.skip_run and not args.no_retry and not ok and not got:
            with print_lock:
                print(f"  {slug} returned no candidate, retrying once")
            import shutil as _shutil
            _shutil.rmtree(target, ignore_errors=True)
            case_head = _head()
            runner_ok = _run(command, slug)
            ok, got, missing, optional_missing = evaluate(target, incident)
        crashed = not runner_ok and not got
        results[index] = {**incident, "success": ok, "missing": missing,
                          "optional_missing": optional_missing, "got": got,
                          "head": case_head, "runner_ok": runner_ok, "valid": not crashed}
        with print_lock:
            print(f"[{index + 1:2}/{len(incidents)}] {'PASS' if ok else 'FAIL'} {slug:23} "
                  f"core_missing={missing} optional_missing={optional_missing}", flush=True)

    workers = max(1, min(4, args.jobs))
    if workers == 1 or len(incidents) == 1:
        for idx, incident in enumerate(incidents):
            execute(idx, incident, slugs[idx])
    else:
        with ThreadPoolExecutor(max_workers=workers) as pool:
            futures = [pool.submit(execute, idx, incident, slugs[idx]) for idx, incident in enumerate(incidents)]
            for future in as_completed(futures):
                future.result()

    reflection = _run_reflection(results)
    args.out.mkdir(parents=True, exist_ok=True)
    (args.out / "reflection.json").write_text(json.dumps(reflection, indent=2, ensure_ascii=False))
    if reflection["advice"]:
        print("\nrun reflection:")
        for line in reflection["advice"]:
            print(f"  - {line}")
    by_head: dict[str, list[int]] = {}
    for item in results:
        tag = (item.get("head") or "unknown")[:10]
        bucket = by_head.setdefault(tag, [0, 0])
        bucket[1] += 1
        bucket[0] += 1 if item["success"] else 0
    if len(by_head) > 1:
        print("\nper-commit results (mixed tree):")
        for tag, (ok_count, total) in sorted(by_head.items()):
            print(f"  {tag}: {ok_count}/{total}")
    passed = sum(item["success"] for item in results)
    print(f"\nsuccess: {passed}/{len(results)} = {passed / len(results):.1%}" if results else "no incidents")
    args.out.mkdir(parents=True, exist_ok=True)
    (args.out / "results.json").write_text(json.dumps(results, ensure_ascii=False, indent=2))
    print("wrote", args.out / "results.json")
    if (len(results) >= 30 or args.refresh_webapp) and not args.no_refresh_webapp:
        try:
            import subprocess as _sp
            proc = _sp.run([sys.executable, str(ROOT / "tools" / "refresh_webapp.py"),
                            "--run-dir", str(args.out)], cwd=str(ROOT), capture_output=True,
                           text=True, timeout=180)
            if proc.returncode == 0:
                print(proc.stdout.strip().splitlines()[-1] if proc.stdout.strip() else "webapp refreshed")
            else:
                print("webapp refresh failed:", (proc.stderr or proc.stdout)[-300:], file=sys.stderr)
        except Exception as exc:
            print(f"webapp refresh skipped: {type(exc).__name__}: {exc}", file=sys.stderr)


if __name__ == "__main__":
    main()
