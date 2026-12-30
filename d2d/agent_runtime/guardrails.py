"""Deterministic guardrails for the LLM-first CA research runtime.

Guardrails never choose the next research action.  They only answer:
  * is the proposed event/field supported by a document the agent actually read?
  * is the required-field contract satisfied or explicitly unresolved?
  * are citations grounded and are contradicting/hallucinated claims blocked?

A failed guardrail returns structured feedback to the lead agent, which then
decides whether to read more, search again, revise, or escalate.
"""
from __future__ import annotations

from datetime import date
import re
from typing import Any

from ..ca_field_registry import (
    ACTIONS,
    field_kinds_for,
    required_fields_for_region,
)
from ..ca_profiles import applicable_required_fields, get_profile
from .state import (
    Claim,
    EventProposal,
    GuardrailIssue,
    GuardrailReport,
    ResearchState,
)

GUARDRAIL_VERSION = "ca-agent-guardrails-v12"

_STATUS_PRESENT = {"PRESENT", "DERIVED"}
_OPTIONALLY_NOT_APPLICABLE = {"option_election"}
_MIN_QUOTE_CHARS = 10


_TRANSLATION = str.maketrans({
    "\u00a0": " ", "\u2018": "'", "\u2019": "'", "\u201c": '"', "\u201d": '"',
    "\u2013": "-", "\u2014": "-", "\u2212": "-", "\u2026": "...",
})


def _norm_text(value: str) -> str:
    return re.sub(r"\s+", " ", (value or "").translate(_TRANSLATION)).strip()


def _norm_compare(value: str) -> str:
    return _norm_text(value).lower()


def _norm_compact(value: str) -> str:
    """Whitespace-insensitive comparison for HTML artifacts around quotes/punctuation."""
    return re.sub(r"\s+", "", _norm_compare(value))


def _quote_in_text(quote: str, text: str) -> bool:
    return (_norm_compare(quote) in _norm_compare(text)
            or _norm_compact(quote) in _norm_compact(text))


def _date_variants(value: Any) -> list[str]:
    if not _iso_date(value):
        return []
    try:
        parsed = date.fromisoformat(str(value)[:10])
    except ValueError:
        return []
    formats = ("%B %-d, %Y", "%b %-d, %Y", "%B %d, %Y", "%b %d, %Y",
               "%m/%d/%Y", "%Y-%m-%d")
    out = []
    for fmt in formats:
        try:
            text = parsed.strftime(fmt)
        except ValueError:
            continue
        if text not in out:
            out.append(text)
    return out


def _quote_variants(field: str, value: Any) -> list[str]:
    """Candidate substrings for locating the claimed value in a document."""
    out: list[str] = []

    def add(item: Any) -> None:
        if item is None or isinstance(item, bool):
            return
        text = _norm_text(str(item)).strip()
        if len(text) >= 2 and text not in out:
            out.append(text)

    if isinstance(value, dict):
        if field == "event_dates" or field.endswith("_date"):
            for item in value.values():
                for variant in _date_variants(item):
                    add(variant)
        else:
            for key in ("name", "ticker", "cik"):
                if value.get(key):
                    add(value[key])
    elif isinstance(value, (int, float)) and not isinstance(value, bool):
        add(f"{float(value):.6f}".rstrip("0").rstrip("."))
        add(str(value))
    elif isinstance(value, str):
        add(value)
        stripped = value.strip().lstrip("$").replace(",", "")
        if stripped != value:
            add(stripped)
        if field == "event_dates" or field.endswith("_date"):
            for variant in _date_variants(value):
                add(variant)
        # Date values are sometimes surrounded by prose in a single scalar field.
        date_match = re.search(r"\d{4}-\d{2}-\d{2}", value)
        if field == "event_dates" and date_match:
            for variant in _date_variants(date_match.group(0)):
                add(variant)
    return out


def _suggest_quote(doc_text: str, field: str, value: Any) -> str:
    """Return a contiguous, sentence-aware excerpt containing the claimed value."""
    text = doc_text or ""
    for needle in _quote_variants(field, value):
        match = re.search(re.escape(needle), text, re.I)
        if not match:
            continue
        window_start = max(0, match.start() - 180)
        prefix = text[window_start:match.start()]
        boundary = -1
        for marker in ("\n", "• "):
            pos = prefix.rfind(marker)
            if pos >= 0 and pos + len(marker) > boundary:
                boundary = pos + len(marker)
        if boundary >= 0:
            lo = window_start + boundary
        else:
            lo = max(0, match.start() - 120)
            if lo > 0 and not text[lo - 1].isspace():
                next_space = text.find(" ", lo, match.start())
                if next_space >= 0:
                    lo = next_space + 1
        tail_limit = min(len(text), match.end() + 200)
        tail = text[match.end():tail_limit]
        end_match = re.search(r"(?:\n|[.!?]\s+(?=[A-Z]))", tail)
        if end_match and end_match.end() >= 40:
            hi = match.end() + end_match.end()
        else:
            hi = min(len(text), match.end() + 140)
        snippet = _norm_text(text[lo:hi])
        if len(snippet) >= _MIN_QUOTE_CHARS:
            return snippet
    return ""


def _empty(value: Any) -> bool:
    return value is None or value == "" or value == [] or value == {}


def _iso_date(value: Any) -> bool:
    if not isinstance(value, str):
        return False
    try:
        date.fromisoformat(value[:10])
        return len(value) >= 10
    except ValueError:
        return False


def _canonical_claims(event: EventProposal, schema):
    """Map model field names to canonical registry names.

    Alias support is forgiving on input but strict about the canonical contract
    used by evaluation and downstream consumers.
    """
    # Required fields and field kinds are canonical even when the registry has no
    # alias entry for them (for example issuer_identity on dividend/split contracts).
    reverse: dict[str, str] = {
        name: name for name in (
            set(schema.required_fields) | set(schema.field_kinds) | set(schema.aliases))
    }
    for canonical, names in schema.aliases.items():
        reverse[canonical] = canonical
        for name in names:
            reverse[name] = canonical
    out: dict[str, Claim] = {}
    errors: list[GuardrailIssue] = []
    for name, claim in event.fields.items():
        canonical = reverse.get(name)
        if canonical is None:
            errors.append(GuardrailIssue(
                "unknown_field",
                f"field {name!r} is not in the {event.action_type} contract. Use the exact "
                "canonical field names returned by get_action_contract; do not invent "
                "descriptive keys.",
                field=name, action_type=event.action_type))
            continue
        if canonical in out:
            errors.append(GuardrailIssue(
                "duplicate_field_alias",
                f"multiple claims map to {canonical!r}: {out[canonical].field!r} and {name!r}",
                field=canonical, action_type=event.action_type))
            continue
        out[canonical] = claim
    return out, errors


class GuardrailEngine:
    def __init__(self, *, region: str = "US", allowed_urls: set[str] | None = None) -> None:
        self.region = region
        self.allowed_urls = set(allowed_urls) if allowed_urls is not None else None
        self.version = GUARDRAIL_VERSION

    def check(self, state: ResearchState, events: list[EventProposal]) -> GuardrailReport:
        report = GuardrailReport(checked_events=len(events))
        if not events:
            report.errors = []
            report.warnings.append(GuardrailIssue(
                "no_events_reported",
                "No event was proposed. A human reviewer must confirm that the source coverage supports an empty result.",
                severity="warning"))
            report.metrics = {
                "events": 0,
                "required_fields": 0,
                "resolved_fields": 0,
                "grounded_claims": 0,
                "documents_read": len(state.documents),
            }
            report.ok = not report.errors
            return report

        total_required = 0
        total_resolved = 0
        grounded = 0
        for event in events:
            self._check_event(state, event, report)
            schema = ACTIONS.get(event.action_type)
            if schema is not None:
                claims, _ = _canonical_claims(event, schema)
                fields = self._required_fields(event, claims)
                total_required += len(fields)
                for field in fields:
                    claim = claims.get(field)
                    if claim is not None and claim.status in {
                        "PRESENT", "DERIVED", "NOT_DISCLOSED_AT_ANNOUNCEMENT",
                        "NOT_APPLICABLE",
                    }:
                        total_resolved += 1
            for claim in event.fields.values():
                if claim.status in _STATUS_PRESENT and claim.document_url:
                    grounded += 1
        report.metrics = {
            "events": len(events),
            "required_fields": total_required,
            "resolved_fields": total_resolved,
            "grounded_claims": grounded,
            "documents_read": len(state.documents),
            "documents_cited": len({
                c.document_url for e in events for c in e.fields.values() if c.document_url
            }),
        }
        report.ok = not report.errors
        return report

    # ------------------------------------------------------------------
    def _check_event(self, state: ResearchState, event: EventProposal,
                     report: GuardrailReport) -> None:
        action_type = event.action_type
        schema = ACTIONS.get(action_type)
        if schema is None:
            report.errors.append(GuardrailIssue(
                "unknown_action_type",
                f"action type {action_type!r} is not one of the canonical CA types",
                action_type=action_type))
            return
        claims, alias_errors = _canonical_claims(event, schema)
        for issue in alias_errors:
            target = report.errors if issue.severity == "error" else report.warnings
            target.append(issue)

        required = self._required_fields(event, claims)
        kinds = field_kinds_for(action_type)
        for name, claim in claims.items():
            if name not in kinds and name not in required:
                report.warnings.append(GuardrailIssue(
                    "field_not_in_contract",
                    f"{name!r} is not part of the {action_type} field contract",
                    field=name, action_type=action_type, severity="warning"))
        for field in required:
            claim = claims.get(field)
            if claim is None:
                report.errors.append(GuardrailIssue(
                    "missing_required_field",
                    f"required field {field!r} was not provided",
                    field=field, action_type=action_type))
            else:
                self._check_required_claim(state, event, field, claim, report)

        # Any present/derived claim (even optional) must be evidence-backed.
        for name, claim in claims.items():
            if name in required:
                continue
            if claim.status in _STATUS_PRESENT:
                self._check_evidence(state, event, name, claim, report, required=False)
                self._check_value_consistency(event, name, claim, report)
            elif claim.status == "NOT_APPLICABLE":
                if not (claim.note or claim.basis):
                    report.warnings.append(GuardrailIssue(
                        "not_applicable_without_basis",
                        f"{name!r} is marked NOT_APPLICABLE without a note",
                        field=name, action_type=action_type, severity="warning"))
            elif claim.status == "NOT_DISCLOSED_AT_ANNOUNCEMENT":
                self._check_not_disclosed(state, event, name, claim, report, required=False)
        self._check_event_dates(state, event, claims, report)
        self._check_t_plus_1_dividend(event, claims, report)
        if event.action_type == "MERGER_AND_ACQUISITION":
            cash_present = claims.get("cash_term") is not None and claims["cash_term"].status in _STATUS_PRESENT
            stock_present = claims.get("stock_term") is not None and claims["stock_term"].status in _STATUS_PRESENT
            receiving_present = [
                name for name in ("receiving_security", "receiving_currency")
                if claims.get(name) is not None and claims[name].status in _STATUS_PRESENT
            ]
            if cash_present and not stock_present and receiving_present:
                report.warnings.append(GuardrailIssue(
                    "receiving_fields_on_cash_only_deal",
                    "receiving_security/receiving_currency are present while no stock consideration is claimed; "
                    "verify whether they are part of this event or should be NOT_APPLICABLE",
                    field=",".join(receiving_present), action_type=event.action_type,
                    severity="warning"))

    def _required_fields(self, event: EventProposal, claims: dict[str, Claim]) -> tuple[str, ...]:
        schema = ACTIONS[event.action_type]
        required = list(required_fields_for_region(event.action_type, self.region))
        if event.action_type == "MERGER_AND_ACQUISITION":
            profile = get_profile(event.action_type)
            values = {
                name: claim.value for name, claim in claims.items()
                if claim.status in _STATUS_PRESENT and not _empty(claim.value)
            }
            required = list(applicable_required_fields(profile, values))
        # Preserve declaration order from the registry (or profile result).
        if event.action_type == "MERGER_AND_ACQUISITION":
            order = {name: i for i, name in enumerate(schema.required_fields)}
            required = sorted(required, key=lambda name: order.get(name, 999))
        return tuple(required)

    def _check_required_claim(self, state: ResearchState, event: EventProposal, field: str,
                              claim: Claim, report: GuardrailReport) -> None:
        if claim.status == "UNRESOLVED":
            report.errors.append(GuardrailIssue(
                "required_field_unresolved", f"required field {field!r} is UNRESOLVED",
                field=field, action_type=event.action_type))
            return
        if claim.status in _STATUS_PRESENT:
            self._check_evidence(state, event, field, claim, report, required=True)
            self._check_value_consistency(event, field, claim, report)
            return
        if claim.status == "NOT_DISCLOSED_AT_ANNOUNCEMENT":
            self._check_not_disclosed(state, event, field, claim, report, required=True)
            return
        if claim.status == "NOT_APPLICABLE":
            if field in _OPTIONALLY_NOT_APPLICABLE:
                if not (claim.note or claim.basis):
                    report.warnings.append(GuardrailIssue(
                        "not_applicable_without_basis",
                        f"{field!r} is NOT_APPLICABLE without a note",
                        field=field, action_type=event.action_type, severity="warning"))
            else:
                report.errors.append(GuardrailIssue(
                    "required_field_marked_not_applicable",
                    f"required field {field!r} is marked NOT_APPLICABLE",
                    field=field, action_type=event.action_type))
            return
        report.errors.append(GuardrailIssue(
            "invalid_claim_status", f"required field {field!r} has unsupported status {claim.status!r}",
            field=field, action_type=event.action_type))

    def _check_not_disclosed(self, state: ResearchState, event: EventProposal, field: str, claim: Claim,
                             report: GuardrailReport, *, required: bool) -> None:
        if not _empty(claim.value):
            report.errors.append(GuardrailIssue(
                "value_on_not_disclosed_claim",
                f"{field!r} is marked NOT_DISCLOSED_AT_ANNOUNCEMENT but has a value",
                field=field, action_type=event.action_type))
        if not (claim.basis or claim.note):
            report.errors.append(GuardrailIssue(
                "not_disclosed_without_basis",
                f"{field!r} is NOT_DISCLOSED_AT_ANNOUNCEMENT but gives no basis/note "
                "explaining the source coverage or search performed",
                field=field, action_type=event.action_type))
        if claim.quote or claim.document_url:
            self._check_evidence(state, event, field, claim, report, required=required,
                                 allow_value_missing=True, require_quote=False)
        if not claim.quote:
            report.warnings.append(GuardrailIssue(
                "not_disclosed_without_excerpt",
                f"{field!r} is NOT_DISCLOSED_AT_ANNOUNCEMENT without a supporting excerpt; "
                "a reviewer must verify the coverage",
                field=field, action_type=event.action_type, severity="warning"))

    def _check_evidence(self, state: ResearchState, event: EventProposal, field: str,
                        claim: Claim, report: GuardrailReport, *, required: bool,
                        allow_value_missing: bool = False,
                        require_quote: bool = True) -> None:
        if not allow_value_missing and _empty(claim.value):
            report.errors.append(GuardrailIssue(
                "missing_field_value", f"{field!r} is {claim.status} but has no value",
                field=field, action_type=event.action_type))
        if not claim.quote and require_quote:
            report.errors.append(GuardrailIssue(
                "missing_quote",
                f"{field!r} has no verbatim quote. Include a contiguous excerpt (at least "
                f"{_MIN_QUOTE_CHARS} characters) copied from a document read via read_document.",
                field=field, action_type=event.action_type))
        elif claim.quote and len(_norm_text(claim.quote)) < _MIN_QUOTE_CHARS:
            report.errors.append(GuardrailIssue(
                "quote_too_short",
                f"{field!r} quote is too short to be meaningful evidence",
                field=field, action_type=event.action_type))
        if not claim.document_url:
            if require_quote or claim.quote:
                report.errors.append(GuardrailIssue(
                    "missing_document_url",
                    f"{field!r} has no document_url. Cite the exact URL returned by read_document.",
                    field=field, action_type=event.action_type))
            return
        if self.allowed_urls is not None and claim.document_url not in self.allowed_urls:
            report.errors.append(GuardrailIssue(
                "document_not_allowed",
                f"{field!r} cites a document outside the allowed source corpus",
                field=field, action_type=event.action_type))
            return
        doc = state.documents.get(claim.document_url)
        if doc is None:
            report.errors.append(GuardrailIssue(
                "document_not_read",
                f"{field!r} cites a document that the agent has not read via read_document",
                field=field, action_type=event.action_type))
            return
        if not claim.quote:
            return
        doc_text = doc.text or ""
        if len(_norm_text(claim.quote)) < _MIN_QUOTE_CHARS:
            return
        if claim.span is not None:
            lo, hi = claim.span
            if lo < 0 or hi > len(doc_text) or lo >= hi:
                report.errors.append(GuardrailIssue(
                    "span_out_of_bounds", f"{field!r} span is outside the cited document",
                    field=field, action_type=event.action_type))
                return
            span_text = doc_text[lo:hi]
            if _norm_compare(claim.quote) not in _norm_compare(span_text):
                report.errors.append(GuardrailIssue(
                    "span_does_not_contain_quote",
                    f"{field!r} span does not contain the quoted text",
                    field=field, action_type=event.action_type))
                return
        if not _quote_in_text(claim.quote, doc_text):
            hint = ""
            suggested_quote = ""
            suggested_document_url = ""
            other_url_with_quote = ""
            if "..." in claim.quote or "…" in claim.quote:
                hint = (" The quote contains an ellipsis; quotes must be one contiguous passage "
                        "without '...'.")
            else:
                other = [
                    url for url, other_doc in state.documents.items()
                    if url != claim.document_url
                    and _quote_in_text(claim.quote, other_doc.text)
                ]
                if other:
                    other_url_with_quote = other[0]
                    hint = (" The quote appears in another document you read: "
                            f"{other[0]}. Cite that document_url if it is the source, or copy "
                            "a contiguous passage from the cited document.")
                else:
                    hint = (" The quote was not found verbatim in any document read so far; "
                            "read the actual source document and copy a contiguous excerpt.")
            candidate = _suggest_quote(doc_text, field, claim.value)
            candidate_url = ""
            if not candidate:
                for other_url, other_doc in state.documents.items():
                    if other_url == claim.document_url:
                        continue
                    candidate = _suggest_quote(other_doc.text, field, claim.value)
                    if candidate:
                        candidate_url = other_url
                        break
            if candidate:
                suggested_quote = candidate
                suggested_document_url = candidate_url or claim.document_url
                if candidate_url:
                    hint += (" A contiguous excerpt from another document you read "
                             f"({candidate_url}) that contains the stated value is: "
                             f"{candidate!r}. The same exact text is in suggested_quote / "
                             "suggested_document_url; copy it verbatim rather than retyping it.")
                else:
                    hint += (" A contiguous excerpt from the cited document that contains the "
                             f"stated value is: {candidate!r}. The same exact text is in "
                             "suggested_quote; copy it verbatim rather than retyping or shortening it, "
                             "and verify it supports the field.")
            else:
                if other_url_with_quote:
                    suggested_quote = claim.quote
                    suggested_document_url = other_url_with_quote
                kind = field_kinds_for(event.action_type).get(field, "text")
                if field == "event_dates" or field.endswith("_date") or kind == "date":
                    hint += (" If the date is derived from disclosed facts (for example a filing "
                             "date plus an effective period), quote those underlying facts verbatim "
                             "and put the derivation in basis; do not synthesize a quote or add brackets.")
                if field == "currency" or field.endswith("_ccy") or kind == "currency":
                    hint += (" If the document gives a bare '$' amount without an explicit code, "
                             "USD may be DERIVED from a verbatim quote containing that amount; "
                             "explain the symbol in basis.")
                if field == "event_dates":
                    hint += (" The task announcement_date is only a retrieval anchor: if the cited "
                             "document states a different agreement or announcement date, use that "
                             "disclosed date, quote it verbatim, and include only event_dates keys "
                             "the excerpt supports.")
            report.errors.append(GuardrailIssue(
                "quote_not_grounded",
                f"{field!r} quote was not found verbatim in the cited document.{hint}",
                field=field, action_type=event.action_type,
                suggested_quote=suggested_quote,
                suggested_document_url=suggested_document_url))

    def _check_value_consistency(self, event: EventProposal, field: str, claim: Claim,
                                 report: GuardrailReport) -> None:
        kinds = field_kinds_for(event.action_type)
        kind = kinds.get(field, "text")
        value = claim.value
        if field == "event_dates":
            return
        if kind == "currency":
            if not isinstance(value, str) or not re.fullmatch(r"[A-Z]{3}", value.strip()):
                report.errors.append(GuardrailIssue(
                    "invalid_currency",
                    f"{field!r} must be a three-letter currency code",
                    field=field, action_type=event.action_type))
            return
        if kind == "date":
            if not _iso_date(value):
                report.errors.append(GuardrailIssue(
                    "invalid_date", f"{field!r} must be an ISO date (YYYY-MM-DD)",
                    field=field, action_type=event.action_type))
            return
        if kind == "ticker":
            if not isinstance(value, str) or not re.fullmatch(r"[A-Z0-9.\-]{1,12}", value.strip()):
                report.warnings.append(GuardrailIssue(
                    "unusual_ticker", f"{field!r} value does not look like a ticker",
                    field=field, action_type=event.action_type, severity="warning"))
            return
        if kind in {"decimal", "number", "price", "ratio"}:
            parsed = _as_number(value)
            if parsed is None:
                report.warnings.append(GuardrailIssue(
                    "value_not_numeric",
                    f"{field!r} has non-numeric text for kind {kind!r}",
                    field=field, action_type=event.action_type, severity="warning"))
                return
        # Soft grounding check: the key value should appear in the quote.
        if isinstance(value, (str, int, float)) and not isinstance(value, bool):
            q = _norm_compare(claim.quote)
            forms = _value_forms(value)
            if forms and not any(form in q for form in forms):
                report.warnings.append(GuardrailIssue(
                    "value_not_in_quote",
                    f"{field!r} value does not appear verbatim in its quote; verify the quote supports the value",
                    field=field, action_type=event.action_type, severity="warning"))

    def _check_event_dates(self, state: ResearchState, event: EventProposal,
                           claims: dict[str, Claim], report: GuardrailReport) -> None:
        if event.action_type != "MERGER_AND_ACQUISITION":
            return
        claim = claims.get("event_dates")
        if claim is None:
            return
        values = claim.value if claim.status in _STATUS_PRESENT else None
        if not isinstance(values, dict):
            if claim.status in _STATUS_PRESENT:
                report.errors.append(GuardrailIssue(
                    "invalid_event_dates",
                    "event_dates must be an object such as {'announcement_date': 'YYYY-MM-DD'}",
                    field="event_dates", action_type=event.action_type))
            return
        for key, value in values.items():
            if not _iso_date(value):
                report.errors.append(GuardrailIssue(
                    "invalid_event_date",
                    f"event_dates.{key} must be an ISO date (YYYY-MM-DD)",
                    field="event_dates", action_type=event.action_type))
        expected = str((state.input or {}).get("announcement_date") or "")
        announced = values.get("announcement_date")
        if expected and announced and str(announced)[:10] != expected[:10]:
            # The task date is a retrieval anchor, not always the legal announcement
            # date.  Evidence grounding (above) is authoritative; a mismatch is a
            # review flag, never a rule forcing the task date back into the answer.
            report.warnings.append(GuardrailIssue(
                "announcement_date_mismatch",
                f"event_dates.announcement_date={announced!r} differs from the task anchor {expected!r}; "
                "the quote/document should establish the actual announcement date",
                field="event_dates", action_type=event.action_type, severity="warning"))
        if expected and not announced:
            report.warnings.append(GuardrailIssue(
                "missing_announcement_date",
                "event_dates does not include announcement_date; reviewer should check the event date",
                field="event_dates", action_type=event.action_type, severity="warning"))

    def _check_t_plus_1_dividend(self, event: EventProposal, claims: dict[str, Claim],
                                 report: GuardrailReport) -> None:
        """US T+1 regular cash: a DERIVED ex-date must equal the record date."""
        if event.action_type != "REGULAR_CASH_DIVIDEND" or self.region != "US":
            return
        ex = claims.get("ex_date")
        rec = claims.get("record_date")
        if ex is None or ex.status != "DERIVED":
            return
        if not _iso_date(ex.value):
            return
        if rec is None or rec.status not in _STATUS_PRESENT or not _iso_date(rec.value):
            report.errors.append(GuardrailIssue(
                "t_plus_1_record_date_required",
                "US regular cash: a DERIVED ex_date must be supported by a grounded record_date "
                "claim; include the record_date claim so the T+1 derivation can be checked",
                field="ex_date", action_type=event.action_type))
            return
        if rec.status not in _STATUS_PRESENT:
            return
        ex_value, rec_value = ex.value, rec.value
        if not (_iso_date(ex_value) and _iso_date(rec_value)):
            return
        if str(rec_value)[:10] < "2024-05-28":
            return
        if str(ex_value)[:10] != str(rec_value)[:10]:
            report.errors.append(GuardrailIssue(
                "t_plus_1_derivation_mismatch",
                f"US T+1: DERIVED ex_date {ex_value!r} must equal record_date {rec_value!r} "
                f"when the ex-date is not separately disclosed. Set ex_date to {rec_value!r} "
                "(or cite direct evidence of a different ex-date and mark it PRESENT).",
                field="ex_date", action_type=event.action_type))


def _as_number(value: Any):
    if isinstance(value, bool):
        return None
    if isinstance(value, (int, float)):
        return float(value)
    if not isinstance(value, str):
        return None
    cleaned = value.strip().replace(",", "").replace("$", "").replace("%", "")
    try:
        return float(cleaned)
    except ValueError:
        return None


def _value_forms(value: Any) -> list[str]:
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        text = f"{float(value):.6f}".rstrip("0").rstrip(".")
        return [text]
    if isinstance(value, str):
        out = [_norm_compare(value)]
        stripped = value.strip().lstrip("$").replace(",", "")
        if stripped and stripped != value:
            out.append(_norm_compare(stripped))
        return [x for x in out if len(x) >= 2]
    return []
