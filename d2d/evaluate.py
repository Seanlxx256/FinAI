"""Paired evaluation harness.

Protocol (three phases, so the comparison is controlled)
-------------------------------------------------------
1. warm    live network, learn=False, BOTH routes over ALL cases.
           Purpose: build the union snapshot set. No playbook is written, so
           held-out issuers remain unseen.
2. train   replay, candidate only, DEV split, learn=True.
           Purpose: let the playbook distil per-issuer recipes on the
           development issuers only.
3. measure replay, BOTH routes, ALL cases, learn=False.
           Both routes now read identical bytes; differences in attempts and
           elapsed time are attributable to routing policy, not to the network.

Metrics
-------
The five required by the assignment, plus two safety metrics:
  complete_field_coverage, manually_reviewed_correctness, retrieval_attempts,
  elapsed_time, appropriate_abstention, false_verification_rate,
  evidence_citation_accuracy.
"""

import json
import statistics
from dataclasses import asdict
from urllib.parse import urlsplit
from datetime import datetime, timezone
from pathlib import Path

from .cases import case_to_claim
from .model import FieldStatus, Status, to_json
from .net import Fetcher, Recorder
from .playbook import PlaybookStore
from .router import Router, BASELINE, CANDIDATE
from .sources.issuer import load_registry


def _now():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def make_router(root: Path, mode: str, *, fetcher=None, registry=None) -> Router:
    f = fetcher if fetcher is not None else Fetcher(root / "data" / "snapshots", Recorder("init"), mode=mode)
    reg = registry if registry is not None else load_registry(root / "data" / "issuers.json")
    return Router(f, PlaybookStore(root / "playbooks"), reg)


def run_phase(cases: list[dict], router: Router, routes: tuple[str, ...],
              learn: bool, out_dir: Path, tag: str) -> list[dict]:
    out_dir.mkdir(parents=True, exist_ok=True)
    results = []
    for c in cases:
        claim = case_to_claim(c)
        for route in routes:
            res = router.run(claim, route, learn=learn)
            payload = res.to_dict()
            payload["category"] = c["category"]
            payload["split"] = c["split"]
            payload["ground_truth"] = c["ground_truth"]
            payload["claim_fields"] = c["fields"]
            payload["base_case_id"] = c.get("base_case_id")
            payload["dev_exposure"] = c.get("dev_exposure", "")
            payload["strict_temporal"] = bool(c.get("strict_temporal"))
            (out_dir / f"{c['case_id']}__{route}.json").write_text(to_json(payload))
            results.append(payload)
    return results


# --------------------------------------------------------------------------
# metric computation
# --------------------------------------------------------------------------
def _covered(r: dict) -> bool:
    """Complete-field Coverage per the assignment: does every required field
    have evidence? A CONFLICT still counts as covered -- evidence was found, it
    simply disagrees. Coverage measures evidence availability, not correctness."""
    from .contract import REQUIRED_FIELDS
    have = {e["field_name"] for e in r["evidence"]}
    return all(f in have for f in REQUIRED_FIELDS)


_SKIP_OUTCOMES = ("SKIPPED_COOLDOWN", "SKIPPED_DEAD_END", "SKIPPED_SUFFICIENT", "MEMORY_CHECK")

# ROBOTS_DISALLOWED is deliberately NOT in this tuple. The route did decide to
# request that document; the compliance gate refused it locally. Excluding it
# would let "we now respect robots.txt" flatter the retrieval-count metric, and
# would hide the extra fallback requests the refusal provokes. Compliance is
# allowed to cost attempts; it is not allowed to look free.


def _network_attempts(r: dict) -> int:
    """Retrieval attempts = retrieval steps the policy actually issued.

    A cache hit still counts: the route decided to request that document. Only
    the pseudo-attempts recording a deliberate skip are excluded. Counting only
    live socket calls would make every replay run score zero.
    """
    return sum(1 for a in r["attempts"] if a["outcome"] not in _SKIP_OUTCOMES)


def build_latency_map(warm_dir: Path) -> dict[str, float]:
    """Observed live per-URL latency, taken from the warm phase.

    Used to model what each route would cost against the network, while holding
    per-URL response time identical for both routes. This separates policy cost
    from network variance without pretending replay CPU time is real latency.
    """
    samples: dict[str, list[float]] = {}
    for p in Path(warm_dir).glob("*.json"):
        r = json.loads(p.read_text())
        for a in r["attempts"]:
            if a["from_cache"] or a["outcome"] in _SKIP_OUTCOMES or not a["url"]:
                continue
            samples.setdefault(a["url"], []).append(float(a["elapsed_ms"]))
    return {u: statistics.median(v) for u, v in samples.items()}


def modeled_latency(r: dict, latency: dict[str, float],
                    default_ms: float = 900.0) -> float:
    total = 0.0
    for a in r["attempts"]:
        if a["outcome"] in _SKIP_OUTCOMES:
            continue
        total += latency.get(a["url"], default_ms)
    return round(total, 1)


def _citation_accuracy(r: dict) -> tuple[int, int]:
    """Every evidence record must carry a non-empty quote and a real span."""
    good = total = 0
    for e in r["evidence"]:
        total += 1
        if e["method"] == "QUOTATION":
            if e["quote"] and e["span"] and e["raw_value"] and e["raw_value"] in e["quote"]:
                good += 1
        else:
            if e["derivation_rule"] and e["quote"]:
                good += 1
    return good, total


# Label provenance matters: a machine attestation is NOT a manual review.
# The headline metric keeps its original meaning; attested cases get their own.
# Three provenances, deliberately NOT interchangeable.
#   constructed  -- expected status follows from how we built the case
#                   (a x10 amount perturbation must block). Correct by design,
#                   but it is not evidence that a human checked anything.
#   human_review -- a person read the cited evidence and judged the outcome.
#   machine_attestation -- the machine produced an evidence dossier; still not
#                   a human. Formerly spelled "agent_review", which read like a
#                   review had happened. The old spelling is still accepted when
#                   reading older artifacts, never written.
# Lumping constructed in with human_review let the report present constructed
# accuracy under a "Manually Reviewed" heading, which the assignment defines as
# human judgement. They are now reported separately.
CONSTRUCTED_LABELS = ("constructed",)
HUMAN_LABELS = ("human_review",)
MACHINE_LABELS = ("machine_attestation", "agent_review")
LABELLED_LABELS = CONSTRUCTED_LABELS + HUMAN_LABELS


def _constructed(r: dict) -> bool:
    return r["ground_truth"].get("label_source") in CONSTRUCTED_LABELS


def _human(r: dict) -> bool:
    return r["ground_truth"].get("label_source") in LABELLED_LABELS


def _human_only(r: dict) -> bool:
    return r["ground_truth"].get("label_source") in HUMAN_LABELS


def _attested(r: dict) -> bool:
    return r["ground_truth"].get("label_source") in MACHINE_LABELS


def independence_metrics(results: list[dict]) -> dict:
    """Honesty metrics for the independence model.

    Echo Rate: among VERIFIED cases, how many rest on one declaration seen more
    than once (L2_ECHO) rather than genuinely separate origins. A high Echo Rate
    means "multi-source" is really multi-copy.

    Corroboration Rate: share of VERIFIED cases reaching L3_WEAK or better on
    every AF-critical field. Reported next to the level histogram so a reader can
    see that most VERIFIED outputs are single-source, not cross-checked.
    """
    ver = [r for r in results if r["status"] == Status.VERIFIED.value]
    levels = {}
    for r in ver:
        lv = r.get("case_corroboration_level") or "L0_NONE"
        levels[lv] = levels.get(lv, 0) + 1
    echo = levels.get("L2_ECHO", 0)
    strong = levels.get("L3_WEAK", 0) + levels.get("L4_STRONG", 0)

    def pct(a, b):
        return round(100.0 * a / b, 2) if b else None

    # Field-level echo: a field quoted by >1 doc but from a single origin family.
    fld_echo = fld_multi = 0
    for r in results:
        for name, c in (r.get("corroboration") or {}).items():
            ed = c.get("echo_docs") or []
            n_docs = len(ed) if isinstance(ed, (list, tuple, set)) else int(ed)
            if n_docs > 1:
                fld_multi += 1
                io = c.get("independent_origins") or []
                n_or = len(io) if isinstance(io, (list, tuple, set)) else int(io)
                if n_or <= 1:
                    fld_echo += 1
    # Field-level view. The case level is the MINIMUM over AF-critical fields,
    # so a footnote that corroborates only the amount cannot lift the case while
    # the dates remain single-source. Reporting the amount separately keeps that
    # real gain visible instead of hiding it behind the minimum.
    amt_levels: dict[str, int] = {}
    for r in ver:
        lv = ((r.get("corroboration") or {}).get("distribution_amount") or {}).get("level", "L0_NONE")
        amt_levels[lv] = amt_levels.get(lv, 0) + 1
    amt_strong = amt_levels.get("L3_WEAK", 0) + amt_levels.get("L4_STRONG", 0)
    amt_rate = amt_levels.get("L2_RATE", 0)
    return {
        "verified_cases": len(ver),
        "corroboration_level_counts": dict(sorted(levels.items())),
        "amount_corroboration_level_counts": dict(sorted(amt_levels.items())),
        # True event-level agreement: a second origin whose period covers THIS
        # declaration. Kept strictly apart from rate agreement below.
        "amount_corroboration_rate_pct": pct(amt_strong, len(ver)),
        # A second document agreeing on the standing rate, not on this period.
        # Reported separately because rates change: ExxonMobil's last reported
        # rate was 1.03 against a 1.07 declaration. Counting these together
        # would overstate cross-checking.
        "amount_rate_agreement_only_pct": pct(amt_rate, len(ver)),
        "echo_rate_pct": pct(echo, len(ver)),
        "corroboration_rate_pct": pct(strong, len(ver)),
        "single_source_verified_pct": pct(levels.get("L1_SINGLE", 0), len(ver)),
        "field_level_echo_pct": pct(fld_echo, fld_multi),
    }


def retrieval_metrics(results: list[dict]) -> dict:
    """Did the fallback ladder actually fire, and did it recover anything?

    A fallback that only runs after success is decoration. These counters exist
    so that mistake is visible in the report rather than hidden in the code.
    """
    n = len(results)
    invoked = recovered = embedded = structured = 0
    for r in results:
        steps = [a.get("step", "") for a in r.get("attempts") or []]
        if "xbrl_probe" in steps:
            invoked += 1
        evs = r.get("evidence") or []
        if any(e.get("extractor", "").endswith("+embedded") for e in evs):
            embedded += 1
        if any(e.get("extractor", "") in ("amount_xbrl_fact_v1",
                                          "currency_xbrl_unit_v1") for e in evs):
            structured += 1
        # Recovered = the structured channel supplied a field the page path
        # did not, on a case that would otherwise have had nothing.
        if r.get("diagnostics", {}).get("corroboration_only_docs") and any(
                e.get("extractor") == "amount_xbrl_fact_v1" for e in evs):
            recovered += 1

    def pct(a, b):
        return round(100.0 * a / b, 2) if b else None

    return {
        "fallback_invoked_pct": pct(invoked, n),
        "structured_fact_evidence_pct": pct(structured, n),
        "embedded_json_recovery_pct": pct(embedded, n),
        "fallback_supplied_amount_pct": pct(recovered, n),
    }


def conflict_metrics(results: list[dict]) -> dict:
    """Did the adjudicator name the RIGHT kind of disagreement?

    Status-only scoring hides a wrong diagnosis behind a right BLOCKED, so this
    checks the expected reason code on constructed conflict cases.
    """
    syn = [r for r in results if (r.get("ground_truth") or {}).get("expected_reason")]
    ok_status = ok_reason = 0
    kinds: dict[str, int] = {}
    for r in syn:
        want = r["ground_truth"]["expected_reason"]
        if r["status"] == r["ground_truth"]["expected_status"]:
            ok_status += 1
        if want in (r.get("reason_codes") or []):
            ok_reason += 1
    for r in results:
        for rc in (r.get("reason_codes") or []):
            if rc in ("GENUINE_VALUE_CONFLICT", "UNIT_MISMATCH_UNRESOLVED",
                      "SCOPE_DIFFERENCE_UNRESOLVED", "CURRENCY_MISMATCH"):
                kinds[rc] = kinds.get(rc, 0) + 1

    def pct(a, b):
        return round(100.0 * a / b, 2) if b else None

    return {
        "constructed_conflict_cases": len(syn),
        "conflict_status_accuracy_pct": pct(ok_status, len(syn)),
        "conflict_resolution_precision_pct": pct(ok_reason, len(syn)),
        "conflict_kind_counts": dict(sorted(kinds.items())),
    }


def _dev_domains(results: list[dict]) -> set[str]:
    """Hosts that supplied evidence on the dev split -- the 'seen' baseline."""
    from urllib.parse import urlsplit as _us
    out = set()
    for r in results:
        if r.get("split") != "dev":
            continue
        urls = {x["doc_id"]: x["url"] for x in r.get("documents") or []}
        for e in r.get("evidence") or []:
            u = urls.get(e["doc_id"], "")
            if u and not u.startswith("synthetic://"):
                out.add(_us(u).netloc)
    return out


def drift_metrics(results: list[dict], known_domains: set[str] | None = None) -> dict:
    """Leading indicators of market/format change.

    Correctness only moves after a human labels something, which can be weeks.
    These four move the same day, and they move BEFORE correctness does:

    - unknown_event_class_rate: the classifier no longer recognises what it reads
    - extraction_gap_rate: content is present but our extractor cannot read it
      (distinct from a dead path, where there is no content at all)
    - unrecognised_shape_rate: the sentinel saw a distribution shape we do not model
    - novel_evidence_domain_rate: evidence came from a host never seen in training

    A rise in any of these is a signal to look, not proof of an error. They are
    deliberately reported separately from correctness so nobody averages them in.
    """
    n = len(results)

    def pct(a, b):
        return round(100.0 * a / b, 2) if b else None

    unknown = gap = shape = novel = wrong_event = 0
    domains: dict[str, int] = {}
    for r in results:
        d = r.get("diagnostics") or {}
        ec = d.get("event_classes") or {}
        if ec and not any(k.startswith("CASH_DISTRIBUTION") for k in ec):
            unknown += 1
        if d.get("content_no_extraction"):
            gap += 1
        # Read fine, describes another period. Correct rejection, and a signal
        # about RETRIEVAL targeting rather than about the parser.
        if d.get("wrong_event_docs"):
            wrong_event += 1
        if d.get("event_shapes"):
            shape += 1
        for e in r.get("evidence") or []:
            url = next((x["url"] for x in r.get("documents") or []
                        if x["doc_id"] == e["doc_id"]), "")
            host = urlsplit(url).netloc
            if not host or url.startswith("synthetic://"):
                continue
            domains[host] = domains.get(host, 0) + 1
            if known_domains is not None and host not in known_domains:
                novel += 1
                break
    return {
        "unknown_event_class_rate_pct": pct(unknown, n),
        "extraction_gap_rate_pct": pct(gap, n),
        "wrong_event_doc_rate_pct": pct(wrong_event, n),
        "unrecognised_shape_rate_pct": pct(shape, n),
        "novel_evidence_domain_rate_pct": pct(novel, n) if known_domains is not None else None,
        "evidence_domains": dict(sorted(domains.items(), key=lambda kv: -kv[1])),
    }


def _scenario(r: dict) -> bool:
    return r.get("category") == "operational"


def _real(r: dict) -> bool:
    return r.get("category") in ("normal", "non_payer")


def _payer(r: dict) -> bool:
    return r.get("category") == "normal"


def sample_shape(results: list[dict]) -> dict:
    """How much independent information the sample actually carries.

    50 cases built from 15 events is not 50 independent observations. Perturbing
    one event five ways exercises adjudication, but it cannot support a
    confidence claim, and it inflates any percentage whose denominator is cases.
    """
    ev: dict[tuple, int] = {}
    for r in results:
        cid = r.get("case_id") or ""
        base = r.get("base_case_id") or cid
        ev[(base.split("-")[0], base)] = ev.get((base.split("-")[0], base), 0) + 1
    counts = sorted(ev.values(), reverse=True)
    real = [r for r in results if _real(r)]
    return {
        "distinct_base_events": len(ev),
        "cases_per_event_mean": round(len(results) / len(ev), 2) if ev else None,
        "max_cases_from_one_event": counts[0] if counts else 0,
        "real_cases": len(real),
        "real_payer_cases": sum(1 for r in results if _payer(r)),
        "constructed_share_pct": round(100.0 * sum(1 for r in results if _constructed(r))
                                       / len(results), 2) if results else None,
    }


def operational_metrics(scen: list[dict]) -> dict:
    """Feasibility at the event date, NOT correctness.

    Asked with as-of = ex-date and undated web evidence disallowed. A drop here
    is expected and is the honest answer to "could this have been decided then".
    """
    n = len(scen)
    if not n:
        return {"operational_cases": 0}
    ver = sum(1 for r in scen if r["status"] == Status.VERIFIED.value)
    unproven = sum(1 for r in scen
                   if (r.get("diagnostics") or {}).get("availability_unproven_docs"))
    future = sum(1 for r in scen
                 if (r.get("diagnostics") or {}).get("excluded_future_docs"))
    return {
        "operational_cases": n,
        "operational_verified_pct": round(100.0 * ver / n, 2),
        "operational_blocked_by_undated_evidence": unproven,
        "operational_blocked_by_future_filing": future,
    }


def lookahead_metrics(results: list[dict]) -> dict:
    """Did the decisive evidence exist when the event happened?

    A VERIFIED built on a 10-Q filed six weeks after the ex-date is a valid
    historical reconstruction and an invalid operational decision.
    """
    late = undated = ok = 0
    detail = []
    for r in results:
        if not _payer(r) or r["status"] != Status.VERIFIED.value:
            continue
        ex = (r.get("claim_fields") or {}).get("ex_date")
        pubs = [e.get("published_at") for e in (r.get("evidence") or [])
                if e.get("published_at")]
        if not pubs:
            undated += 1
            detail.append({"case_id": r["case_id"], "basis": "no_timestamp"})
        elif ex and min(pubs) > ex:
            # Look-ahead means NOTHING was public in time. Using max() would
            # flag a case that also has an earlier, perfectly usable filing --
            # CSCO is exactly that: a 09-02 filing plus a later 10-Q.
            late += 1
            detail.append({"case_id": r["case_id"], "basis": "no_evidence_public_by_ex_date",
                           "earliest": min(pubs), "ex_date": ex})
        else:
            ok += 1
    tot = late + undated + ok
    return {
        "verified_time_anchorable_pct": round(100.0 * ok / tot, 2) if tot else None,
        "verified_lookahead_cases": late,
        "verified_undated_evidence_cases": undated,
        "lookahead_detail": detail,
    }


def metrics(results: list[dict], latency: dict[str, float] | None = None,
            known_domains: set[str] | None = None) -> dict:
    # Operational twins are a feasibility scenario, never a correctness sample.
    scen = [r for r in results if _scenario(r)]
    results = [r for r in results if not _scenario(r)]
    n = len(results)
    if n == 0:
        return {}
    labelled = [r for r in results if _human(r)]
    reviewed = [r for r in results if _human(r) or _attested(r)]
    verified = [r for r in results if r["status"] == Status.VERIFIED.value]
    should_abstain = [r for r in labelled
                      if r["ground_truth"]["expected_status"] != Status.VERIFIED.value]
    correct = [r for r in labelled
               if r["status"] == r["ground_truth"]["expected_status"]]
    false_ver = [r for r in verified
                 if (_human(r) or _attested(r))
                 and r["ground_truth"]["expected_status"] != Status.VERIFIED.value]
    verified_real = [r for r in verified if _real(r)]
    false_ver_real = [r for r in false_ver if _real(r)]
    ev_correct = [r for r in reviewed
                  if r["status"] == r["ground_truth"]["expected_status"]]
    cit_good = sum(_citation_accuracy(r)[0] for r in results)
    cit_tot = sum(_citation_accuracy(r)[1] for r in results)
    attempts = [_network_attempts(r) for r in results]
    elapsed = [r["elapsed_ms"] for r in results]
    modeled = ([modeled_latency(r, latency) for r in results] if latency else [])

    def pct(a, b):
        return round(100.0 * a / b, 2) if b else None

    def p95(xs):
        return round(sorted(xs)[max(0, int(len(xs) * 0.95) - 1)], 1) if xs else None

    out = {
        "cases": n,
        "complete_field_coverage_pct": pct(sum(1 for r in results if _covered(r)), n),
        "labelled_cases": len(labelled),
        "unreviewed_cases": n - len(reviewed),
        "constructed_cases": sum(1 for r in results if _constructed(r)),
        "constructed_correctness_pct": pct(
            sum(1 for r in labelled if _constructed(r)
                and r["status"] == r["ground_truth"]["expected_status"]),
            sum(1 for r in results if _constructed(r))),
        # The assignment's metric. None means nobody has reviewed a case yet --
        # it must not be silently substituted with constructed-case accuracy.
        "human_reviewed_cases": sum(1 for r in results if _human_only(r)),
        "manually_reviewed_correctness_pct": pct(
            sum(1 for r in results if _human_only(r)
                and r["status"] == r["ground_truth"]["expected_status"]),
            sum(1 for r in results if _human_only(r))),
        "labelled_correctness_pct": pct(len(correct), len(labelled)),
        "machine_attested_correctness_pct": pct(
            sum(1 for r in results if _attested(r)
                and r["status"] == r["ground_truth"]["expected_status"]),
            sum(1 for r in results if _attested(r))),
        "machine_attested_cases": sum(1 for r in results if _attested(r)),
        "evidence_reviewed_cases": len(reviewed),
        "evidence_reviewed_correctness_pct": pct(len(ev_correct), len(reviewed)),
        "retrieval_attempts_mean": round(statistics.mean(attempts), 2),
        "retrieval_attempts_median": statistics.median(attempts),
        "retrieval_attempts_total": sum(attempts),
        "elapsed_ms_mean": round(statistics.mean(elapsed), 1),
        "elapsed_ms_median": statistics.median(elapsed),
        "elapsed_ms_p95": p95(elapsed),
        "modeled_live_ms_mean": round(statistics.mean(modeled), 1) if modeled else None,
        "modeled_live_ms_median": statistics.median(modeled) if modeled else None,
        "modeled_live_ms_p95": p95(modeled),
        # The complementary error, previously unmeasured: a case that SHOULD
        # verify but did not. Appropriate Abstention only asks whether we held
        # back when we should have; it says nothing about holding back too much.
        # SCOPE WARNING: `reviewed` includes only cases the machine itself
        # attested as VERIFIED, so this figure is near-tautological -- a case it
        # failed never gets attested and never enters the denominator. Kept for
        # continuity; the real-case upper bound below is the honest one.
        "over_abstention_reviewed_only_pct": pct(
            sum(1 for r in reviewed
                if r["ground_truth"]["expected_status"] == Status.VERIFIED.value
                and r["status"] != Status.VERIFIED.value),
            sum(1 for r in reviewed
                if r["ground_truth"]["expected_status"] == Status.VERIFIED.value)),
        # Every real payer claim is a dividend that exists in the public record.
        # Blocking it is a miss whether or not a human has signed off. Upper
        # bound because the vendor row itself is unconfirmed: some misses may be
        # the vendor being wrong rather than us being over-cautious.
        "real_payer_cases": sum(1 for r in results if _payer(r)),
        "real_payer_not_verified": sum(1 for r in results if _payer(r)
                                       and r["status"] != Status.VERIFIED.value),
        "over_abstention_real_upper_bound_pct": pct(
            sum(1 for r in results if _payer(r) and r["status"] != Status.VERIFIED.value),
            sum(1 for r in results if _payer(r))),
        "real_payer_coverage_pct": pct(sum(1 for r in results if _payer(r) and _covered(r)),
                                       sum(1 for r in results if _payer(r))),
        "real_payer_verified_pct": pct(sum(1 for r in results if _payer(r)
                                           and r["status"] == Status.VERIFIED.value),
                                       sum(1 for r in results if _payer(r))),
        "should_verify_cases": sum(1 for r in reviewed
                                   if r["ground_truth"]["expected_status"] == Status.VERIFIED.value),
        "over_abstention_pct": pct(
            sum(1 for r in reviewed
                if r["ground_truth"]["expected_status"] == Status.VERIFIED.value
                and r["status"] != Status.VERIFIED.value),
            sum(1 for r in reviewed
                if r["ground_truth"]["expected_status"] == Status.VERIFIED.value)),
        # Cases excluded from every correctness figure. Disclosed, not hidden:
        # these are exactly the real-issuer cases still awaiting review.
        "unreviewed_expected_verified": sum(
            1 for r in results if not (_human(r) or _attested(r))
            and r["ground_truth"]["expected_status"] == Status.VERIFIED.value),
        "unreviewed_not_verified": sum(
            1 for r in results if not (_human(r) or _attested(r))
            and r["ground_truth"]["expected_status"] == Status.VERIFIED.value
            and r["status"] != Status.VERIFIED.value),
        "abstention_cases": len(should_abstain),
        "appropriate_abstention_pct": pct(
            sum(1 for r in should_abstain if r["status"] != Status.VERIFIED.value),
            len(should_abstain)),
        "verified_outputs": len(verified),
        "false_verification_rate_pct": pct(len(false_ver), len(verified)),
        # 0/n is not proof of a zero rate. The denominator here is the number of
        # VERIFIED outputs, NOT the number of cases -- reporting it against all
        # cases makes the bound look twice as tight as it is.
        "false_verification_upper95_pct": (
            round(100.0 * (1.0 - 0.05 ** (1.0 / len(verified))), 2)
            if verified and not false_ver else None),
        "false_verification_basis": (
            "denominator = VERIFIED outputs; upper95 is the one-sided 95% bound "
            "1-0.05^(1/n) for zero observed failures, reported only when n>0 and "
            "no failure was observed"),
        # The bound above pools real and constructed releases. A constructed
        # case cannot fail in a way we did not design, so counting it enlarges n
        # and tightens the bound without adding any information about the real
        # world. The real-only bound is the one that should be quoted; it is
        # always the weaker (larger) of the two.
        "verified_outputs_real": len(verified_real),
        "false_verification_real_rate_pct": pct(len(false_ver_real), len(verified_real)),
        "false_verification_real_upper95_pct": (
            round(100.0 * (1.0 - 0.05 ** (1.0 / len(verified_real))), 2)
            if verified_real and not false_ver_real else None),
        "false_verification_real_basis": (
            "denominator = VERIFIED outputs on REAL events only (category normal "
            "or non_payer); constructed and scenario releases excluded because "
            "they cannot fail in a way we did not design"),
        "evidence_citation_accuracy_pct": pct(cit_good, cit_tot),
        "status_counts": {s.value: sum(1 for r in results if r["status"] == s.value)
                          for s in Status},
    }
    out.update(sample_shape(results))
    out.update(operational_metrics(scen))
    out.update(lookahead_metrics(results))
    out["elapsed_ms_basis"] = "replay CPU wall clock; network excluded"
    out["modeled_latency_basis"] = "derived from retrieval attempts x per-URL live cost"
    out.update(independence_metrics(results))
    out.update(conflict_metrics(results))
    out.update(retrieval_metrics(results))
    # Both routes must be judged against the SAME "seen" host set, otherwise
    # the weaker route looks novel simply because it found less evidence.
    out.update(drift_metrics(
        results, known_domains if known_domains is not None else _dev_domains(results)))
    return out


def compare(base: list[dict], cand: list[dict],
            latency: dict[str, float] | None = None,
            known_domains: set[str] | None = None) -> dict:
    # The "seen" host baseline must come from the FULL dev split. Deriving it
    # from the slice being scored makes every holdout host look novel, because a
    # holdout-only slice contains no dev rows at all.
    kd = known_domains if known_domains is not None else _dev_domains(cand)
    b = {r["case_id"]: r for r in base}
    c = {r["case_id"]: r for r in cand}
    ids = sorted(set(b) & set(c))
    rows = []
    for cid in ids:
        rb, rc = b[cid], c[cid]
        rows.append({
            "case_id": cid,
            "split": rb["split"],
            "category": rb["category"],
            "dev_exposure": rb.get("dev_exposure", ""),
            "expected": rb["ground_truth"]["expected_status"],
            "labelled": rb["ground_truth"].get("label_source") in HUMAN_LABELS,
            "label_source": rb["ground_truth"].get("label_source"),
            "baseline_status": rb["status"],
            "candidate_status": rc["status"],
            "baseline_attempts": _network_attempts(rb),
            "candidate_attempts": _network_attempts(rc),
            "baseline_ms": rb["elapsed_ms"],
            "candidate_ms": rc["elapsed_ms"],
            "baseline_modeled_ms": modeled_latency(rb, latency) if latency else None,
            "candidate_modeled_ms": modeled_latency(rc, latency) if latency else None,
            "baseline_covered": _covered(rb),
            "candidate_covered": _covered(rc),
        })
    return {"per_case": rows,
            "baseline": metrics(base, latency, kd),
            "candidate": metrics(cand, latency, kd)}


# Metrics with a direction, so "where is the candidate worse" can be computed
# rather than asserted. True means a smaller number is better.
_DIRECTIONAL = (
    ("retrieval_attempts_mean", "Retrieval attempts (mean)", True),
    ("retrieval_attempts_total", "Retrieval attempts (total)", True),
    ("modeled_live_ms_mean", "Modelled live latency (mean ms)", True),
    ("modeled_live_ms_median", "Modelled live latency (median ms)", True),
    ("modeled_live_ms_p95", "Modelled live latency (P95 ms)", True),
    ("elapsed_ms_median", "Replay CPU (median ms)", True),
    ("elapsed_ms_p95", "Replay CPU (P95 ms)", True),
    ("real_payer_verified_pct", "REAL VERIFIED %", False),
    ("real_payer_coverage_pct", "REAL coverage %", False),
    ("appropriate_abstention_pct", "Appropriate abstention %", False),
    ("conflict_status_accuracy_pct", "Conflict accuracy %", False),
    ("evidence_citation_accuracy_pct", "Citation accuracy %", False),
    ("over_abstention_real_upper_bound_pct", "Over-abstention upper bound %", True),
    ("false_verification_rate_pct", "False verification %", True),
)


def markdown_report(cmp_all: dict, cmp_dev: dict, cmp_hold: dict,
                    protocol: dict, cmp_fresh: dict | None = None,
                    ablation: dict | None = None) -> str:
    def table(m_b: dict, m_c: dict, title: str) -> str:
        keys = [
            ("cases", "Cases (correctness sample)"),
            ("distinct_base_events", "Distinct base events (n)"),
            ("max_cases_from_one_event", "Max cases derived from one event"),
            ("constructed_share_pct", "Constructed share of sample %"),
            ("real_payer_cases", "REAL payer cases (n)"),
            ("real_payer_coverage_pct", "REAL Complete-field Coverage %"),
            ("real_payer_verified_pct", "REAL VERIFIED %"),
            ("complete_field_coverage_pct", "All-sample Coverage % (inflated by variants)"),
            ("cases", "Scored cases (n)"),
            ("labelled_cases", "Labelled cases (n)"),
            ("constructed_cases", "Constructed cases (n)"),
            ("machine_attested_cases", "Machine-attested cases (n)"),
            ("evidence_reviewed_correctness_pct", "Evidence-reviewed Correctness %"),
            ("evidence_reviewed_cases", "Evidence-reviewed cases (n)"),
            ("retrieval_attempts_mean", "Retrieval Attempts (mean)"),
            ("retrieval_attempts_total", "Retrieval Attempts (total)"),
            ("modeled_live_ms_median", "Modeled live latency median (ms)"),
            ("modeled_live_ms_p95", "Modeled live latency P95 (ms)"),
            ("elapsed_ms_median", "Replay CPU median (ms, candidate does more parsing)"),
            ("verified_time_anchorable_pct", "VERIFIED time-anchorable at ex-date %"),
            ("verified_lookahead_cases", "VERIFIED relying on later filings (n)"),
            ("verified_undated_evidence_cases", "VERIFIED on undated web evidence (n)"),
            ("operational_cases", "Operational scenario cases (n)"),
            ("operational_verified_pct", "Operational VERIFIED % (as-of = ex-date)"),
            ("operational_blocked_by_undated_evidence", "Operational: undated evidence excluded (n)"),
            ("operational_blocked_by_future_filing", "Operational: filing not yet public (n)"),
            ("constructed_correctness_pct", "Constructed-case Correctness %"),
            ("human_reviewed_cases", "Human-reviewed cases (n)"),
            ("manually_reviewed_correctness_pct", "Manually Reviewed Correctness %"),
            ("machine_attested_correctness_pct", "Machine-attested Correctness %"),
            ("over_abstention_real_upper_bound_pct", "Over-abstention % (REAL, upper bound)"),
            ("real_payer_not_verified", "REAL payer cases still blocked (n)"),
            ("over_abstention_reviewed_only_pct", "Over-abstention % (reviewed-only, circular)"),
            ("unreviewed_not_verified", "Unreviewed real cases still blocked (n)"),
            ("appropriate_abstention_pct", "Appropriate Abstention %"),
            ("abstention_cases", "Abstention cases (n)"),
            ("false_verification_rate_pct", "False Verification %"),
            ("false_verification_upper95_pct", "False Verification one-sided 95% upper bound %"),
            ("false_verification_real_upper95_pct",
             "False Verification 95% upper bound % (REAL events only)"),
            ("evidence_citation_accuracy_pct", "Evidence Citation Accuracy %"),
            ("constructed_conflict_cases", "Constructed conflict cases (n)"),
            ("conflict_status_accuracy_pct", "Conflict Status Accuracy %"),
            ("conflict_resolution_precision_pct", "Conflict Diagnosis Precision %"),
            ("verified_cases", "VERIFIED outputs (n)"),
            ("single_source_verified_pct", "Single-source VERIFIED %"),
            ("echo_rate_pct", "Echo Rate % (same release counted twice)"),
            ("corroboration_rate_pct", "Corroboration Rate % (L3+ on AF-critical)"),
            ("amount_corroboration_rate_pct", "Amount Corroboration Rate % (L3+, same period)"),
            ("amount_rate_agreement_only_pct", "Amount rate-agreement only % (L2_RATE)"),
            ("fallback_invoked_pct", "Fallback ladder invoked %"),
            ("structured_fact_evidence_pct", "Structured-fact evidence %"),
            ("embedded_json_recovery_pct", "Embedded-JSON recovery %"),
            ("field_level_echo_pct", "Field-level Echo %"),
            ("unknown_event_class_rate_pct", "DRIFT: unknown event class %"),
            ("extraction_gap_rate_pct", "DRIFT: extraction gap % (nothing parsed)"),
            ("wrong_event_doc_rate_pct", "DRIFT: wrong-period document % (parsed, rejected)"),
            ("unrecognised_shape_rate_pct", "DRIFT: unrecognised shape %"),
            ("novel_evidence_domain_rate_pct", "DRIFT: novel evidence domain %"),
        ]
        # Every rate is printed WITH its denominator. The previous single table
        # put a 23-case pass rate next to retrieval counts taken over all 59
        # labelled cases, which invites the reader to divide one by the other.
        n_real = m_c.get("real_payer_cases")
        n_all = m_c.get("labelled_cases")
        n_case = m_c.get("cases")
        n_ver = m_c.get("verified_outputs")
        n_abs = m_c.get("abstention_cases")
        n_ops = m_c.get("operational_cases")
        n_con = m_c.get("constructed_cases")
        n_rev = m_c.get("evidence_reviewed_cases")
        n_hum = m_c.get("human_reviewed_cases")
        n_att = m_c.get("machine_attested_cases")
        n_cfl = m_c.get("constructed_conflict_cases")
        REAL = f"REAL payer cases ({n_real})"
        ALL = f"labelled cases ({n_all})"
        # Coverage, retrieval and latency are computed over EVERY scored case,
        # not only the labelled subset. Printing them against the labelled
        # count invited 1026/45 instead of the actual 1026/68.
        SAMPLE = f"scored cases ({n_case})"
        VER = f"VERIFIED outputs ({n_ver})"
        DOCS = "documents fetched"
        denom = {
            "real_payer_coverage_pct": REAL, "real_payer_verified_pct": REAL,
            "real_payer_not_verified": REAL,
            "over_abstention_real_upper_bound_pct": REAL,
            "complete_field_coverage_pct": SAMPLE,
            "retrieval_attempts_mean": SAMPLE, "retrieval_attempts_total": SAMPLE,
            "modeled_live_ms_median": SAMPLE, "modeled_live_ms_p95": SAMPLE,
            "modeled_live_ms_mean": SAMPLE, "elapsed_ms_median": SAMPLE,
            "elapsed_ms_mean": SAMPLE, "elapsed_ms_p95": SAMPLE,
            "evidence_reviewed_correctness_pct": f"evidence-reviewed ({n_rev})",
            "over_abstention_reviewed_only_pct": f"evidence-reviewed ({n_rev})",
            "manually_reviewed_correctness_pct": f"human-reviewed ({n_hum})",
            "machine_attested_correctness_pct": f"machine-attested ({n_att})",
            "constructed_correctness_pct": f"constructed cases ({n_con})",
            "operational_verified_pct": f"operational cases ({n_ops})",
            "appropriate_abstention_pct": f"abstention cases ({n_abs})",
            "false_verification_rate_pct": VER, "false_verification_upper95_pct": VER,
            "verified_time_anchorable_pct": VER, "single_source_verified_pct": VER,
            "corroboration_rate_pct": VER, "amount_corroboration_rate_pct": VER,
            "amount_rate_agreement_only_pct": VER,
            "conflict_status_accuracy_pct": f"conflict cases ({n_cfl})",
            "conflict_resolution_precision_pct": f"conflict cases ({n_cfl})",
            "evidence_citation_accuracy_pct": "quoted fields",
            "echo_rate_pct": "evidence items", "field_level_echo_pct": "evidence items",
            "fallback_invoked_pct": DOCS, "structured_fact_evidence_pct": DOCS,
            "embedded_json_recovery_pct": DOCS,
            "unknown_event_class_rate_pct": DOCS, "extraction_gap_rate_pct": DOCS,
            "wrong_event_doc_rate_pct": DOCS, "unrecognised_shape_rate_pct": DOCS,
            "novel_evidence_domain_rate_pct": DOCS,
        }
        lines = [f"### {title}", "",
                 "| Metric | Denominator | v0-naive | v1-playbook |",
                 "|---|---|---|---|"]
        for k, label in keys:
            d = "count" if label.endswith("(n)") else denom.get(k, "—")
            lines.append(f"| {label} | {d} | {m_b.get(k)} | {m_c.get(k)} |")
        return "\n".join(lines)

    out = ["# US-DIST Routing Improvement — Paired Evaluation", "",
           f"Generated: {_now()}", "",
           "## Protocol", ""]
    for k, v in protocol.items():
        out.append(f"- **{k}**: {v}")
    out += ["", "## Results", "",
            table(cmp_all["baseline"], cmp_all["candidate"], "All cases"), "",
            table(cmp_dev["baseline"], cmp_dev["candidate"], "Development split"), "",
            table(cmp_hold["baseline"], cmp_hold["candidate"],
                  "Held-out issuers (CONTAMINATED: rules were tuned on these)"), ""]
    if cmp_fresh:
        out += [table(cmp_fresh["baseline"], cmp_fresh["candidate"],
                      "FRESH issuers (fetched as a clean split; rules changed "
                      "since — no longer one-shot)"), ""]
    if ablation:
        out += ["## Ablation — which change actually pays", "",
                "Each row disables ONE candidate mechanism and re-measures on the",
                "identical snapshots. `delta` is the drop versus the full candidate.",
                "", "| Disabled | REAL VERIFIED % | REAL coverage % | Attempts mean | Δ VERIFIED pp |",
                "|---|---|---|---|---|"]
        full = ablation.get("full") or {}
        for name, m in ablation.items():
            if name == "full":
                continue
            d = (m.get("real_payer_verified_pct") or 0) - (full.get("real_payer_verified_pct") or 0)
            out.append(f"| {name} | {m.get('real_payer_verified_pct')} | "
                       f"{m.get('real_payer_coverage_pct')} | "
                       f"{m.get('retrieval_attempts_mean')} | {round(d, 2)} |")
        out += ["", f"| (none — full candidate) | {full.get('real_payer_verified_pct')} | "
                f"{full.get('real_payer_coverage_pct')} | "
                f"{full.get('retrieval_attempts_mean')} | 0 |", ""]
    out += ["", "## Where the candidate is WORSE", "",
            "Generated by comparing every directional metric, not by picking a",
            "few. An average improvement can hide a tail regression: the candidate",
            "reads more documents per case, so it can search longer on an issuer",
            "it has no playbook for even while the overall mean falls.",
            "",
            "Latency here is MODELLED from observed per-URL live cost, not a",
            "measured network SLA. It is a policy-cost comparison, not a promise.",
            ""]
    groups = [("all", cmp_all), ("dev", cmp_dev), ("holdout", cmp_hold)]
    if cmp_fresh:
        groups.append(("fresh", cmp_fresh))
    reg_rows = []
    for gname, g in groups:
        for key, label, lower_better in _DIRECTIONAL:
            b, c = g["baseline"].get(key), g["candidate"].get(key)
            if b is None or c is None:
                continue
            worse = (c > b) if lower_better else (c < b)
            if worse:
                reg_rows.append(f"| {gname} | {label} | {b} | {c} | "
                                f"{round(c - b, 2)} |")
    if reg_rows:
        out += ["| Split | Metric | v0-naive | v1-playbook | Change (adverse) |",
                "|---|---|---|---|---|"] + reg_rows + [""]
    else:
        out += ["No directional metric regressed.", ""]
    out += ["## Per-case detail", "",
            "| Case | Split | Category | Expected | v0 | v1 | Attempts v0→v1 | Modeled ms v0→v1 |",
            "|---|---|---|---|---|---|---|---|"]
    for r in cmp_all["per_case"]:
        out.append(
            f"| {r['case_id']} | {r['split']} | {r['category']} | {r['expected']} | "
            f"{r['baseline_status']} | {r['candidate_status']} | "
            f"{r['baseline_attempts']}→{r['candidate_attempts']} | "
            f"{r['baseline_modeled_ms']}→{r['candidate_modeled_ms']} |")
    out += ["", "## Caveats", "",
            "- **The sample is not 50 independent observations.** Count the distinct",
            "base events, not the cases: most rows are perturbations of a handful of",
            "events. Percentages over all cases are inflated by that composition;",
            "the REAL payer rows are the comparable ones.",
            "- **Every split is now contaminated.** PEP, XOM, HD, AVGO and CSCO",
            "drove rule design. Splitting by ticker prevents playbook path",
            "memorisation, not rule tuning. FRESH was fetched as a clean split,",
            "but rules were changed afterwards and its pass count moved, so it is",
            "no longer a one-shot out-of-sample measurement either. A genuinely",
            "clean number requires a new issuer batch that no rule has seen.",
            "- **Over-abstention has two figures on purpose.** The reviewed-only one",
            "is near-tautological: the machine attests only cases it verified, so a",
            "case it failed never enters that denominator. The REAL upper bound",
            "counts every blocked public dividend, and is an upper bound because",
            "the vendor row itself is unconfirmed.",
            "- **Truth basis.** For real claims the expected status comes from the",
            "vendor row, which is never used as evidence. Until a human signs, a",
            "wrong block and a wrong vendor row cannot be told apart.",
            "- **Historical reconstruction is not operational feasibility.** The",
            "default as-of is today, so a 10-Q filed weeks after the ex-date still",
            "counts. The operational rows re-ask each event at its ex-date and",
            "disallow undated web evidence; the drop there is the honest answer.",
            "- **Modeled latency is derived from attempts**, not an independent",
            "measurement: attempts x observed per-URL live cost. Replay CPU time is",
            "reported separately and is HIGHER for the candidate, which parses more.",
            "- **AF impact is illustrative.** Tax defaults to 0 and price to 100; no",
            "withholding-rate table by country of incorporation is implemented.",
            "- **Two correctness metrics, deliberately separate.** "
            "`Reviewed Correctness` counts only constructed + human-reviewed cases. "
            "`Evidence-reviewed Correctness` additionally counts `machine_attestation` "
            "cases, which are machine attestations against cited evidence, NOT "
            "human review. Never quote the second as if it were the first.",
            "- **Attestation has a selection effect.** A real claim earns an "
            "`machine_attestation` label only when at least one route produced VERIFIED "
            "with checkable citations; claims where every route failed stay "
            "`pending_review` and are excluded. Both routes are examined so the "
            "label is not selected on candidate success alone, but the absolute "
            "level is still upward-biased: unreachable-evidence cases are absent "
            "from the denominator. Read the v0→v1 difference, not the level.",
            "- **Retrieval Attempts** counts retrieval steps the policy issued, "
            "including cache reads; only deliberate skips are excluded. Counting "
            "live socket calls would score every replay run as zero.",
            "- **Modeled live latency** sums the observed per-URL live latency "
            "(measured once during the warm phase) over the URLs each route "
            "requests. Both routes are charged the same per-URL cost, so the "
            "difference is attributable to policy. URLs with no live sample are "
            "charged a documented 900 ms default.",
            "- **Replay CPU** is shown separately; it is parsing/verification cost, "
            "not real-world latency, and can be higher for the candidate because it "
            "reads more (and more relevant) documents.",
            "- Correctness and abstention are computed only over labelled cases. "
            "Real vendor claims remain `pending_review` until a human confirms "
            "them against the cited evidence; the unreviewed count is disclosed above.",
            "- Held-out issuers were never seen during playbook training, so the "
            "candidate runs cold on them.",
            ""]
    return "\n".join(out)
