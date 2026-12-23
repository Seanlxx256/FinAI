"""Reconnect pre-existing source extraction repairs to live original predictions.

No GT lookup, reference identifiers, answer URLs, network requests or model calls.
Only bodies already read by the original case and public within its cutoff.

The live path deliberately mirrors the old offline repair order where possible:
source documents are ranked like the historical normalization tools and each
extractor is applied once to the combined selected text (instead of once per
document, which let later documents overwrite a correct value).  The two
intentionally excluded historical behaviours are:
- authorization percentage as an actual buyback ratio;
- later-disclosure evidence used for an earlier announcement.
"""
from __future__ import annotations

import copy

from .research_resolution import pinned_text
from .ca_rights_reextract import apply_rights_reextract
from .ca_source_reextract import apply_source_reextract
from .ca_split_reextract import apply_split_reextract
from .ca_merger_reextract import apply_merger_reextract
from .ca_regular_cash_reextract import (
    apply_regular_cash_update,
    build_dis_second_installment,
    extract_dis_installments,
    extract_regular_cash_fields,
)
from .ca_prediction_repair import repair_prediction_evidence
from .ca_followup_reextract import apply_special_cash_exdate


def _source_score(url: str) -> int:
    """Same source ordering as the archived normalization tools."""
    lo = str(url or "").lower()
    score = 0
    if "ex" in lo.split("/")[-1].lower() or "exhibit" in lo:
        score += 3
    if "8k" in lo or "8-k" in lo:
        score += 2
    if any(x in lo for x in ("10-k", "10k", "s-1", "sx1", "s-3", "s3",
                             "earnings", "q4", "q3", "earn")):
        score -= 2
    return score


def _documents(case: dict, cache, start, cutoff) -> list[dict]:
    docs = []
    seen = set()
    start_day = str(start)[:10]
    cutoff_day = str(cutoff)[:10]
    for document in case.get("documents", []):
        public = document.get("publication_date")
        url = document.get("url")
        sha = document.get("sha256")
        if not public or not url or not sha:
            continue
        day = str(public)[:10]
        if not (start_day <= day <= cutoff_day):
            continue
        key = (url, sha)
        if key in seen:
            continue
        seen.add(key)
        try:
            text = pinned_text(cache, url, sha)
        except (OSError, ValueError, KeyError, TypeError):
            continue
        if not text:
            continue
        docs.append({**document, "publication_date": day, "text": text})
    return docs


def _ranked_text(docs: list[dict], limit: int = 3):
    ranked = sorted(docs, key=lambda d: _source_score(d.get("url", "")),
                    reverse=True)[:limit]
    return "\n".join(d.get("text") or "" for d in ranked), ranked


def _audit_entry(function: str, changed: list[str], docs: list[dict],
                 before: dict, after: dict) -> dict:
    return {
        "function": function,
        "fields": list(changed),
        "source_url": docs[0].get("url") if docs else None,
        "source_sha256": docs[0].get("sha256") if docs else None,
        "source_published_at": docs[0].get("publication_date") if docs else None,
        "source_urls": [d.get("url") for d in docs],
        "changes": {
            key: {"old": before.get(key), "new": after.get(key)}
            for key in sorted(set(before) | set(after))
            if before.get(key) != after.get(key)
        },
    }


def _apply_text(result: dict, docs: list[dict], function, limit: int,
                audit: list[dict]) -> dict:
    text, ranked = _ranked_text(docs, limit)
    if not text:
        return result
    before = copy.deepcopy(result.get("fields") or {})
    updated, changed = function(result, text)
    if changed:
        audit.append(_audit_entry(function.__name__, changed, ranked, before,
                                  updated.get("fields") or {}))
        return updated
    return result


def _apply_split(result: dict, docs: list[dict], cutoff: str,
                 audit: list[dict]) -> dict:
    text, ranked = _ranked_text(docs, 3)
    if not text:
        return result
    before = copy.deepcopy(result)
    updated, changed = apply_split_reextract(result, text)
    if not changed:
        return result
    before_fields = before.get("fields") or {}
    after_fields = updated.get("fields") or {}
    new_date = after_fields.get("ex_date")
    # A split effective before the announcement date cannot be the date this
    # announcement refers to (for example a prior-year split in an exhibit).
    if ("ex_date" in changed and new_date
            and str(new_date)[:10] < str(cutoff)[:10]):
        for key in ("ex_date",):
            if key in before_fields:
                updated.setdefault("fields", {})[key] = before_fields[key]
            else:
                (updated.get("fields") or {}).pop(key, None)
            for section in ("field_status", "field_basis", "quotes"):
                source = before.get(section) or {}
                target = updated.get(section) or {}
                if key in source:
                    target[key] = source[key]
                else:
                    target.pop(key, None)
        changed = [key for key in changed if key != "ex_date"]
        meta = updated.get("split_reextract")
        if isinstance(meta, dict):
            meta = dict(meta)
            meta["fields"] = [key for key in meta.get("fields", []) if key != "ex_date"]
            if meta["fields"]:
                updated["split_reextract"] = meta
            else:
                updated.pop("split_reextract", None)
        if not changed:
            return result
    audit.append(_audit_entry("apply_split_reextract", changed, ranked,
                              before_fields, updated.get("fields") or {}))
    return updated


def _record(document: dict, case: dict, prediction: dict, cutoff: str) -> dict:
    fields = prediction.get("fields") or {}
    issuer = fields.get("issuer_identity") or {}
    return {
        "ticker": (case.get("ticker") or issuer.get("ticker") or ""),
        "announcement_date": str(cutoff)[:10],
        "cik": issuer.get("cik") or "",
        "issuer_name": issuer.get("name") or "",
        "source_url": document.get("url") or "",
        "source_title": document.get("title") or "",
        "published": document.get("publication_date"),
        "sha256": document.get("sha256") or "",
        "text": document.get("text") or "",
        "retrieved_via": "runtime case document",
    }


def _installment_fields(result: dict, installment: dict, document: dict,
                        cutoff: str, case: dict) -> tuple[dict, list[str]]:
    out = copy.deepcopy(result)
    before = copy.deepcopy(out.get("fields") or {})
    fields = dict(out.get("fields") or {})
    statuses = dict(out.get("field_status") or {})
    basis = dict(out.get("field_basis") or {})
    quotes = dict(out.get("quotes") or {})
    for key in ("amount_per_share", "record_date", "payment_date"):
        if installment.get(key) is not None:
            fields[key] = installment[key]
            statuses[key] = "PRESENT"
            basis[key] = "explicit"
            quotes[key] = installment.get("quote") or ""
    if installment.get("payment_date") is not None:
        fields["pay_date"] = installment["payment_date"]
        statuses["pay_date"] = "PRESENT"
        basis["pay_date"] = "explicit"
        quotes["pay_date"] = installment.get("quote") or ""
    if installment.get("ex_date") is not None:
        fields["ex_date"] = installment["ex_date"]
        statuses["ex_date"] = "DERIVED"
        basis["ex_date"] = "t_plus_1_derived"
        quotes["ex_date"] = installment.get("quote") or ""
    out["fields"] = fields
    out["field_status"] = statuses
    out["field_basis"] = basis
    out["quotes"] = quotes
    src = {
        "url": document.get("url") or "",
        "form": "REGULATOR" if "sec.gov" in str(document.get("url") or "") else "ISSUER_IR",
        "filed": document.get("publication_date") or str(cutoff)[:10],
        "title": document.get("title") or "",
    }
    if document.get("sha256"):
        src["sha256"] = document["sha256"]
    sources = list(out.get("sources") or [])
    if src["url"] and not any(s.get("url") == src["url"] for s in sources):
        sources.append(src)
    out["sources"] = sources
    out["regular_cash_reextract"] = {
        "version": "regular-cash-installments-runtime-v1",
        "fields": [key for key in ("amount_per_share", "record_date",
                                   "payment_date", "ex_date")
                   if fields.get(key) != before.get(key)],
        "source_url": document.get("url") or "",
        "source_sha256": document.get("sha256") or "",
    }
    changed = [key for key in ("amount_per_share", "record_date",
                               "payment_date", "pay_date", "ex_date")
               if fields.get(key) != before.get(key)]
    return out, changed


def _regular_cash_repair(result: dict, docs: list[dict], case: dict,
                         cutoff: str, audit: list[dict],
                         extras: list[dict]) -> dict:
    ranked = sorted(docs, key=lambda d: _source_score(d.get("url", "")),
                    reverse=True)
    if not ranked:
        return result
    # Two-installment announcement: the existing prediction must describe the
    # first installment, not the combined total. Keep the second installment as
    # a separate event prediction (the same shape the old archive produced).
    for document in ranked:
        installments = extract_dis_installments(document.get("text") or "")
        if len(installments) != 2:
            continue
        if result.get("installment") == 2:
            return result
        before = copy.deepcopy(result.get("fields") or {})
        first, changed = _installment_fields(result, installments[0], document,
                                             cutoff, case)
        record = _record(document, case, first, cutoff)
        if changed:
            audit.append(_audit_entry("apply_regular_cash_installments", changed,
                                      [document], before, first.get("fields") or {}))
        extras.append(build_dis_second_installment(first, installments[1], record))
        audit.append(_audit_entry(
            "build_dis_second_installment", ["installment", "record_date",
                                             "payment_date", "ex_date"],
            [document], before, (extras[-1].get("fields") or {})))
        return first
    # Ordinary regular-cash declaration: update from the highest-ranked
    # same-day declaration that contains a usable amount and date. Dates must
    # fall on/after the task date so historical dividend tables cannot win.
    for document in ranked:
        extracted, _quotes, _basis, _status = extract_regular_cash_fields(
            document.get("text") or "")
        amount = extracted.get("amount_per_share")
        record_date = extracted.get("record_date")
        payment_date = extracted.get("payment_date")
        if not amount or not (record_date or payment_date):
            continue
        dates = [str(d)[:10] for d in (record_date, payment_date) if d]
        if any(date < str(cutoff)[:10] for date in dates):
            continue
        if record_date and payment_date and payment_date < record_date:
            continue
        record = _record(document, case, result, cutoff)
        before = copy.deepcopy(result.get("fields") or {})
        updated, changed = apply_regular_cash_update(result, record)
        if changed:
            updated["regular_cash_reextract"] = {
                "version": "regular-cash-runtime-v1",
                "fields": list(changed),
                "source_url": document.get("url") or "",
                "source_sha256": document.get("sha256") or "",
            }
            audit.append(_audit_entry("apply_regular_cash_update", changed,
                                      [document], before,
                                      updated.get("fields") or {}))
            result = updated
        break
    return result


def _repair(prediction: dict, case: dict, cache, *, start, cutoff):
    if prediction is None:
        return None, [], []
    action = str(prediction.get("action_type") or "").upper()
    result = copy.deepcopy(prediction)
    audit: list[dict] = []
    extras: list[dict] = []
    docs = _documents(case, cache, start, cutoff)
    if action == "RIGHTS_ISSUE":
        result = _apply_text(result, docs, apply_rights_reextract, 3, audit)
    elif action == "STOCK_SPLIT_REVERSE":
        result = _apply_split(result, docs, str(cutoff)[:10], audit)
    elif action == "MERGER_AND_ACQUISITION":
        result = _apply_text(result, docs, apply_merger_reextract, 3, audit)
    elif action == "SPECIAL_CASH_DIVIDEND":
        result = _apply_text(result, docs, apply_source_reextract, 3, audit)
        result = _apply_text(result, docs, apply_special_cash_exdate, 3, audit)
    elif action == "STOCK_OR_BONUS_DIVIDEND":
        result = _apply_text(result, docs, apply_source_reextract, 3, audit)
    elif action == "DEMERGER_OR_SPIN_OFF":
        result = _apply_text(result, docs, apply_source_reextract, 3, audit)
    elif action == "REGULAR_CASH_DIVIDEND":
        result = _regular_cash_repair(result, docs, case, cutoff, audit, extras)
        result = _apply_text(result, docs, apply_source_reextract, 2, audit)
    # BUYBACK_OR_TENDER: authorization percentages are not actual repurchase
    # ratios under the current contract, so this old repair is not imported.
    # RETURN_OF_CAPITAL has no deterministic source extractor.
    before = copy.deepcopy(result.get("fields") or {})
    repaired = repair_prediction_evidence(result)
    if repaired is not result:
        audit.append(_audit_entry("repair_prediction_evidence",
                                  ["cash_term", "option_election", "cash_ccy"],
                                  _ranked_text(docs, 3)[1], before,
                                  repaired.get("fields") or {}))
        result = repaired
    return result, audit, extras


def repair_from_case(prediction, case, cache, *, start, cutoff):
    """Return one repaired prediction and its audit trail.

    Kept for existing callers/tests.  Use ``repair_predictions_from_case`` when
    a same-announcement two-installment event must also expose its second
    prediction.
    """
    result, audit, _extras = _repair(prediction, case, cache,
                                     start=start, cutoff=cutoff)
    return result, audit


def repair_predictions_from_case(prediction, case, cache, *, start, cutoff):
    """Return ``(predictions, audit)``, including a second DIS installment."""
    result, audit, extras = _repair(prediction, case, cache,
                                   start=start, cutoff=cutoff)
    if result is None:
        return [], audit
    return [result, *extras], audit
