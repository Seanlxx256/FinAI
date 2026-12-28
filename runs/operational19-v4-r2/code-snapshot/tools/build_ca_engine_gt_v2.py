"""Build and freeze the US-only engine ground truth from the frozen v1 GT.

The v1 event references are preserved.  Engine fields are projected from v1
values where possible; ex_date for ordinary US dividends may be derived from
the record date using the explicit T+1 rule in d2d.contract.  Fields not
present in the first-announcement reference are marked as not disclosed; no
GT_GAP status is written to the frozen dataset.
"""
from __future__ import annotations

import hashlib
import json
import sys
from datetime import date, datetime
from pathlib import Path
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from d2d.ca_engine_spec import ENGINE_REQUIRED_FIELDS, engine_type  # noqa: E402
from d2d.contract import derive_ex_date  # noqa: E402

V1_PATH = ROOT / "data" / "ca-all-groundtruth-20261215.json"
V2_PATH = ROOT / "data" / "ca-engine-groundtruth-v2.json"
V2_SHA_PATH = ROOT / "data" / "ca-engine-groundtruth-v2.sha256"

ALLOWED_STATUSES = {
    "PRESENT",
    "NOT_DISCLOSED_AT_ANNOUNCEMENT",
    "DERIVED",
    "NOT_APPLICABLE",
}
STOCK_CONSIDERATION = {"stock", "cash_and_stock", "stock_or_cash"}
CASH_CONSIDERATION = {"cash", "cash_and_stock", "stock_or_cash", "cash_and_earnout", "cash_and_cvr"}
_IDENTITIES = json.loads(
    (ROOT / "data" / "security_master" / "us-identities.json").read_text(encoding="utf-8")
).get("symbols", {})


def load_v1():
    return json.loads(V1_PATH.read_text(encoding="utf-8"))


def _iso(value):
    if isinstance(value, (date, datetime)):
        return value.isoformat()
    return value


def _source(ref):
    source = ref.get("source") or {}
    return {
        "url": source.get("url"),
        "form": source.get("form"),
        "accession": source.get("accession"),
        "source_type": source.get("source_type"),
        "source_tier": source.get("source_tier"),
    }


def _source_date(ref):
    return ref.get("issuer_release_date") or ref.get("sec_filing_date") or ref.get("announcement_date")


def _evidence(ref, *names):
    wanted = set(names)
    return [
        {k: item[k] for k in ("field", "value", "quote", "source_url") if k in item}
        for item in (ref.get("evidence") or [])
        if item.get("field") in wanted
    ]


def _issuer_identity(ref):
    ticker = (ref.get("ticker") or "").upper()
    cik = ref.get("cik") or _IDENTITIES.get(ticker)
    if isinstance(cik, int):
        cik = f"{cik:010d}"
    return {
        "ticker": ref.get("ticker"),
        "name": ref.get("company"),
        "cik": cik,
    }


def field(value, status, ref, *, basis=None, evidence_fields=(), note=None):
    if status not in ALLOWED_STATUSES:
        raise ValueError(f"disallowed status {status!r}")
    item = {
        "value": value,
        "status": status,
        "source_url": (ref.get("source") or {}).get("url"),
        "source_date": _source_date(ref),
        "source_basis": "v1_reference_projection",
    }
    if evidence_fields:
        item["evidence"] = _evidence(ref, *evidence_fields)
    if basis:
        item["derivation_basis"] = basis
    if note:
        item["note"] = note
    return item


def explicit_ex(ref, value, evidence_fields):
    if value not in (None, ""):
        return field(value, "PRESENT", ref, evidence_fields=evidence_fields)
    return None


def dividend_fields(ref):
    values = ref.get("required_fields") or {}
    out = {}
    out["amount_per_share"] = field(
        values.get("amount_per_share"),
        "PRESENT" if values.get("amount_per_share") not in (None, "") else "NOT_DISCLOSED_AT_ANNOUNCEMENT",
        ref,
        evidence_fields=("amount_per_share",),
    )
    out["currency"] = field(
        values.get("currency"),
        "PRESENT" if values.get("currency") not in (None, "") else "NOT_DISCLOSED_AT_ANNOUNCEMENT",
        ref,
        evidence_fields=("currency",),
    )
    explicit = explicit_ex(ref, values.get("ex_date"), ("ex_date",))
    if explicit:
        out["ex_date"] = explicit
    else:
        derived, basis = (None, None)
        rec = values.get("record_date")
        if rec and ref.get("action_type") == "REGULAR_CASH_DIVIDEND":
            derived, basis = derive_ex_date(date.fromisoformat(rec), ())
        if derived:
            out["ex_date"] = field(
                derived.isoformat(), "DERIVED", ref, basis=basis,
                evidence_fields=("record_date",),
            )
        else:
            out["ex_date"] = field(
                None, "NOT_DISCLOSED_AT_ANNOUNCEMENT", ref,
                evidence_fields=("record_date", "payment_date"),
            )
    out["issuer_identity"] = field(
        _issuer_identity(ref),
        "PRESENT",
        ref,
    )
    return out


def stock_split_fields(ref):
    values = ref.get("required_fields") or {}
    ratio = values.get("split_ratio")
    if ref.get("action_type") == "STOCK_OR_BONUS_DIVIDEND":
        ratio = values.get("ratio")
    direction = values.get("direction")
    if direction in (None, "") and ref.get("action_type") == "STOCK_OR_BONUS_DIVIDEND":
        direction = "bonus"
    ex = values.get("market_effective_date") or values.get("effective_date") or values.get("distribution_date")
    return {
        "split_ratio": field(ratio, "PRESENT" if ratio not in (None, "") else "NOT_DISCLOSED_AT_ANNOUNCEMENT", ref,
                             evidence_fields=("split_ratio", "ratio")),
        "split_direction": field(direction, "PRESENT" if direction not in (None, "") else "NOT_DISCLOSED_AT_ANNOUNCEMENT",
                                  ref, evidence_fields=("direction",),
                                  basis="mapped from v1 action type" if direction == "bonus" else None),
        "ex_date": field(ex, "PRESENT" if ex not in (None, "") else "NOT_DISCLOSED_AT_ANNOUNCEMENT", ref,
                         evidence_fields=("market_effective_date", "effective_date", "distribution_date")),
        "issuer_identity": field(_issuer_identity(ref), "PRESENT", ref),
    }


def spin_fields(ref):
    values = ref.get("required_fields") or {}
    out = {
        "stock_rate": field(
            values.get("distribution_ratio"),
            "PRESENT" if values.get("distribution_ratio") not in (None, "") else "NOT_DISCLOSED_AT_ANNOUNCEMENT",
            ref, evidence_fields=("distribution_ratio",),
        ),
        "child_ticker": field(None, "NOT_DISCLOSED_AT_ANNOUNCEMENT", ref),
        "child_ccy": field(None, "NOT_DISCLOSED_AT_ANNOUNCEMENT", ref),
        "child_issuance": field(None, "NOT_DISCLOSED_AT_ANNOUNCEMENT", ref),
        "ex_date": field(
            values.get("distribution_date"),
            "PRESENT" if values.get("distribution_date") not in (None, "") else "NOT_DISCLOSED_AT_ANNOUNCEMENT",
            ref, evidence_fields=("distribution_date",),
        ),
        "parent_identity": field(_issuer_identity(ref), "PRESENT", ref),
    }
    return out


def rights_fields(ref):
    values = ref.get("required_fields") or {}
    return {
        "subscription_price": field(
            values.get("subscription_price"),
            "PRESENT" if values.get("subscription_price") not in (None, "") else "NOT_DISCLOSED_AT_ANNOUNCEMENT",
            ref, evidence_fields=("subscription_price",),
        ),
        "subscription_ratio": field(
            values.get("subscription_ratio"),
            "PRESENT" if values.get("subscription_ratio") not in (None, "") else "NOT_DISCLOSED_AT_ANNOUNCEMENT",
            ref, evidence_fields=("subscription_ratio",),
        ),
        "currency": field(
            values.get("currency"),
            "PRESENT" if values.get("currency") not in (None, "") else "NOT_DISCLOSED_AT_ANNOUNCEMENT",
            ref, evidence_fields=("currency",),
        ),
        "ex_date": explicit_ex(ref, values.get("ex_date"), ("ex_date",)) or field(
            None, "NOT_DISCLOSED_AT_ANNOUNCEMENT", ref, evidence_fields=("record_date",),
        ),
        "issuer_identity": field(_issuer_identity(ref), "PRESENT", ref),
    }


def merger_fields(ref):
    values = ref.get("required_fields") or {}
    ctype = values.get("consideration_type")
    has_cash = ctype in CASH_CONSIDERATION
    has_stock = ctype in STOCK_CONSIDERATION
    cash = values.get("cash_per_share")
    exchange = values.get("exchange_ratio")
    currency = values.get("currency")
    event_dates = {"announcement_date": ref.get("announcement_date")}
    if values.get("completion_date"):
        event_dates["completion_date"] = values["completion_date"]
    if values.get("election_deadline"):
        event_dates["election_deadline"] = values["election_deadline"]
    out = {
        "target_identity": field(values.get("target"), "PRESENT" if values.get("target") else "NOT_DISCLOSED_AT_ANNOUNCEMENT", ref),
        "acquirer_identity": field(values.get("acquirer"), "PRESENT" if values.get("acquirer") else "NOT_DISCLOSED_AT_ANNOUNCEMENT", ref),
        "option_election": (
            field({"election_type": "stock_or_cash"}, "PRESENT", ref,
                  evidence_fields=("consideration_type",))
            if ctype == "stock_or_cash"
            else field(None, "NOT_APPLICABLE", ref,
                       note="fixed consideration; no holder election in v1 record")
        ),
        "cash_term": (
            field(cash, "PRESENT" if cash not in (None, "") else "NOT_DISCLOSED_AT_ANNOUNCEMENT", ref,
                  evidence_fields=("cash_per_share",))
            if has_cash else field(None, "NOT_APPLICABLE", ref)
        ),
        "cash_ccy": (
            field(currency, "PRESENT" if currency else "NOT_DISCLOSED_AT_ANNOUNCEMENT", ref,
                  evidence_fields=("currency",))
            if has_cash else field(None, "NOT_APPLICABLE", ref)
        ),
        "stock_term": (
            field(exchange, "PRESENT" if exchange not in (None, "") else "NOT_DISCLOSED_AT_ANNOUNCEMENT", ref,
                  evidence_fields=("exchange_ratio",))
            if has_stock else field(None, "NOT_APPLICABLE", ref)
        ),
        "event_dates": field(event_dates, "PRESENT", ref,
                             note="announcement_date from reference; completion/election dates only when present"),
        "receiving_security": (
            field(values.get("acquirer"), "PRESENT" if values.get("acquirer") else "NOT_DISCLOSED_AT_ANNOUNCEMENT", ref,
                  note="mapped from acquirer identity; security class not separately encoded in v1")
            if has_stock else field(None, "NOT_APPLICABLE", ref)
        ),
        "receiving_currency": (
            field(currency, "PRESENT" if currency else "NOT_DISCLOSED_AT_ANNOUNCEMENT", ref)
            if has_stock else field(None, "NOT_APPLICABLE", ref)
        ),
    }
    return out


def buyback_fields(ref):
    values = ref.get("required_fields") or {}
    event_date = ref.get("announcement_date")
    if ref.get("subtype") == "authorization_or_program":
        event_date = ref.get("announcement_date")
    return {
        "buyback_price": field(None, "NOT_DISCLOSED_AT_ANNOUNCEMENT", ref),
        "buyback_ratio": field(None, "NOT_DISCLOSED_AT_ANNOUNCEMENT", ref),
        "event_date": field(event_date, "PRESENT", ref),
    }


def roc_fields(ref):
    values = ref.get("required_fields") or {}
    return {
        "amount_per_share": field(
            values.get("amount_per_share"),
            "PRESENT" if values.get("amount_per_share") not in (None, "") else "NOT_DISCLOSED_AT_ANNOUNCEMENT",
            ref, evidence_fields=("amount_per_share",),
        ),
        "currency": field(
            values.get("currency"),
            "PRESENT" if values.get("currency") not in (None, "") else "NOT_DISCLOSED_AT_ANNOUNCEMENT",
            ref, evidence_fields=("currency",),
        ),
        "ex_date": explicit_ex(ref, values.get("ex_date"), ("ex_date",)) or field(
            None, "NOT_DISCLOSED_AT_ANNOUNCEMENT", ref,
            note="tax-character notice cohort; no new distribution ex-date in v1",
        ),
        "official_capital_return_classification": field(
            values.get("distribution_nature"),
            "PRESENT" if values.get("distribution_nature") else "NOT_DISCLOSED_AT_ANNOUNCEMENT",
            ref, evidence_fields=("distribution_nature",),
        ),
        "issuer_identity": field(_issuer_identity(ref), "PRESENT", ref),
    }


def fields_for(ref):
    action = ref["action_type"]
    if action in {"REGULAR_CASH_DIVIDEND", "SPECIAL_CASH_DIVIDEND"}:
        return dividend_fields(ref)
    if action in {"STOCK_SPLIT_REVERSE", "STOCK_OR_BONUS_DIVIDEND"}:
        return stock_split_fields(ref)
    if action == "DEMERGER_OR_SPIN_OFF":
        return spin_fields(ref)
    if action == "RIGHTS_ISSUE":
        return rights_fields(ref)
    if action == "MERGER_AND_ACQUISITION":
        return merger_fields(ref)
    if action == "BUYBACK_OR_TENDER":
        return buyback_fields(ref)
    if action == "RETURN_OF_CAPITAL":
        return roc_fields(ref)
    return {}


def build():
    v1 = load_v1()
    refs = v1["references"]
    v1_sha = v1.get("content_sha256") or hashlib.sha256(V1_PATH.read_bytes()).hexdigest()
    out_refs = []
    status_counts = {}
    type_counts = {}
    for ref in refs:
        action = ref["action_type"]
        engine_fields = fields_for(ref)
        required = [name for name in ENGINE_REQUIRED_FIELDS.get(action, ())]
        missing_required = [name for name in required if name not in engine_fields]
        if missing_required:
            raise ValueError(f"builder did not populate {action} {ref.get('reference_id')}: {missing_required}")
        if any(item["status"] == "GT_GAP" for item in engine_fields.values()):
            raise ValueError("GT_GAP is not allowed in frozen v2")
        for item in engine_fields.values():
            status_counts[item["status"]] = status_counts.get(item["status"], 0) + 1
        type_counts[action] = type_counts.get(action, 0) + 1
        out_refs.append({
            "reference_id": ref.get("reference_id"),
            "source_reference_id": ref.get("reference_id"),
            "event_id": ref.get("event_id"),
            "ticker": ref.get("ticker"),
            "company": ref.get("company"),
            "cik": ref.get("cik"),
            "announcement_date": ref.get("announcement_date"),
            "announcement_date_basis": ref.get("announcement_date_basis"),
            "action_type": action,
            "engine_action_type": engine_type(action),
            "subtype": ref.get("subtype"),
            "market": "US",
            "engine_applicable": bool(ENGINE_REQUIRED_FIELDS.get(action)),
            "engine_required_fields": list(ENGINE_REQUIRED_FIELDS.get(action, ())),
            "engine_fields": engine_fields,
            "archive_fields": ref.get("required_fields") or {},
            "archive_field_status": ref.get("field_status") or {},
            "missing_required_fields": missing_required,
            "evidence": ref.get("evidence") or [],
            "source": _source(ref),
            "source_policy": ref.get("source_policy"),
            "v1_groundtruth_status": ref.get("groundtruth_status"),
            "v1_event_id": ref.get("event_id"),
        })
    dataset = {
        "schema_version": "ca-engine-groundtruth-2",
        "dataset_status": "frozen",
        "scope": "US-only",
        "franking": "NOT_APPLICABLE for US; excluded from required fields",
        "source_dataset": str(V1_PATH.relative_to(ROOT)).replace("\\", "/"),
        "source_dataset_sha256": v1_sha,
        "source_reference_count": len(refs),
        "reference_count": len(out_refs),
        "type_counts": dict(sorted(type_counts.items())),
        "field_status_counts": dict(sorted(status_counts.items())),
        "status_enum": sorted(ALLOWED_STATUSES),
        "gt_gap_status_allowed": False,
        "frozen_at": datetime.now(ZoneInfo("Asia/Shanghai")).isoformat(),
        "references": out_refs,
    }
    content_sha = hashlib.sha256(
        json.dumps(out_refs, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")
    ).hexdigest()
    dataset["content_sha256"] = content_sha
    text = json.dumps(dataset, ensure_ascii=False, indent=2) + "\n"
    V2_PATH.write_text(text, encoding="utf-8")
    V2_SHA_PATH.write_text(f"{content_sha}  {V2_PATH.name}\n", encoding="utf-8")
    return dataset, content_sha


if __name__ == "__main__":
    dataset, sha = build()
    print(json.dumps({
        "references": dataset["reference_count"],
        "source_sha256": dataset["source_dataset_sha256"],
        "v2_sha256": sha,
        "type_counts": dataset["type_counts"],
        "field_status_counts": dataset["field_status_counts"],
    }, ensure_ascii=False, indent=2))
