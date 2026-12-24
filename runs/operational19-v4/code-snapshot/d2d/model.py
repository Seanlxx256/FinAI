"""Core data objects for the Document-to-Data US-DIST verification pipeline.

Design notes
------------
* Extraction and verification are separate stages. An extracted value is never
  a verified value until an Evidence record backs it.
* Two evidence methods are distinguished, per the project's workflow step 4:
  QUOTATION (verbatim text in an official document) and DERIVATION (an explicit,
  auditable rule applied to other evidenced fields).
* Run state and business verification state are different dimensions. A case can
  run to completion successfully and still be BLOCKED.
"""

from dataclasses import dataclass, field, asdict
from datetime import date, datetime
from decimal import Decimal
from enum import Enum
from typing import Any
import hashlib
import json


class Status(str, Enum):
    PENDING_EVIDENCE = "PENDING_EVIDENCE"  # workflow state before a business verdict
    VERIFIED = "VERIFIED"
    INDICATIVE = "INDICATIVE"
    BLOCKED = "BLOCKED"


class FieldStatus(str, Enum):
    SUPPORTED = "SUPPORTED"      # evidenced and consistent with the claim
    DERIVED = "DERIVED"          # evidenced via an explicit derivation rule
    CONFLICT = "CONFLICT"        # evidenced but disagrees with the claim
    MISSING = "MISSING"          # no evidence found (NOT proof of absence)
    NOT_CLAIMED = "NOT_CLAIMED"  # claim did not supply this field


class EvidenceMethod(str, Enum):
    QUOTATION = "QUOTATION"
    DERIVATION = "DERIVATION"


class SourceType(str, Enum):
    VENDOR = "VENDOR"            # secondary market-data site: the claim, not proof
    ISSUER = "ISSUER"            # company IR / newsroom
    REGULATOR = "REGULATOR"      # SEC EDGAR
    EXCHANGE = "EXCHANGE"


class Outcome(str, Enum):
    OK = "OK"
    CACHED = "CACHED"
    HTTP_ERROR = "HTTP_ERROR"
    TIMEOUT = "TIMEOUT"
    ACCESS_DENIED = "ACCESS_DENIED"
    ROBOTS_DISALLOWED = "ROBOTS_DISALLOWED"
    NOT_FOUND = "NOT_FOUND"
    NO_FIELD_EVIDENCE = "NO_FIELD_EVIDENCE"
    SKIPPED_COOLDOWN = "SKIPPED_COOLDOWN"
    SKIPPED_DEAD_END = "SKIPPED_DEAD_END"
    SKIPPED_SUFFICIENT = "SKIPPED_SUFFICIENT"
    SECURITY_MISMATCH = "SECURITY_MISMATCH"
    NO_SNAPSHOT = "NO_SNAPSHOT"
    # A local decision about remembered failure, not a request to any site.
    # Excluded from retrieval-attempt counts for the same reason as the other
    # local skips: it must not make a policy look cheaper or dearer than it is.
    MEMORY_CHECK = "MEMORY_CHECK"


class Reason(str, Enum):
    SECURITY_AMBIGUOUS = "SECURITY_AMBIGUOUS"
    SECURITY_UNRESOLVED = "SECURITY_UNRESOLVED"
    EVENT_TYPE_CONFLICT = "EVENT_TYPE_CONFLICT"
    FIELD_MISSING = "FIELD_MISSING"
    CONFLICTING_EVIDENCE = "CONFLICTING_EVIDENCE"
    SOURCE_UNAVAILABLE = "SOURCE_UNAVAILABLE"
    NO_EVIDENCE_FOUND = "NO_EVIDENCE_FOUND"
    CURRENCY_MISMATCH = "CURRENCY_MISMATCH"
    DATE_ROLE_AMBIGUOUS = "DATE_ROLE_AMBIGUOUS"
    NON_CRITICAL_MISSING = "NON_CRITICAL_MISSING"
    ALL_FIELDS_EVIDENCED = "ALL_FIELDS_EVIDENCED"
    FUTURE_EVIDENCE_EXCLUDED = "FUTURE_EVIDENCE_EXCLUDED"
    AVAILABILITY_UNPROVEN = "AVAILABILITY_UNPROVEN"
    EVENT_IDENTITY_UNMATCHED = "EVENT_IDENTITY_UNMATCHED"
    MULTIPLE_DIVIDEND_CANDIDATES = "MULTIPLE_DIVIDEND_CANDIDATES"
    EX_DATE_UNRESOLVED = "EX_DATE_UNRESOLVED"
    SECURITY_CLASS_MISMATCH = "SECURITY_CLASS_MISMATCH"
    EVIDENCE_SUPERSEDED = "EVIDENCE_SUPERSEDED"
    UNRECOGNISED_EVENT_SHAPE = "UNRECOGNISED_EVENT_SHAPE"
    GENUINE_VALUE_CONFLICT = "GENUINE_VALUE_CONFLICT"
    UNIT_MISMATCH_UNRESOLVED = "UNIT_MISMATCH_UNRESOLVED"
    SCOPE_DIFFERENCE_UNRESOLVED = "SCOPE_DIFFERENCE_UNRESOLVED"


def _dec_default(o: Any) -> Any:
    if isinstance(o, Decimal):
        return str(o)
    if isinstance(o, Enum):
        return o.value
    if isinstance(o, (date, datetime)):
        return o.isoformat()
    raise TypeError(f"not serialisable: {type(o)}")


def to_json(obj: Any) -> str:
    return json.dumps(obj, default=_dec_default, ensure_ascii=False, indent=2)


@dataclass
class Security:
    ticker: str
    cik: str | None = None
    name: str | None = None
    resolved: bool = False
    resolution_note: str = ""


@dataclass
class Claim:
    """The statement to be verified. Sourced from a secondary vendor-like site."""
    case_id: str
    ticker: str
    as_of_date: str                       # ISO date; knowledge cutoff for evidence
    event_type: str = "CASH_DISTRIBUTION"
    fields: dict[str, Any] = field(default_factory=dict)
    source_url: str = ""
    source_type: SourceType = SourceType.VENDOR
    retrieved_at: str = ""
    note: str = ""
    # Verbatim vendor row + snapshot id, so the original input can be re-read
    # without trusting our own transcription of it (Task 1: Original Input).
    provenance: dict = field(default_factory=dict)
    # Constructed second-source perturbation spec, injected for BOTH routes so
    # the routing comparison stays fair and only adjudication is exercised.
    synthetic: dict = field(default_factory=dict)
    # Operational mode. Historical reconstruction lets an undated web page stand
    # as evidence for a past event; at the event date that cannot be justified,
    # because a page captured later may carry rows that did not exist yet.
    # A case property, not a route policy: it binds both routes identically.
    strict_temporal: bool = False


@dataclass
class SourceDocument:
    doc_id: str
    url: str
    source_type: SourceType
    fetched_at: str
    http_status: int | None
    ok: bool
    sha256: str = ""
    snapshot_path: str = ""
    published_at: str | None = None       # filing date / press release date
    title: str = ""
    error: str = ""
    text: str = ""                        # normalised plain text used for spans
    # Provenance needed to judge independence and legal weight. A SEC exhibit is
    # usually the issuer's own press release, so venue alone proves nothing.
    form: str = ""                        # 8-K / 10-Q / 10-K / "" for web pages
    items: str = ""                       # 8-K item codes: 2.02/7.01 => furnished
    accession: str = ""
    is_synthetic: bool = False            # constructed perturbation, never real
    # --- P1 content diagnostics. Empty unless the parse layer is enabled, so a
    # run with the layer off produces exactly the record it always produced.
    content_quality: str = ""             # ok / js_shell / error_page / parse_failed ...
    quality_reasons: list[str] = field(default_factory=list)
    parser_version: str = ""
    encoding: str = ""
    encoding_basis: str = ""
    content_encoding_applied: str = ""
    page_spans: list[dict] = field(default_factory=list)
    table_count: int = 0

    @staticmethod
    def make_id(url: str, raw: bytes) -> str:
        return hashlib.sha256((url + "|").encode() + raw).hexdigest()[:16]


@dataclass
class Evidence:
    evidence_id: str
    field_name: str
    value: Any
    raw_value: str
    method: EvidenceMethod
    doc_id: str
    source_type: SourceType
    quote: str = ""
    span: tuple[int, int] | None = None
    extractor: str = ""
    derivation_rule: str = ""
    published_at: str | None = None
    origin_class: str = ""
    origin_fingerprint: str = ""
    legal_character: str = ""
    is_synthetic: bool = False
    # EXACT: about THIS event (date-anchored declaration, or a structured fact
    # whose period contains it). RATE_ONLY: another document agreeing on the
    # standing per-share rate for a different/unstated period. Rates change --
    # ExxonMobil's standing rate was 1.03 while the declaration was 1.07 -- so
    # rate agreement is weaker than confirming this declaration.
    period_scope: str = "EXACT"


@dataclass
class FieldVerification:
    field_name: str
    claimed: Any
    found: Any
    status: FieldStatus
    critical: bool
    evidence_ids: list[str] = field(default_factory=list)
    reason: str = ""


@dataclass
class ResearchAttempt:
    seq: int
    route_version: str
    step: str
    source_type: str
    url: str
    outcome: Outcome
    elapsed_ms: int
    http_status: int | None = None
    detail: str = ""
    from_cache: bool = False
    document: dict = field(default_factory=dict)


@dataclass
class VerificationResult:
    case_id: str
    route_version: str
    status: Status
    reason_codes: list[Reason]
    security: Security
    fields: list[FieldVerification]
    evidence: list[Evidence]
    documents: list[SourceDocument]
    attempts: list[ResearchAttempt]
    elapsed_ms: int
    started_at: str
    finished_at: str
    playbook_used: str | None = None
    playbook_written: bool = False
    # Task 1 requires an explicit trace of which validation checks ran, not just
    # the resulting reason codes. verify() already computes these; keep them.
    diagnostics: dict = field(default_factory=dict)
    downstream_impact: dict | None = None
    claim_provenance: dict = field(default_factory=dict)
    corroboration: dict = field(default_factory=dict)
    case_corroboration_level: str = ""

    def summary(self) -> dict:
        return {
            "case_id": self.case_id,
            "route": self.route_version,
            "status": self.status.value,
            "reasons": [r.value for r in self.reason_codes],
            "attempts": len(self.attempts),
            "network_attempts": sum(1 for a in self.attempts
                                    if not a.from_cache and a.outcome not in (
                                        Outcome.SKIPPED_COOLDOWN,
                                        Outcome.SKIPPED_DEAD_END,
                                        Outcome.SKIPPED_SUFFICIENT)),
            "elapsed_ms": self.elapsed_ms,
            "fields": {f.field_name: f.status.value for f in self.fields},
        }

    def to_dict(self) -> dict:
        return asdict(self)
