"""Recheck the filed acceptance records against snapshots and the current implementation."""
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import re
import subprocess
import sys

DIRECTORY = Path(__file__).resolve().parent
ROOT = DIRECTORY.parents[2]
sys.path.insert(0, str(ROOT))

from d2d import forward_coverage, us_batch
from d2d.batch_audit import digest
from d2d.content.decode import inflate
from d2d.implementation import fingerprint
from d2d.snapshots import pinned_pair
from d2d.sources.sec import TICKER_MAP_URL


def read(path):
    return json.loads(path.read_bytes())


def check(condition, detail):
    if not condition:
        raise ValueError(detail)


def test_result(log):
    content = log.read_text()
    count = re.search(r"^Ran (\d+) tests? in ", content, re.M)
    success = re.search(r"^OK(?: \(skipped=(\d+)\))?\s*\Z", content, re.M)
    check(count and success, f"Missing successful test summary in {log}")
    return {"tests": int(count[1]), "skipped": int(success[1] or 0),
            "log_sha256": hashlib.sha256(log.read_bytes()).hexdigest()}


def validate():
    cohort_file = ROOT / "implementation_handoff/us_forward_discovery/cohort.json"
    databases = [DIRECTORY / "acceptance-windows" / f"{name}.sqlite" for name in ("early", "late")]
    audit = []
    for database in databases:
        report = us_batch.report(database)
        chain = report["audit"]
        check(chain["status"] == "verified", database.name)
        check(report["config"]["implementation_sha256"] == fingerprint(), "Implementation changed")
        audit.append({"batch": database.stem, "head": chain["head"], "entries": len(chain["entries"])})

    coverage = forward_coverage.score(ROOT / "runs/us-monitor/reference.sqlite", read(cohort_file),
                                      hashlib.sha256(cohort_file.read_bytes()).hexdigest(), databases)
    check(coverage == read(DIRECTORY / "acceptance-windows/coverage.json"), "Window score differs")
    check(coverage["status_counts"] == {"execution_status": {"finished": 72},
          "source_status": {"unproven": 2, "known_gaps": 70},
          "reference_status": {"unsigned": 72}}, "Unexpected window counts")
    check(coverage["end_to_end"]["event_disclosure_recall"] is None, "Unsigned recall")

    inventory = read(DIRECTORY / "independent-review/unsigned-inventory.json")
    versions = 0
    for url, sources in inventory["source_versions"].items():
        for source in sources:
            cache = ROOT / inventory["cache_slots"][source["cache_slot"]]
            raw, _, _ = pinned_pair(cache, url, source["sha256"])
            check(len(raw) == source["bytes"], "Source length differs")
            versions += 1
    windows = {(window["ticker"], window["window"]["id"]) for window in inventory["windows"]}
    filings = sum(len(window["filings_in_window"]) for window in inventory["windows"])
    check((len(windows), filings, len(inventory["source_versions"]), versions) == (72, 309, 102, 103),
          "Unexpected unsigned inventory")
    recovery = read(DIRECTORY / "filing-recovery-queue.json")
    for source, sha in recovery["inputs_sha256"].items():
        check(hashlib.sha256((ROOT / source).read_bytes()).hexdigest() == sha, "Filing recovery input changed")
    registered = {f["accession"] for window in inventory["windows"] for f in window["filings_in_window"]
                  if f["form"] == "8-K"}
    check(len(registered) == 33 and registered == {f["accession"] for f in recovery["filings"]},
          "Filing recovery queue differs from independent inventory")

    claims = read(DIRECTORY / "operational-claims/results.json")
    check(claims["counts"] == {"VERIFIED": 1, "PENDING_EVIDENCE": 7, "REVIEW_REQUIRED": 2,
                               "no_claim": 2}, "Unexpected operational decisions")
    check(claims["delivery"]["new_revisions"] == 10 and claims["repeat_delivery"]["new_revisions"] == 0,
          "Delivery counts differ")
    index = read(DIRECTORY / "operational-claims/blind-index.json")
    blind = read(ROOT / index["local_scope"])
    check(digest(blind) == index["scope_sha256"] and index["registered"] == len(blind["cases"]) == 10,
          "Blinded scope differs")
    check(all(case["cik"] for case in blind["cases"]) and blind["independent_ticker_map_sha256"],
          "Blinded claim is missing an independent issuer identity")
    check(read(DIRECTORY / "operational-claims/claim-score.json")["scored"] == 0, "Claim references changed")

    attempts = []
    for relative in ["first-replay/refill-results.json", "dated-archive/refill-results.json"]:
        attempts.extend(read(DIRECTORY / relative)["attempts"])
    check(len(attempts) == len({item["url"] for item in attempts}) == 40, "Refill URL set differs")
    check(sum(item["outcome"] == "captured" for item in attempts) == 22, "Refill outcomes differ")
    check(not any(item["from_cache"] for item in attempts), "Unexpected cached refill")
    simulation = read(DIRECTORY / "operations-drill.json")
    check(simulation["synthetic"] and simulation["empty_fixture_windows"] == 2000 and
          simulation["recovered_interrupted_attempts"] == 1 and simulation["duplicate_windows"] == 0,
          "Monitor fault drill incomplete")
    future_file = cohort_file.parent / "december-holdout/cohort.json"
    future = read(future_file)
    registered = read(DIRECTORY / "future-registration.json")
    check(registered["cohort_sha256"] == hashlib.sha256(future_file.read_bytes()).hexdigest(), "Future cohort changed")
    check(future["universe_sha256"] == hashlib.sha256(future_file.with_name("universe.txt").read_bytes()).hexdigest(),
          "Future watchlist changed")
    check(set(future["issuers"]).isdisjoint(read(cohort_file)["issuers"]), "Issuer overlaps previous cohort")
    issuer_map, metadata, _ = pinned_pair(ROOT / "data/snapshots", TICKER_MAP_URL, future["identity_source"]["sha256"])
    identities = {row["ticker"]: row["cik_str"] for row in json.loads(inflate(issuer_map, metadata.get("content_encoding", ""))[0]).values()}
    check(all(identities[t] == cik for t, cik in future["issuers"].items()), "Future issuer identity changed")
    check([w["window"] for w in registered["batches"]] == future["windows"], "Future registration differs")
    for window in registered["batches"]:
        check(window["implementation_sha256"] == fingerprint() and window["audit"] == "verified"
              and window["execution"] == "registered US disclosure window has not closed", "Future window guard")

    artifacts = ["acceptance-windows/batches.json", "acceptance-windows/coverage.json",
                 "acceptance-windows/early.sqlite", "acceptance-windows/late.sqlite",
                 "operational-claims/results.json", "operational-claims/claim-score.json",
                 "operational-claims/blind-index.json", "independent-review/unsigned-inventory.json",
                 "experience-candidates.json", "extraction-regression.json", "future-registration.json", "filing-recovery-queue.json",
                 "operations-drill.json", "dashboard-smoke.json", "first-replay/refill-results.json",
                 "dated-archive/refill-results.json"]
    artifacts.extend(str(path.relative_to(DIRECTORY)) for path in sorted((DIRECTORY / "reader-results").glob("*.json")))
    return {"validated_at": datetime.now(timezone.utc).isoformat(), "implementation_sha256": fingerprint(),
            "audit_chains": audit, "window_scores_recomputed": True, "unsigned_windows": len(windows),
            "filings_in_window": filings, "hash_checked_source_versions": versions,
            "frozen_claims_checked": len(blind["cases"]), "future_issuer_identities_checked": len(future["issuers"]),
            "real_model_calls": claims["real_model_calls"],
            "artifact_sha256": {name: hashlib.sha256((DIRECTORY / name).read_bytes()).hexdigest() for name in artifacts}}


if __name__ == "__main__":
    if len(sys.argv) != 3:
        raise SystemExit("Supply the completed system and bundled unittest log paths, in that order")
    evidence = validate()
    evidence["unittest"] = {runtime: test_result(Path(log)) for runtime, log in zip(
        ("system", "bundled"), sys.argv[1:])}
    subprocess.run(["git", "diff", "--check"], cwd=ROOT, check=True)
    evidence["git_diff_check"] = "passed"
    print(json.dumps(evidence, indent=2))
