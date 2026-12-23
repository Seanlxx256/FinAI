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
import re
from decimal import Decimal

from .research_resolution import pinned_text
from .ca_rights_reextract import apply_rights_reextract
from .ca_source_reextract import apply_source_reextract
from .ca_split_reextract import apply_split_reextract
from .ca_merger_reextract import apply_merger_reextract
from .ca_regular_cash_reextract import (
    apply_regular_cash_update,
    build_missed_prediction,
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


def merged_case_documents(case: dict, captured_docs: list[dict]) -> list[dict]:
    """Use every document actually captured for this task, not only the subset
    retained by one family's case row.

    A case row can omit an exhibit (for example an earnings release that holds
    the dividend declaration) while the original capture still has its URL,
    digest and filing date.  Repairs operate only on already-read, date-checked
    pinned sources, so including those documents cannot add a network request
    or future evidence.  The caller still applies the same start/cutoff gate.
    """
    documents: dict[tuple[str, str], dict] = {}
    for document in [*(captured_docs or []), *(case.get("documents") or [])]:
        url = document.get("url")
        sha = document.get("sha256")
        published = document.get("publication_date") or document.get("filed")
        if not url or not sha or not published:
            continue
        key = (str(url), str(sha))
        documents[key] = {**document, "publication_date": str(published)[:10]}
    return list(documents.values())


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


def _recover_regular_cash(case: dict, docs: list[dict], cutoff: str):
    """Reuse the historical recovery on an already-read current declaration.

    No event is manufactured from a failed request, an old dividend table,
    a standalone special dividend, or an answer/evidence file.
    """
    if case.get("action_type") != "REGULAR_CASH_DIVIDEND":
        return None, []
    for document in sorted(docs, key=lambda d: _source_score(d["url"]), reverse=True):
        text = document.get("text") or ""
        if not re.search(r"\b(?:regular|quarterly|annual)\s+(?:cash\s+)?(?:common\s+stock\s+)?dividend", text, re.I):
            continue
        # Avoid mixing a special and a regular dividend in this fallback.
        if re.search(r"\bspecial\s+(?:cash\s+)?dividend", text, re.I):
            continue
        ext, _, _, _ = extract_regular_cash_fields(text)
        dates = [str(ext[k])[:10] for k in ("record_date", "payment_date") if ext.get(k)]
        if not ext.get("amount_per_share") or not ext.get("record_date") or not ext.get("payment_date"):
            continue
        if any(d < cutoff for d in dates) or ext["payment_date"] < ext["record_date"]:
            continue
        ticker = case.get("ticker") or (case.get("issuer_identity") or {}).get("ticker")
        if not ticker:
            continue
        record = _record(document, {**case, "ticker": ticker}, {}, cutoff)
        result = build_missed_prediction(record)
        # The old helper labelled its offline evidence file; runtime provenance
        # must refer to the actual pinned document, never that historical file.
        result["regular_cash_recovery"] = {
            "version": "regular-cash-runtime-recovery-v1",
            "source_url": document["url"], "source_sha256": document["sha256"],
        }
        return result, [_audit_entry("build_missed_prediction", list(ext),
                                     [document], {}, result["fields"])]
    return None, []


def _repair_buyback_execution(result: dict, docs: list[dict], audit: list[dict]):
    """Extract executed common-share repurchases; never authorization limits."""
    # A new authorization can recap an old program's executed purchases.
    # Without an execution-stage event, those figures cannot fill this event.
    stage = str((result.get("fields") or {}).get("event_stage") or "").lower()
    if stage not in {"execution", "executed", "completed", "completion", "settlement"}:
        return result
    for document in sorted(docs, key=lambda d: _source_score(d["url"]), reverse=True):
        text = document.get("text") or ""
        # The execution noun, quantity, average price and per-share unit must
        # appear together. A purchase authorization or bond price cannot match.
        price = re.search(
            r"(?:repurchase\s+of|repurchased)\s+[\d,.]+(?:\s+million)?\s+common\s+shares"
            r"\s+at\s+an?\s+average\s+price\s+of\s+(?:approximately\s+)?"
            r"\$([\d,]+(?:\.\d+)?)\s+per\s+share", text, re.I)
        # A binding, individually priced share purchase is an execution-stage
        # event too. Its contractual unit price is not an authorization cap.
        if price is None and re.search(r"(?:Stock|Share) (?:Re)?[Pp]urchase Agreement", text, re.I):
            price = re.search(
                r"repurchase\s+from\s+[^.]{0,180}?"
                r"[\d,]+\s+shares\s+of\s+(?:its\s+)?common\s+stock"
                r"[^.]{0,80}?at\s+a\s+price\s+of\s+"
                r"\$([\d,]+(?:\.\d+)?)\s+per\s+share", text, re.I)
        if price is None:
            # A quarterly issuer-purchases table may explicitly report its
            # total-row weighted average; never substitute a monthly row.
            header = re.search(r"Total Number of Shares Purchased\s+Average Price Paid per Share", text, re.I)
            if header:
                table = text[header.end():header.end()+1800]
                total = re.search(r"\bTotal\s+[\d,]+\s+\$\s*([\d,]+(?:\.\d+)?)\s+[\d,]+", table, re.I)
                if total:
                    # Match on the original source so the quote remains verbatim.
                    price = total
        ratio = re.search(
            r"(?:we\s+have|has|have)\s+repurchased\s+(\d+(?:\.\d+)?)%"
            r"\s+of\s+(?:our|its|the\s+company[’']s)\s+(?:common\s+)?shares\s+outstanding", text, re.I)
        out = copy.deepcopy(result)
        before = copy.deepcopy(out.get("fields") or {})
        fields = out.setdefault("fields", {})
        changes = []
        for key, match, value in (
            ("buyback_price", price, f"${price.group(1)} per share" if price else None),
            ("buyback_ratio", ratio, str(Decimal(ratio.group(1)) / 100) if ratio else None),
        ):
            current = fields.get(key)
            if not match or (current not in (None, "") and not (
                key == "buyback_ratio" and str(current).strip() == ratio.group(1) + "%")):
                continue
            fields[key] = value
            out.setdefault("field_status", {})[key] = "PRESENT"
            out.setdefault("field_basis", {})[key] = "explicit"
            out.setdefault("quotes", {})[key] = match.group(0)
            changes.append(key)
        if changes:
            audit.append(_audit_entry("buyback_execution_reextract", changes,
                                      [document], before, fields))
            result = out
    return result


def _repair(prediction: dict, case: dict, cache, *, start, cutoff):
    if prediction is None:
        docs = _documents(case, cache, start, cutoff)
        result, audit = _recover_regular_cash(case, docs, str(cutoff)[:10])
        return result, audit, []
    action = str(prediction.get("action_type") or "").upper()
    result = copy.deepcopy(prediction)
    audit: list[dict] = []
    extras: list[dict] = []
    docs = _documents(case, cache, start, cutoff)
    if action == "RIGHTS_ISSUE":
        result = _apply_text(result, docs, apply_rights_reextract, 3, audit)
    elif action == "STOCK_SPLIT_REVERSE":
        result = _apply_split(result, docs, str(cutoff)[:10], audit)
        # A reverse split and a spin-off can be announced in the same release.
        # The primary router may select only the split; recover the separately
        # named child only when the source explicitly gives its ticker.
        from .ca_followup_reextract import build_coannounced_spinoff_prediction
        for document in docs:
            sources = [{
                "url": d.get("url"), "sha256": d.get("sha256"),
                "form": d.get("form"),
                "filed": d.get("publication_date") or d.get("filed"),
            } for d in docs]
            spinoff = build_coannounced_spinoff_prediction(
                result, document.get("text") or "", sources=sources,
            )
            if spinoff:
                extras.append(spinoff)
                audit.append({
                    "function": "coannounced_spinoff_recovery",
                    "fields": ["child_ticker", "parent_identity"],
                    "source_url": document.get("url"),
                    "source_sha256": document.get("sha256"),
                    "source_published_at": document.get("publication_date"),
                    "changes": {"child_ticker": {"old": None, "new": spinoff["fields"].get("child_ticker")}},
                })
                break
    elif action == "MERGER_AND_ACQUISITION":
        result = _apply_text(result, docs, apply_merger_reextract, 3, audit)
        from .ca_merger_context_reextract import repair_merger_context
        result, merger_audit = repair_merger_context(result, docs, cutoff)
        audit.extend(merger_audit)
    elif action == "SPECIAL_CASH_DIVIDEND":
        result = _apply_text(result, docs, apply_source_reextract, 3, audit)
        result = _apply_text(result, docs, apply_special_cash_exdate, 3, audit)
    elif action == "STOCK_OR_BONUS_DIVIDEND":
        result = _apply_text(result, docs, apply_source_reextract, 3, audit)
    elif action == "DEMERGER_OR_SPIN_OFF":
        # The ex-distribution trading-details exhibit can sit behind the core
        # 8-K and two other exhibits; inspect five pinned documents so the
        # explicit exchange date is not excluded by the normal 3-document cap.
        result = _apply_text(result, docs, apply_source_reextract, 5, audit)
    elif action == "REGULAR_CASH_DIVIDEND":
        result = _regular_cash_repair(result, docs, case, cutoff, audit, extras)
        result = _apply_text(result, docs, apply_source_reextract, 2, audit)
        # An earnings release / 10-Q can carry an executed share repurchase
        # alongside the regular dividend.  The primary router may select only
        # the dividend, so recover a separate execution-stage BUYBACK event
        # only when the source reports an actual average execution price.
        # Authorization limits without an executed price are not events.
        source_fields = result.get("fields") or {}
        seed = {
            "action_type": "BUYBACK_OR_TENDER",
            "fields": {
                "event_stage": "execution",
                "event_date": str(cutoff)[:10],
                "currency": source_fields.get("currency") or "USD",
                **({
                    "issuer_identity": source_fields.get("issuer_identity")
                } if source_fields.get("issuer_identity") else {}),
            },
            "field_status": {
                "event_stage": "PRESENT",
                "event_date": "PRESENT",
                "currency": "DERIVED",
                **({
                    "issuer_identity": "PRESENT"
                } if source_fields.get("issuer_identity") else {}),
            },
            "field_basis": {
                "event_stage": "explicit",
                "event_date": "context_derived",
                "currency": "symbol_derived",
            },
            "quotes": {},
            "sources": list(result.get("sources") or []),
            "origin": "buyback_execution_recovery",
            "case_state": "human_review_required",
        }
        recovered = _repair_buyback_execution(seed, docs, audit)
        if (recovered.get("fields") or {}).get("buyback_price"):
            extras.append(recovered)
    elif action == "BUYBACK_OR_TENDER":
        result = _repair_buyback_execution(result, docs, audit)
        from .ca_buyback_periods import execution_period_predictions,clear_unbound_aggregate
        periods, period_audit = execution_period_predictions(result,docs,cutoff)
        result, aggregate_audit = clear_unbound_aggregate(result,docs,periods)
        audit.extend(aggregate_audit)
        extras.extend(periods)
        audit.extend(period_audit)
    elif action in {"DELISTING", "TRADING_SUSPENSION"}:
        from .ca_operational_reextract import repair_operational
        result, operational_audit = repair_operational(result, docs, cutoff=cutoff)
        audit.extend(operational_audit)
    # The historical authorization-percentage extractor remains excluded.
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
