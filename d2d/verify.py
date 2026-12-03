"""Four-layer verification engine.

Layer 1  Identity          - is this the right security and the right event?
Layer 2  Field             - does evidence support each required field?
Layer 3  Temporal/semantic - date roles, as-of cutoff, event finality
Layer 4  Cross-source      - do authoritative sources agree with each other?

Hard rules
----------
* A vendor site is never evidence.
* Event identity is anchored on DATES, never on the amount under test --
  otherwise a wrong amount could be used to select the document that confirms it.
* Evidence published after the as-of date is excluded (no future information).
* Any conflict blocks. A missing AF-critical field blocks. A missing
  cash-timing field only downgrades to INDICATIVE.
"""

import re
from datetime import date
from decimal import Decimal
from pathlib import Path

from .contract import (CRITICAL_FIELDS, FIELD_BY_NAME, REQUIRED_FIELDS,
                       check_date_roles, derive_ex_date, af_delta)
from .extract import (RawExtraction, classify_event, event_shape_flags, written_amount_conflicts,
                      security_class_flags, extract_dividend_table)
from .provenance import (LEGAL_FURNISHED, case_level, classify_origin,
                         corroboration_level, declaration_fingerprint,
                         declaration_key, display_rank,
                         is_amendment, legal_character)
from .model import (Evidence, EvidenceMethod, FieldStatus, FieldVerification,
                    Reason, Security, SourceDocument, SourceType, Status)
from .us_event import competing_dividends

AUTHORITATIVE = (SourceType.REGULATOR, SourceType.ISSUER, SourceType.EXCHANGE)

# Shapes that make a document a weaker statement of the event, used only to
# order the display. They already block elsewhere; this is not a second verdict.
_NON_FINAL_SHAPES = {"NON_FINAL_DECLARATION", "CONDITIONAL_DECLARATION"}


def _states_final_declaration(doc: SourceDocument) -> bool:
    shapes = {f["shape"] for f in event_shape_flags(doc.text or "")}
    return not (shapes & _NON_FINAL_SHAPES)


def doc_declaration_key(raws: list) -> str:
    """One key per document, from the declaration it carries."""
    got = {}
    for r in raws:
        if r.field_name in ("distribution_amount", "pay_date", "record_date"):
            v = r.value.isoformat() if isinstance(r.value, date) else r.value
            got.setdefault(r.field_name, v)
    return declaration_key(got.get("distribution_amount"),
                           got.get("pay_date"), got.get("record_date"))


# Channels that speak to an amount but carry no event dates. They may corroborate
# a field; they may never establish which event we are looking at.
_CORROB_ONLY_EXTRACTORS = {"amount_periodic_footnote_v1",
                           "amount_xbrl_fact_v1", "currency_xbrl_unit_v1"}


def build_evidence(doc: SourceDocument, raw: RawExtraction,
                   doc_key: str = "") -> Evidence:
    method = (EvidenceMethod.DERIVATION
              if raw.extractor.endswith("derived_v1")
              else EvidenceMethod.QUOTATION)
    rule = ""
    if method is EvidenceMethod.DERIVATION:
        rule = ("Bare '$' in a US-domestic issuer's SEC filing or US-listed "
                "issuer release denotes USD; not an explicit currency statement.")
    val = raw.value.isoformat() if isinstance(raw.value, date) else raw.value
    method_is_quot = method is EvidenceMethod.QUOTATION
    return Evidence(
        evidence_id=f"{doc.doc_id}:{raw.field_name}:{raw.span[0]}",
        field_name=raw.field_name, value=val, raw_value=raw.raw_value,
        method=method, doc_id=doc.doc_id, source_type=doc.source_type,
        quote=raw.quote, span=raw.span, extractor=raw.extractor,
        derivation_rule=rule, published_at=doc.published_at,
        origin_class=classify_origin(doc),
        origin_fingerprint=_fingerprint(doc, raw, doc_key) if method_is_quot else "",
        legal_character=legal_character(doc),
        is_synthetic=doc.is_synthetic,
        period_scope=getattr(raw, "period_scope", "EXACT"))


def _fingerprint(doc: SourceDocument, raw: RawExtraction, doc_key: str) -> str:
    """Which underlying document authored this statement.

    A periodic report is identified by its ACCESSION, not by its wording. The
    XBRL fact and the HTML of the same 10-Q are one filing in two
    representations; fingerprinting them by quote text would count one document
    twice and inflate the corroboration level. Same trap as SEC EX-99.1 being
    the issuer's own release rather than a second source.
    """
    form = (doc.form or "").upper()
    if form.startswith(("10-Q", "10-K")) and doc.accession:
        return "accession:" + doc.accession.replace("-", "")
    return doc_key or declaration_fingerprint(raw.quote)


def _same_event(claim_fields: dict, found: dict) -> tuple[bool, str]:
    """Anchor event identity on record/pay dates only."""
    for key in ("record_date", "pay_date"):
        c, f = claim_fields.get(key), found.get(key)
        if c and f:
            if c == f:
                return True, f"{key} matches exactly"
            if abs((c - f).days) <= 3:
                return True, f"{key} within 3 days"
            return False, f"{key} differs by {abs((c - f).days)} days"
    c_ex, f_ex = claim_fields.get("ex_date"), found.get("ex_date")
    if c_ex and f_ex and abs((c_ex - f_ex).days) <= 3:
        return True, "ex_date within 3 days"
    return False, "no shared date anchor"


def _values_equal(a, b) -> bool:
    if isinstance(a, Decimal) or isinstance(b, Decimal):
        try:
            return Decimal(str(a)) == Decimal(str(b))
        except Exception:
            return False
    return str(a) == str(b)


_AGG_RX = re.compile(r"\b(?:aggregate|total|million|thousand|in\s+total)\b", re.I)
_COMPONENT_RX = re.compile(r"\b(?:supplemental|special|additional|extra)\b", re.I)


def _classify_disagreement(field: str, evs: list, distinct: list) -> tuple[str, str]:
    """Name the kind of disagreement instead of lumping everything as a conflict.

    UNIT_MISMATCH and SCOPE_DIFFERENCE are *recognised* but deliberately NOT
    auto-resolved: resolving them needs shares outstanding or per-component
    evidence from reference data, which this build does not have. Guessing a
    normalisation would be worse than abstaining, so they stay BLOCKED with a
    specific reason a human can act on.
    """
    if field != "distribution_amount":
        return "GENUINE_VALUE_CONFLICT", "no applicable normalisation rule"
    try:
        vals = sorted(Decimal(str(v)) for v in distinct)
    except Exception:
        return "GENUINE_VALUE_CONFLICT", "non-numeric values"
    lo, hi = vals[0], vals[-1]
    if lo > 0:
        ratio = hi / lo
        big = [e for e in evs if _values_equal(e.value, hi)]
        if ratio >= Decimal("1000") and any(_AGG_RX.search(e.quote or "") for e in big):
            return "UNIT_MISMATCH", (
                f"larger value is {ratio}x the smaller and its quote reads as an "
                f"aggregate; per-share conversion needs shares outstanding")
        if any(_COMPONENT_RX.search(e.quote or "") for e in evs):
            return "SCOPE_DIFFERENCE", (
                "quotes mention a supplemental/special component; decomposition "
                "needs evidence for each component")
    return "GENUINE_VALUE_CONFLICT", "no applicable normalisation rule"


def verify(claim, security: Security,
           docs: list[SourceDocument],
           extractions: list[tuple[SourceDocument, list[RawExtraction]]]) -> dict:
    """Returns fields, evidence, reasons and diagnostics (no run metadata)."""
    reasons: list[Reason] = []
    diag: dict = {"excluded_future_docs": [], "unmatched_docs": [], "event_flags": [],
                  "checks": [], "event_classes": {}, "content_no_extraction": [],
                  "availability_unproven_docs": [], "no_extraction_docs": []}

    def check(cid: str, layer: str, examined, result: str, detail: str = "") -> None:
        """Task 1 asks which validation checks ran, not only the verdict.

        Every layer appends a record so a reviewer can replay the reasoning
        without re-running the code.
        """
        diag["checks"].append({"check_id": cid, "layer": layer,
                               "examined": examined, "result": result,
                               "detail": detail})

    # ---- Layer 1a: security identity ----
    if not security.resolved:
        reasons.append(Reason.SECURITY_UNRESOLVED)
    check("security_identity", "IDENTITY", security.ticker,
          "FAIL" if not security.resolved else "PASS",
          security.resolution_note or "")

    # ---- Layer 3a: as-of cutoff ----
    cutoff = date.fromisoformat(claim.as_of_date)
    usable: list[tuple[SourceDocument, list[RawExtraction]]] = []
    for doc, exs in extractions:
        if doc.content_quality and doc.content_quality != "ok":
            diag.setdefault("unusable_content_docs", []).append({"url":doc.url, "quality":doc.content_quality})
            continue
        if doc.source_type not in AUTHORITATIVE or not doc.ok or not exs:
            # An authoritative page we fetched successfully but read NOTHING
            # from used to vanish here without a trace. That made "the amount
            # disappeared" undiagnosable: it looked identical to "the source
            # has no information". Record it so the two can be told apart.
            if doc.source_type in AUTHORITATIVE and doc.ok and not exs:
                diag["no_extraction_docs"].append(doc.url)
            continue
        if doc.published_at:
            try:
                if date.fromisoformat(doc.published_at) > cutoff:
                    diag["excluded_future_docs"].append(doc.url)
                    continue
            except ValueError:
                diag["availability_unproven_docs"].append(doc.url)
                continue
        elif getattr(claim, "strict_temporal", False):
            # No publication timestamp. In operational mode we cannot claim the
            # content existed at the event date, so it cannot decide the case.
            diag["availability_unproven_docs"].append(doc.url)
            continue
        usable.append((doc, exs))
    if diag["excluded_future_docs"]:
        reasons.append(Reason.FUTURE_EVIDENCE_EXCLUDED)
    if diag["availability_unproven_docs"]:
        reasons.append(Reason.AVAILABILITY_UNPROVEN)
    check("as_of_cutoff", "TEMPORAL", claim.as_of_date,
          "EXCLUDED" if diag["excluded_future_docs"] else "PASS",
          f"{len(diag['excluded_future_docs'])} doc(s) published after as-of; "
          f"{len(usable)} usable")
    check("temporal_availability", "TEMPORAL",
          "strict" if getattr(claim, "strict_temporal", False) else "reconstruction",
          "UNPROVEN" if diag["availability_unproven_docs"] else "PASS",
          f"{len(diag['availability_unproven_docs'])} undated doc(s) cannot be "
          f"shown to exist at as-of")

    # ---- Layer 1b: event identity ----
    matched: list[tuple[SourceDocument, dict, list[Evidence]]] = []
    corroborating: list[tuple[SourceDocument, dict, list[Evidence]]] = []
    for doc, exs in usable:
        found = {e.field_name: e.value for e in exs}
        # A periodic-report footnote states an amount for a PERIOD, with no
        # dates. It therefore cannot pass date anchoring -- and must not, since
        # anchoring on it would let a prior-year figure identify this event.
        # It is admitted on a separate track: corroboration only, never identity,
        # never dates, and it can never on its own satisfy a required field.
        if all(e.extractor in _CORROB_ONLY_EXTRACTORS for e in exs):
            if not (doc.form or "").upper().startswith(("10-Q", "10-K")):
                diag["unmatched_docs"].append(
                    {"url": doc.url, "why": "footnote channel outside a periodic report"})
                continue
            evs = [build_evidence(doc, e, doc_declaration_key(exs)) for e in exs]
            corroborating.append((doc, found, evs))
            diag.setdefault("corroboration_only_docs", []).append(doc.url)
            continue
        ok, why = _same_event(claim.fields, found)
        if not ok:
            diag["unmatched_docs"].append({"url": doc.url, "why": why})
            continue
        _dk = doc_declaration_key(exs)
        evs = [build_evidence(doc, e, _dk) for e in exs]
        matched.append((doc, found, evs))
        _cls, flags = classify_event(doc.text)
        diag["event_classes"][_cls] = diag["event_classes"].get(_cls, 0) + 1
        for fl in flags:
            if fl not in diag["event_flags"]:
                diag["event_flags"].append(fl)

    # Drift signal: content was there, our extractor could not read it. This is
    # distinct from a dead path (no content at all) and is the earliest visible
    # sign that phrasing or page structure has changed.
    from .extract import has_distribution_content
    diag["wrong_event_docs"] = []
    for doc, _exs in usable:
        if any(m[0].doc_id == doc.doc_id for m in matched + corroborating):
            continue
        if not has_distribution_content(doc.text or ""):
            continue
        # Two very different situations used to share one bucket, which made the
        # drift metric read as an extractor defect when it was not:
        #   - nothing extracted  -> our parser cannot read this phrasing
        #   - fields extracted   -> we read it fine, it describes ANOTHER event
        # Only the first is an extraction gap. The second is correct rejection,
        # and usually means retrieval fetched the wrong period's document.
        if _exs:
            diag["wrong_event_docs"].append(
                {"url": doc.url,
                 "fields": {e.field_name: str(e.value) for e in _exs}})
        else:
            diag["content_no_extraction"].append(doc.url)

    check("event_identity", "IDENTITY",
          [d.url for d, _ in usable],
          "PASS" if matched else "FAIL",
          f"{len(matched)} matched / {len(diag['unmatched_docs'])} unmatched; "
          "anchored on record/pay dates only, never on the claimed amount")

    competing = []
    seen_documents = set()
    for doc, _, _ in matched:
        if doc.doc_id in seen_documents:
            continue
        seen_documents.add(doc.doc_id)
        for conflict in written_amount_conflicts(doc.text or ""):
            diag.setdefault("written_amount_conflicts",[]).append(dict(conflict,doc_id=doc.doc_id,sha256=doc.sha256))
        candidates = competing_dividends(doc.text or "")
        # A successful prose parse can hide a competing table. Recheck the
        # original table even if the production extractor returned early.
        if doc.snapshot_path and not doc.is_synthetic:
            from .content.decode import snapshot_markup
            raw = snapshot_markup(doc)
            if "<table" in raw.lower():
                extract_dividend_table(raw, doc.text or "", claim.fields, competing_rows=candidates)
        if candidates:
            competing.append({"doc_id": doc.doc_id, "url": doc.url, "candidates": candidates})
    diag["competing_dividend_candidates"] = competing
    if competing:
        reasons.append(Reason.MULTIPLE_DIVIDEND_CANDIDATES)
    check("unique_dividend_event", "IDENTITY", competing,
          "FAIL" if competing else "PASS",
          "competing declaration components require review" if competing else "no competing components detected")

    # Display order only. Any genuine conflict below still blocks regardless of
    # which document sorts first, so this cannot be used to prefer a convenient
    # value. The ordering is recorded so a reader can see why one was shown.
    matched.sort(key=lambda t: display_rank(t[0], final=_states_final_declaration(t[0])),
                 reverse=True)
    diag["display_order"] = [
        {"url": d.url, "form": d.form, "published_at": d.published_at,
         "legal_character": legal_character(d), "amendment": is_amendment(d),
         "final_declaration": _states_final_declaration(d)}
        for d, _, _ in matched]

    all_evidence: list[Evidence] = []
    for _, _, evs in matched:
        all_evidence.extend(evs)
    # Corroboration-only evidence joins AFTER identity anchoring: it can raise
    # the independence level but can never create identity or supply dates.
    #
    # RATE_ONLY evidence is held OUT of the adjudication pool entirely. A
    # standing rate from another period is not a rival statement about THIS
    # event, so a stale rate must never manufacture a conflict. Measured:
    # ExxonMobil's last reported rate was 1.03 against a 1.07 declaration --
    # a raise, not a disagreement. It is used only for corroboration grading.
    rate_only_evidence: list[Evidence] = []
    for _, _, evs in corroborating:
        for e in evs:
            (rate_only_evidence if e.period_scope != "EXACT"
             else all_evidence).append(e)
    if rate_only_evidence:
        diag["rate_only_evidence"] = [
            {"doc_id": e.doc_id, "field": e.field_name, "value": str(e.value),
             "origin": e.origin_class} for e in rate_only_evidence]

    if not matched:
        reasons.append(Reason.EVENT_IDENTITY_UNMATCHED if usable else Reason.NO_EVIDENCE_FOUND)

    # ---- Explicit derivation: ex-date from record date ----
    derived_ex = None
    has_quoted_ex = any(e.field_name == "ex_date" for e in all_evidence)
    diag["ex_date_method"] = "EXPLICIT" if has_quoted_ex else "UNRESOLVED"
    if not has_quoted_ex:
        rec_evs = [e for e in all_evidence if e.field_name == "record_date"]
        if rec_evs:
            rec = date.fromisoformat(str(rec_evs[0].value))
            ex_d, rule = derive_ex_date(rec, diag["event_flags"])
            if ex_d is None:
                # Refusing to derive is a result, not a silent gap: the field
                # stays unevidenced and the reason says why.
                reasons.append(Reason.EX_DATE_UNRESOLVED)
                diag["ex_date_derivation_refused"] = rule
            else:
                derived_ex = Evidence(
                    evidence_id=f"derivation:ex_date:{rec.isoformat()}",
                    field_name="ex_date", value=ex_d.isoformat(), raw_value=rec.isoformat(),
                    method=EvidenceMethod.DERIVATION, doc_id=rec_evs[0].doc_id,
                    source_type=rec_evs[0].source_type,
                    quote=rec_evs[0].quote, span=rec_evs[0].span,
                    extractor="ex_date_from_record_date_v2", derivation_rule=rule,
                    published_at=rec_evs[0].published_at)
                all_evidence.append(derived_ex)
                diag["ex_date_method"] = "RULE_DERIVED"
    check("ex_date_provenance", "FIELD", diag["ex_date_method"],
          "PASS" if diag["ex_date_method"] != "UNRESOLVED" else "FAIL",
          diag.get("ex_date_derivation_refused",
                   "EXPLICIT = quoted by a source; RULE_DERIVED = settlement "
                   "convention applied to a quoted record date"))

    # ---- Adjudication BEFORE conflict detection ----
    # Order matters: an 8-K/A that corrects an 8-K is not two sources disagreeing.
    # Folding supersession first prevents a normal correction becoming BLOCKED.
    resolutions: list[dict] = []

    def record(rule_id: str, inputs: list[str], output, justification: str) -> None:
        resolutions.append({"rule_id": rule_id, "inputs": inputs,
                            "output_value": (output.isoformat()
                                             if isinstance(output, date) else output),
                            "justification": justification})

    amendments = [(d, f, evs) for d, f, evs in matched if is_amendment(d)]
    if amendments:
        newest = max((d.published_at or "") for d, _, _ in amendments)
        kept = []
        for d, f, evs in matched:
            if not is_amendment(d) and (d.published_at or "") < newest:
                record("SUPERSEDED", [e.evidence_id for e in evs], None,
                       f"{d.form} {d.published_at} superseded by amendment "
                       f"published {newest}")
                continue
            kept.append((d, f, evs))
        if len(kept) != len(matched):
            matched = kept
            all_evidence = [e for _, _, evs in matched for e in evs] + [
                e for _, _, evs in corroborating for e in evs
                if e.period_scope == "EXACT"]
            reasons.append(Reason.EVIDENCE_SUPERSEDED)

    # Currency: an explicit statement outranks our own '$ means USD' inference.
    cur_evs = [e for e in all_evidence if e.field_name == "currency"]
    cur_quot = [e for e in cur_evs if e.method is EvidenceMethod.QUOTATION]
    if cur_quot and len(cur_evs) > len(cur_quot):
        dropped = [e for e in cur_evs if e.method is not EvidenceMethod.QUOTATION
                   and not _values_equal(e.value, cur_quot[0].value)]
        if dropped:
            record("CURRENCY_AMBIGUITY", [e.evidence_id for e in dropped],
                   cur_quot[0].value,
                   "explicit currency quotation outranks a symbol-based derivation")
            all_evidence = [e for e in all_evidence if e not in dropped]

    diag["resolutions"] = resolutions

    # ---- Layer 2 + 4: per-field verification and cross-source agreement ----
    fields: list[FieldVerification] = []
    for name in REQUIRED_FIELDS:
        spec = FIELD_BY_NAME[name]
        claimed = claim.fields.get(name)
        evs = [e for e in all_evidence
               if e.field_name == name and e.method in spec.allowed_methods]
        if claimed is None:
            fields.append(FieldVerification(name, None, None, FieldStatus.NOT_CLAIMED,
                                            spec.critical, [], "claim omitted this field"))
            continue
        if not evs:
            fields.append(FieldVerification(name, claimed, None, FieldStatus.MISSING,
                                            spec.critical, [], "no evidence found"))
            continue

        distinct = []
        for e in evs:
            if not any(_values_equal(e.value, d) for d in distinct):
                distinct.append(e.value)
        found = evs[0].value
        ids = [e.evidence_id for e in evs]

        if len(distinct) > 1:
            kind, why = _classify_disagreement(name, evs, distinct)
            if kind == "GENUINE_VALUE_CONFLICT":
                reasons.append(Reason.GENUINE_VALUE_CONFLICT)
            elif kind == "UNIT_MISMATCH":
                reasons.append(Reason.UNIT_MISMATCH_UNRESOLVED)
            elif kind == "SCOPE_DIFFERENCE":
                reasons.append(Reason.SCOPE_DIFFERENCE_UNRESOLVED)
            fields.append(FieldVerification(name, claimed, found, FieldStatus.CONFLICT,
                                            spec.critical, ids,
                                            f"{kind}: authoritative sources disagree "
                                            f"{distinct} -- {why}"))
            continue
        if not _values_equal(claimed, found):
            fields.append(FieldVerification(name, claimed, found, FieldStatus.CONFLICT,
                                            spec.critical, ids,
                                            f"claim {claimed} != evidenced {found}"))
            continue
        st = (FieldStatus.DERIVED
              if all(e.method is EvidenceMethod.DERIVATION for e in evs)
              else FieldStatus.SUPPORTED)
        fields.append(FieldVerification(name, claimed, found, st, spec.critical, ids, ""))

    # ---- Corroboration: per field, then the case minimum over AF-critical ----
    corr: dict[str, dict] = {}
    for name in REQUIRED_FIELDS:
        evs = [e for e in all_evidence if e.field_name == name]
        graded = evs + [e for e in rate_only_evidence if e.field_name == name]
        fc = corroboration_level(graded)
        corr[name] = {"level": fc.level, "independent_origins": fc.independent_origins,
                      "echo_docs": fc.echo_docs, "families": fc.families,
                      "rate_only_origins": fc.rate_only_origins,
                      "legal_characters": sorted({e.legal_character for e in graded})}
    # A derived field has no independent claim of its own: ex_date comes from
    # record_date by the T+1 rule, currency from the amount's document. Its
    # independence is therefore its parent's, not a separate L1 with no origin.
    _parent = {"ex_date": "record_date", "currency": "distribution_amount"}
    for child, parent in _parent.items():
        c = corr.get(child)
        if c and not c["independent_origins"] and corr.get(parent):
            c["level"] = corr[parent]["level"]
            c["inherited_from"] = parent
            c["independent_origins"] = corr[parent]["independent_origins"]
    diag["corroboration"] = corr
    diag["case_corroboration_level"] = case_level(
        [corr[n]["level"] for n in CRITICAL_FIELDS])
    check("source_independence", "CORROBORATION",
          {n: corr[n]["level"] for n in CRITICAL_FIELDS},
          "PASS", "case level " + diag["case_corroboration_level"]
                  + "; L2_ECHO means one document seen twice, not two sources")

    # ---- Layer 3b: date-role semantics ----
    def _d(v):
        return date.fromisoformat(str(v)) if v else None

    got = {f.field_name: f.found for f in fields}
    role_problems = check_date_roles(_d(got.get("ex_date")), _d(got.get("record_date")),
                                     _d(got.get("pay_date")))
    if role_problems:
        reasons.append(Reason.DATE_ROLE_AMBIGUOUS)
    diag["date_role_problems"] = role_problems
    check("date_role_semantics", "SEMANTIC",
          {k: str(v) for k, v in got.items() if k.endswith("_date")},
          "FAIL" if role_problems else "PASS", "; ".join(role_problems))

    # ---- Event shape veto ----
    # Runs OUTSIDE the field contract on purpose. An optional or scrip dividend
    # has a clean amount, currency and two dates: every field check passes, yet
    # The cash dividend adjustment model does not apply. Field agreement is not evidence
    # that the event is the kind we model.
    shapes: list[dict] = []
    for doc, _, _ in matched:
        for f in event_shape_flags(doc.text or ""):
            shapes.append({**f, "doc_id": doc.doc_id, "url": doc.url,
                           "is_synthetic": doc.is_synthetic})
    diag["event_shapes"] = shapes
    if shapes:
        reasons.append(Reason.UNRECOGNISED_EVENT_SHAPE)
    check("event_shape_supported", "SHAPE",
          sorted({s["shape"] for s in shapes}),
          "FAIL" if shapes else "PASS",
          "; ".join(f"{s['shape']}: {s['quote'][:90]}" for s in shapes)
          or "declaration matches the five-field cash contract")

    # ---- Security class, not just issuer ----
    # ticker -> CIK resolves the company. It does not prove the distribution is
    # on the security the claim is about.
    classes: list[dict] = []
    for doc, _found, _evs in matched:
        for f in security_class_flags(doc.text or ""):
            classes.append({**f, "doc_id": doc.doc_id, "url": doc.url})
    diag["security_class_flags"] = classes
    if classes:
        reasons.append(Reason.SECURITY_CLASS_MISMATCH)
    check("security_class", "IDENTITY", sorted({c["token"] for c in classes}),
          "FAIL" if classes else "PASS",
          "; ".join(f"{c['token']}: {c['quote'][:90]}" for c in classes)
          or "no declaration names a preferred, depositary or non-A class security")

    # ---- Event type ----
    if "STOCK_DISTRIBUTION" in diag["event_flags"] and claim.event_type == "CASH_DISTRIBUTION":
        reasons.append(Reason.EVENT_TYPE_CONFLICT)
    check("event_type_finality", "FINALITY", diag["event_flags"],
          "FAIL" if Reason.EVENT_TYPE_CONFLICT in reasons else "PASS",
          f"claim event_type={claim.event_type}")

    check("field_evidence_match", "FIELD",
          [f.field_name for f in fields],
          "FAIL" if any(f.status is FieldStatus.CONFLICT for f in fields) else "PASS",
          "; ".join(f"{f.field_name}={f.status.value}" for f in fields))
    check("schema_required_fields", "SCHEMA", list(REQUIRED_FIELDS),
          "PASS", "US-DIST five-field contract; AF-critical = "
                  + ", ".join(CRITICAL_FIELDS))

    # ---- Decision ----
    conflicts = [f for f in fields if f.status is FieldStatus.CONFLICT]
    missing_critical = [f for f in fields
                        if f.status in (FieldStatus.MISSING, FieldStatus.NOT_CLAIMED)
                        and f.critical]
    missing_other = [f for f in fields
                     if f.status in (FieldStatus.MISSING, FieldStatus.NOT_CLAIMED)
                     and not f.critical]

    if conflicts:
        reasons.append(Reason.CONFLICTING_EVIDENCE)
        if any(f.field_name == "currency" for f in conflicts):
            reasons.append(Reason.CURRENCY_MISMATCH)
    if missing_critical:
        reasons.append(Reason.FIELD_MISSING)
    if missing_other:
        reasons.append(Reason.NON_CRITICAL_MISSING)

    matched_doc_ids = {doc.doc_id for doc, _, _ in matched}
    compared = [f for f in fields if f.evidence_ids]
    compared_ids = {evidence_id for f in compared for evidence_id in f.evidence_ids}
    comparison_evidence = [e for e in all_evidence
                           if e.doc_id in matched_doc_ids and e.evidence_id in compared_ids]
    evidence_ready = bool(security.resolved and comparison_evidence)
    comparison_docs = {e.doc_id for e in comparison_evidence}
    check("independent_evidence_comparison", "EVIDENCE_GATE",
          {"policy": "claim-evidence-gate-1",
           "documents": [{"doc_id": doc.doc_id, "url": doc.url, "sha256": doc.sha256,
                          "source_type": doc.source_type.value}
                         for doc, _, _ in matched if doc.doc_id in comparison_docs],
           "evidence_ids": sorted({e.evidence_id for e in comparison_evidence})},
          "PASS" if evidence_ready else "PENDING",
          "Requires resolved security and a claimed field compared with same-event official evidence")

    diag["blocking_checks"] = [entry["check_id"] for entry in diag["checks"]
                               if entry["result"] == "FAIL"]
    if not evidence_ready:
        status = Status.PENDING_EVIDENCE
    elif missing_critical or diag["blocking_checks"]:
        status = Status.BLOCKED
    elif missing_other:
        status = Status.INDICATIVE
    else:
        status = Status.VERIFIED
        reasons.append(Reason.ALL_FIELDS_EVIDENCED)

    # ---- Illustrative cash dividend impact ranking ----
    impact = None
    amt = next((f for f in fields if f.field_name == "distribution_amount"), None)
    if amt and amt.claimed is not None and amt.found is not None:
        if not _values_equal(amt.claimed, amt.found):
            impact = af_delta(Decimal("100"), Decimal(str(amt.claimed)),
                              Decimal(str(amt.found)))
    diag["downstream_impact_at_price_100"] = impact

    # dedupe reasons, keep order
    seen, uniq = set(), []
    for r in reasons:
        if r not in seen:
            seen.add(r)
            uniq.append(r)
    return {"status": status, "reasons": uniq, "fields": fields,
            "evidence": all_evidence, "diagnostics": diag,
            "corroboration": diag.get("corroboration", {}),
            "case_corroboration_level": diag.get("case_corroboration_level", "")}
