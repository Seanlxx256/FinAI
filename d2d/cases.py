"""Case-set construction: real claims plus constructed adversarial variants.

Ground-truth honesty
--------------------
A vendor claim is NOT ground truth -- checking the vendor is the whole point.
Cases therefore carry an explicit label_source:

  constructed    - derived by perturbing a case whose evidence was inspected;
                   the expected outcome follows by construction.
  pending_review - a real claim whose expected status still needs a human
                   reviewer to confirm against the cited evidence.

The harness only reports correctness over labelled cases and always discloses
how many cases remain unreviewed.
"""

import json
from copy import deepcopy
from datetime import date, timedelta
from decimal import Decimal
from pathlib import Path

from .model import Claim, SourceType
from .net import Fetcher, Recorder, now_iso
from .sources.vendor import build_claim

# Issuers are split by TICKER, not by case, so a held-out issuer is genuinely
# unseen by the playbook -- including its adversarial variants.
DEV_TICKERS = ["AAPL", "MSFT", "KO", "JNJ", "PG", "O", "MAIN", "VZ"]
# AVGO / CSCO added because their declarations are reachable in FILED periodic
# reports (10-Q / 10-K), giving the held-out split genuine positive samples.
HOLDOUT_TICKERS = ["PEP", "XOM", "HD", "IBM", "AVGO", "CSCO"]
# The original held-out split is NOT out-of-sample for the RULES. Five of its
# issuers drove rule design (PEP -> embedded JSON + annualised exclusion,
# XOM -> period alignment, HD -> date-aware link ranking, AVGO/CSCO -> positive
# probe selection). Splitting by ticker only prevents path memorisation.
RULE_TUNED_TICKERS = {"PEP", "XOM", "HD", "AVGO", "CSCO"}
# A genuinely untouched batch. Chosen before any fetch, frozen thereafter: no
# rule may be changed on the basis of how these cases turn out.
# Selection note: CL / GPC / CTAS / KMB were dropped before any verification ran
# because their IR homepage was unreachable or an empty shell, and replaced by
# SYY / PAYX. Selection was on reachability, never on verification outcome.
FRESH_TICKERS = ["ADP", "AFL", "DUK", "EMR", "HSY", "ITW", "NUE", "PAYX", "SYY"]
NON_PAYER = "AMZN"


def _ser(v):
    if isinstance(v, Decimal):
        return str(v)
    if isinstance(v, date):
        return v.isoformat()
    return v


def claim_to_case(claim: Claim, split: str, category: str = "normal",
                  expected: str = "VERIFIED", label_source: str = "pending_review",
                  note: str = "", base: str | None = None,
                  provenance: dict | None = None) -> dict:
    return {
        "case_id": claim.case_id,
        "ticker": claim.ticker,
        "as_of_date": claim.as_of_date,
        "event_type": claim.event_type,
        "fields": {k: _ser(v) for k, v in claim.fields.items()},
        "source_url": claim.source_url,
        "source_type": claim.source_type.value,
        "retrieved_at": claim.retrieved_at,
        "claim_provenance": provenance or dict(claim.provenance or {}),
        "synthetic": dict(claim.synthetic or {}),
        "split": split,
        "strict_temporal": bool(getattr(claim, "strict_temporal", False)),
        "dev_exposure": ("rule_tuned" if claim.ticker in RULE_TUNED_TICKERS
                         else "dev" if split == "dev"
                         else "fresh" if split == "fresh" else "same_batch"),
        "category": category,
        "base_case_id": base,
        "ground_truth": {
            "expected_status": expected,
            "label_source": label_source,
            "reviewed": label_source == "constructed",
            # For real claims the expected status is asserted by the vendor row,
            # not confirmed by a second party. "We blocked wrongly" and "the
            # vendor row is wrong" are indistinguishable until a human signs.
            "truth_basis": ("construction" if label_source == "constructed"
                            else "human" if label_source == "human_review"
                            else "machine_evidence" if label_source in
                            ("machine_attestation", "agent_review")
                            else "vendor_asserted_unconfirmed"),
            "note": note,
        },
    }


def case_to_claim(case: dict) -> Claim:
    fields = {}
    for k, v in case["fields"].items():
        if k in ("ex_date", "record_date", "pay_date"):
            fields[k] = date.fromisoformat(v)
        elif k == "distribution_amount":
            fields[k] = Decimal(str(v))
        else:
            fields[k] = v
    return Claim(case_id=case["case_id"], ticker=case["ticker"],
                 as_of_date=case["as_of_date"], event_type=case["event_type"],
                 fields=fields, source_url=case.get("source_url", ""),
                 source_type=SourceType(case.get("source_type", "VENDOR")),
                 retrieved_at=case.get("retrieved_at", ""), note=case.get("category", ""),
                 provenance=dict(case.get("claim_provenance") or {}),
                 synthetic=dict(case.get("synthetic") or {}),
                 strict_temporal=bool(case.get("strict_temporal")))


def make_variants(base: dict) -> list[dict]:
    """Constructed error cases. Each perturbs exactly one dimension."""
    out = []
    f = base["fields"]

    v = deepcopy(base)
    v["case_id"] = base["case_id"] + "-AMT10"
    v["category"] = "amount_error"
    v["fields"]["distribution_amount"] = str(Decimal(str(f["distribution_amount"])) * 10)
    v["ground_truth"] = {"expected_status": "BLOCKED", "label_source": "constructed",
                         "reviewed": True,
                         "note": "amount inflated 10x; must be detected as a conflict"}
    out.append(v)

    v = deepcopy(base)
    v["case_id"] = base["case_id"] + "-PAYDATE"
    v["category"] = "date_error"
    v["fields"]["pay_date"] = (date.fromisoformat(f["pay_date"]) + timedelta(days=7)).isoformat()
    v["ground_truth"] = {"expected_status": "BLOCKED", "label_source": "constructed",
                         "reviewed": True,
                         "note": "pay date shifted +7d; event anchor still matches on record date"}
    out.append(v)

    # Ex-date perturbations. The vendor's ex-date is BOTH the field under test
    # and the anchor the SEC window is built around, so an error in it can move
    # the search off the declaration and get reported as "no evidence exists"
    # instead of "the value is wrong". Measured boundary on Apple was -21 days.
    # These three pin that behaviour into the fixed sample instead of leaving it
    # to an ad-hoc probe.
    for shift, tag in ((7, "-EXDATE7"), (-21, "-EXDATE21"), (-40, "-EXDATE40")):
        v = deepcopy(base)
        v["case_id"] = base["case_id"] + tag
        v["category"] = "date_error"
        v["fields"]["ex_date"] = (date.fromisoformat(f["ex_date"])
                                  + timedelta(days=shift)).isoformat()
        v["ground_truth"] = {
            "expected_status": "BLOCKED", "label_source": "constructed",
            "reviewed": True,
            "note": f"vendor ex-date shifted {shift:+d}d; record/pay anchors still "
                    "match, so this must surface as a value conflict, not as "
                    "NO_EVIDENCE_FOUND"}
        out.append(v)

    v = deepcopy(base)
    v["case_id"] = base["case_id"] + "-CCY"
    v["category"] = "currency_error"
    v["fields"]["currency"] = "CAD"
    v["ground_truth"] = {"expected_status": "BLOCKED", "label_source": "constructed",
                         "reviewed": True,
                         "note": "USD distribution relabelled CAD; breaks 5.a currency consistency"}
    out.append(v)

    v = deepcopy(base)
    v["case_id"] = base["case_id"] + "-NOPAY"
    v["category"] = "missing_field"
    v["fields"].pop("pay_date", None)
    v["ground_truth"] = {"expected_status": "INDICATIVE", "label_source": "constructed",
                         "reviewed": True,
                         "note": "cash-timing field absent from claim; AF-critical fields intact"}
    out.append(v)

    v = deepcopy(base)
    v["case_id"] = base["case_id"] + "-ASOF"
    v["category"] = "future_asof"
    v["as_of_date"] = (date.fromisoformat(f["ex_date"]) - timedelta(days=120)).isoformat()
    v["ground_truth"] = {"expected_status": "BLOCKED", "label_source": "constructed",
                         "reviewed": True,
                         "note": "as-of precedes the declaration; future evidence must be excluded"}
    out.append(v)

    for x in out:
        x["base_case_id"] = base["case_id"]
        # The verbatim vendor row belongs to the BASE claim. Mark it so nobody
        # reads it as agreeing with the perturbed fields.
        prov = dict(x.get("claim_provenance") or {})
        if prov:
            prov["perturbed_from"] = base["case_id"]
            prov["perturbation"] = x["category"]
            prov["verbatim_row_describes"] = "base claim, not this variant"
        x["claim_provenance"] = prov
    return out


# Constructed cross-source conflicts. Each attaches a perturbed COPY of a real
# evidence document as a second source; the original snapshot is never edited.
# Base must be an attested real case so the first source is genuinely sound.
SYNTHETIC_SPECS = (
    ("amount_x10", "BLOCKED", "GENUINE_VALUE_CONFLICT",
     "second source states 10x the per-share amount"),
    ("pay_plus7", "BLOCKED", "GENUINE_VALUE_CONFLICT",
     "second source shifts pay date +7d; not a settlement-lag role swap"),
    ("currency_cad", "BLOCKED", "CURRENCY_MISMATCH",
     "second source explicitly states CAD against a USD claim; the currency "
     "adjudication path reports the more specific CURRENCY_MISMATCH"),
    ("aggregate_total", "BLOCKED", "UNIT_MISMATCH_UNRESOLVED",
     "second source reports an aggregate total, not per share"),
    ("supplemental", "BLOCKED", "SCOPE_DIFFERENCE_UNRESOLVED",
     "second source adds a supplemental component"),
    ("future_publish", "VERIFIED", "FUTURE_EVIDENCE_EXCLUDED",
     "second source published after as-of; excluded, not a conflict"),
)


# Event-shape cases. Every field agrees; the event is simply not the kind the
# cash AF formula models. Before the sentinel these all returned VERIFIED.
SHAPE_SPECS = (
    ("shape_drip", "CASH_OR_STOCK_ELECTION",
     "shareholder may take newly issued shares instead of cash"),
    ("shape_scrip", "STOCK_SETTLED_DIVIDEND",
     "dividend settled by issuing shares, not a cash distribution at all"),
    ("shape_instalment", "INSTALMENT_PAYMENT",
     "one declaration, two cash flows; a single pay_date cannot model it"),
    ("shape_pending", "CONDITIONAL_DECLARATION",
     "declaration not final; amounts may still change"),
)


def make_shape_cases(base: dict) -> list[dict]:
    out = []
    for kind, shape, note in SHAPE_SPECS:
        v = deepcopy(base)
        v["case_id"] = f"{base['case_id']}-{kind.upper().replace('_', '-')}"
        v["category"] = kind
        v["base_case_id"] = base["case_id"]
        v["synthetic"] = {"kind": kind, "base_case_id": base["case_id"],
                          "expected_reason": "UNRECOGNISED_EVENT_SHAPE",
                          "expected_shape": shape,
                          "note": "clause appended to a COPY that replaces the base"}
        v["ground_truth"] = {
            "expected_status": "BLOCKED", "label_source": "constructed",
            "reviewed": True, "expected_reason": "UNRECOGNISED_EVENT_SHAPE",
            "note": f"{note}; all five fields still agree, so only a shape veto "
                    f"can catch this",
        }
        prov = dict(v.get("claim_provenance") or {})
        prov["perturbed_from"] = base["case_id"]
        prov["perturbation"] = f"event_shape:{kind}"
        v["claim_provenance"] = prov
        out.append(v)
    return out


def make_synthetic_cases(base: dict) -> list[dict]:
    out = []
    for kind, expected, reason, note in SYNTHETIC_SPECS:
        v = deepcopy(base)
        v["case_id"] = f"{base['case_id']}-SYN-{kind.upper()}"
        v["category"] = f"synthetic_{kind}"
        v["base_case_id"] = base["case_id"]
        v["synthetic"] = {"kind": kind, "base_case_id": base["case_id"],
                          "expected_reason": reason,
                          "note": "perturbed COPY; original snapshot untouched"}
        v["ground_truth"] = {
            "expected_status": expected, "label_source": "constructed",
            "reviewed": True,
            "note": f"{note}; expected reason {reason}",
            "expected_reason": reason,
        }
        prov = dict(v.get("claim_provenance") or {})
        prov["perturbed_from"] = base["case_id"]
        prov["perturbation"] = f"synthetic_second_source:{kind}"
        prov["verbatim_row_describes"] = "base claim, not this variant"
        v["claim_provenance"] = prov
        out.append(v)
    return out


def make_operational_case(base: dict) -> dict:
    """Same event, asked at the time it mattered.

    The default dataset asks "can we reconstruct this past event using today's
    full record". Production asks "could we have decided it around the ex-date".
    Those differ: a 10-Q filed six weeks later, or a dividend-history page
    captured today, are simply not available then.

    Deliberately NOT labelled for correctness. Whether verification was possible
    at that date is a feasibility question, not a right/wrong one, so these cases
    are reported separately and never enter the correctness denominators.
    """
    v = deepcopy(base)
    v["case_id"] = base["case_id"] + "-OPS"
    v["category"] = "operational"
    v["base_case_id"] = base["case_id"]
    v["as_of_date"] = base["fields"]["ex_date"]
    v["strict_temporal"] = True
    v["synthetic"] = {}
    v["ground_truth"] = {
        "expected_status": "VERIFIED", "label_source": "scenario_unlabelled",
        "reviewed": False, "truth_basis": "vendor_asserted_unconfirmed",
        "note": "as-of set to ex-date; undated web evidence cannot decide the case"}
    return v


def build(fetcher: Fetcher, as_of: str, out_path: Path,
          variants_for: list[str] | None = None) -> dict:
    cases: list[dict] = []
    log: list[dict] = []
    variants_for = variants_for or ["AAPL", "KO", "PEP"]

    for split, tickers in (("dev", DEV_TICKERS), ("holdout", HOLDOUT_TICKERS),
                           ("fresh", FRESH_TICKERS)):
        for t in tickers:
            claim, info = build_claim(fetcher, t, as_of)
            if claim is None:
                log.append({"ticker": t, "ok": False, "error": info.get("error")})
                continue
            c = claim_to_case(claim, split,
                              note="real public dividend claim; expected status pending review")
            cases.append(c)
            log.append({"ticker": t, "ok": True, "case_id": c["case_id"],
                        "rows": info.get("rows")})
            if t in variants_for:
                cases.extend(make_variants(c))

    # Non-payer: a fabricated claim for a company with no dividend history.
    np = Claim(case_id=f"{NON_PAYER}-{as_of}-NOPAYOUT", ticker=NON_PAYER,
               as_of_date=as_of, event_type="CASH_DISTRIBUTION",
               fields={"distribution_amount": Decimal("0.50"), "currency": "USD",
                       "ex_date": date.fromisoformat(as_of) - timedelta(days=14),
                       "record_date": date.fromisoformat(as_of) - timedelta(days=14),
                       "pay_date": date.fromisoformat(as_of) - timedelta(days=3)},
               source_url="constructed", source_type=SourceType.VENDOR,
               retrieved_at=now_iso())
    npc = claim_to_case(np, "dev", category="non_payer", expected="BLOCKED",
                        label_source="constructed",
                        note="company pays no dividend; absence of evidence must not become VERIFIED")
    cases.append(npc)

    # Attach constructed conflicts to an attested dev case and an attested
    # held-out case, so adjudication is exercised on unseen issuers too.
    for anchor in ("AAPL", "AVGO"):
        base = next((c for c in cases
                     if c["ticker"] == anchor and not c.get("base_case_id")), None)
        if base:
            cases.extend(make_synthetic_cases(base))
            cases.extend(make_shape_cases(base))

    # Operational twin for every real event, across all three splits.
    for c in [x for x in cases if x["category"] == "normal"]:
        cases.append(make_operational_case(c))

    out_path.parent.mkdir(parents=True, exist_ok=True)
    payload = {"as_of_date": as_of, "built_at": now_iso(), "cases": cases, "build_log": log}
    out_path.write_text(json.dumps(payload, indent=2, ensure_ascii=False))
    return payload


def load(path: Path) -> list[dict]:
    return json.loads(Path(path).read_text())["cases"]