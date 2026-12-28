"""Source independence and legal weight.

The trap this module exists to avoid
------------------------------------
A SEC 8-K EX-99.1 *is* the issuer's press release: the issuer furnishes it
verbatim. So "SEC hit + issuer-site hit" is usually one document seen twice,
not two sources. Counting hosts as sources lets an issuer corroborate itself.

Independence therefore needs two labels, neither of which is the domain:

  origin_class        who authored the content
  origin_fingerprint  is it literally the same declaration text

Legal weight is a third, orthogonal axis. Item 2.02 / 7.01 8-K content is
*furnished*, not *filed*, so it does not carry s.18 liability -- putting it
above an issuer web page on the strength of the sec.gov domain is wrong.
"""

import hashlib
import re
from dataclasses import dataclass, field
from urllib.parse import urlsplit

from .model import EvidenceMethod, SourceDocument, SourceType


def official_reference_host(url):
    """Reject ineligible official-evidence URLs. An acceptable host is not proof of authorship."""
    if not isinstance(url, str):
        raise ValueError("invalid source URL")
    parts = urlsplit(url)
    host = (parts.hostname or "").rstrip(".")
    if parts.scheme != "https" or not host or parts.username is not None or parts.password is not None:
        raise ValueError("invalid source URL")
    if host == "stockanalysis.com" or host.endswith(".stockanalysis.com"):
        raise ValueError("vendor alert cannot be official evidence")
    return host


class OriginClass:
    ISSUER_RELEASE = "ISSUER_RELEASE"          # press release / IR page / EX-99.1
    ISSUER_FILING_BODY = "ISSUER_FILING_BODY"  # 8-K body, may restate the release
    ISSUER_PERIODIC = "ISSUER_PERIODIC"        # 10-Q / 10-K statements & footnotes
    EXCHANGE_NOTICE = "EXCHANGE_NOTICE"
    REGULATOR_DIRECT = "REGULATOR_DIRECT"
    SYNTHETIC = "SYNTHETIC"                    # constructed perturbation


# Authoring families: two origins in the same family are only WEAK corroboration.
_FAMILY = {
    OriginClass.ISSUER_RELEASE: "ISSUER",
    OriginClass.ISSUER_FILING_BODY: "ISSUER",
    OriginClass.ISSUER_PERIODIC: "ISSUER",
    OriginClass.EXCHANGE_NOTICE: "EXCHANGE",
    OriginClass.REGULATOR_DIRECT: "REGULATOR",
    OriginClass.SYNTHETIC: "SYNTHETIC",
}

LEGAL_CERTIFIED = "FILED_CERTIFIED"
LEGAL_FILED = "FILED"
LEGAL_FURNISHED = "FURNISHED"
LEGAL_WEB = "UNFILED_WEB"

# One weight table, used wherever documents have to be ordered. Ranking by
# publisher alone (regulator beats issuer, full stop) ignores the three things
# that actually decide which statement of an event is the better one: whether
# the document amends an earlier one, what legal weight it carries, and whether
# it was published later. A furnished Reg-FD release and an audited 10-K are
# both "regulator", and they are not equally authoritative.
LEGAL_WEIGHT = {LEGAL_CERTIFIED: 3, LEGAL_FILED: 2, LEGAL_FURNISHED: 1, LEGAL_WEB: 0}

# Items 2.02 (results) and 7.01 (Reg FD) are furnished rather than filed.
_FURNISHED_ITEMS = ("2.02", "7.01")

_PERIODIC_FORMS = ("10-Q", "10-K", "10-Q/A", "10-K/A", "20-F", "40-F")
_AMENDMENT_FORMS = ("8-K/A", "10-Q/A", "10-K/A")

_WS = re.compile(r"\s+")
_PUNCT = re.compile(r"[\u2018\u2019\u201c\u201d'\".,;:()\[\]]")


def classify_origin(doc: SourceDocument) -> str:
    if doc.is_synthetic:
        return OriginClass.SYNTHETIC
    form = (doc.form or "").upper()
    if form in _PERIODIC_FORMS:
        return OriginClass.ISSUER_PERIODIC
    if doc.source_type is SourceType.EXCHANGE:
        return OriginClass.EXCHANGE_NOTICE
    if form.startswith("8-K"):
        # An EX-99 exhibit is the release itself; the body merely furnishes it.
        if re.search(r"ex(?:hibit)?[-_. ]?99|99[-_.]?[12]\.html?$", doc.url, re.I):
            return OriginClass.ISSUER_RELEASE
        return OriginClass.ISSUER_FILING_BODY
    if doc.source_type is SourceType.REGULATOR:
        return OriginClass.REGULATOR_DIRECT
    return OriginClass.ISSUER_RELEASE


def legal_character(doc: SourceDocument) -> str:
    if doc.is_synthetic:
        return LEGAL_WEB
    form = (doc.form or "").upper()
    if form in _PERIODIC_FORMS:
        return LEGAL_CERTIFIED
    if form.startswith("8-K"):
        items = doc.items or ""
        if any(it in items for it in _FURNISHED_ITEMS):
            return LEGAL_FURNISHED
        return LEGAL_FILED
    if doc.source_type in (SourceType.REGULATOR, SourceType.EXCHANGE):
        return LEGAL_FILED
    return LEGAL_WEB


def declaration_fingerprint(quote: str) -> str:
    """Fingerprint the declaration text, not the whole page.

    Whole-page hashes differ because of navigation, headers and rendering, even
    when the declaration is byte-identical. Normalise case, punctuation and
    whitespace so the same release hashes the same wherever it is published.
    """
    t = _PUNCT.sub(" ", (quote or "").lower())
    t = _WS.sub(" ", t).strip()
    if not t:
        return ""
    return hashlib.sha256(t.encode()).hexdigest()[:16]


def declaration_key(amount, pay_date, record_date) -> str:
    """Semantic identity of an announcement: amount + pay date + record date.

    Quote-text hashing proved fragile in practice: the same ExxonMobil release
    on sec.gov and on the issuer site carries different surrounding boilerplate,
    so the extracted sentences differed and the copies looked independent.
    Two documents stating the same amount and the same two dates are stating the
    same declaration, whatever the page furniture around them.

    Deliberately conservative: if two genuinely separate sources happen to state
    identical values they are counted as one origin, which under-claims
    corroboration rather than over-claims it.
    """
    parts = [str(amount or "").strip(), str(pay_date or "").strip(),
             str(record_date or "").strip()]
    if not any(parts):
        return ""
    return hashlib.sha256("|".join(parts).encode()).hexdigest()[:16]


def is_amendment(doc: SourceDocument) -> bool:
    return (doc.form or "").upper() in _AMENDMENT_FORMS


def display_rank(doc: SourceDocument, final: bool = True) -> tuple:
    """Order equally-matched documents for DISPLAY when their values disagree.

    This decides which value a reader sees first. It never decides the verdict:
    any genuine conflict still blocks, whichever document sorts first. Sorting
    is not adjudication, and a better sort must not be able to hide a conflict.

    Keys, strongest first:
      1. finality     -- a pending or conditional statement is a weaker claim
      2. amendment    -- an /A exists precisely to correct the original
      3. legal weight -- certified > filed > furnished > unfiled web
      4. publisher    -- regulator/exchange over an issuer's own page
      5. published_at -- a later statement supersedes an earlier one
    """
    publisher = 1 if doc.source_type in (SourceType.REGULATOR, SourceType.EXCHANGE) else 0
    return (1 if final else 0,
            1 if is_amendment(doc) else 0,
            LEGAL_WEIGHT.get(legal_character(doc), 0),
            publisher,
            doc.published_at or "")


@dataclass
class FieldCorroboration:
    field_name: str
    level: str                       # L0_NONE .. L4_STRONG
    independent_origins: list[str]
    echo_docs: list[str]
    families: list[str]
    # Origins that agree on the standing rate but not on this event's period.
    rate_only_origins: list[str] = field(default_factory=list)


def corroboration_level(evidences: list) -> FieldCorroboration:
    """Grade one field.

    L0 none / L1 single origin / L2 echo only (same fingerprint) /
    L2_RATE second origin agrees on the standing rate, not on this period /
    L3 two origins same authoring family / L4 two different families.

    Derivations never create an origin: they are our own inference, not a source.

    Period discipline: only EXACT-scope evidence counts as an independent origin.
    A second document confirming the standing per-share rate is NOT confirmation
    of this declaration -- rates change. Measured: ExxonMobil's most recent
    reported rate was 1.03 while the declaration under test was 1.07. Counting
    rate agreement as corroboration would have overstated it.
    """
    field = evidences[0].field_name if evidences else ""
    # A fabricated second source must never make a case look corroborated.
    quoted = [e for e in evidences
              if e.method is EvidenceMethod.QUOTATION and not e.is_synthetic]
    if not quoted:
        return FieldCorroboration(field, "L0_NONE" if not evidences else "L1_SINGLE",
                                  [], [], [])

    by_fp: dict[str, list] = {}
    for e in quoted:
        by_fp.setdefault(e.origin_fingerprint or e.doc_id, []).append(e)

    origins = []
    echoes = []
    for fp, group in by_fp.items():
        origins.append(group[0].origin_class)
        if len(group) > 1:
            echoes.extend(e.doc_id for e in group[1:])

    distinct_origins = sorted(set(origins))
    families = sorted({_FAMILY.get(o, o) for o in distinct_origins})

    # Split by whether the evidence is about THIS event.
    exact = [e for e in quoted if getattr(e, "period_scope", "EXACT") == "EXACT"]
    rate = [e for e in quoted if getattr(e, "period_scope", "EXACT") != "EXACT"]
    exact_fp = {e.origin_fingerprint or e.doc_id for e in exact}
    rate_origins = sorted({e.origin_class for e in rate
                           if e.origin_class not in {e2.origin_class for e2 in exact}})

    if len(exact_fp) > 1:
        exact_families = {_FAMILY.get(e.origin_class, e.origin_class) for e in exact}
        level = "L4_STRONG" if len(exact_families) > 1 else "L3_WEAK"
    elif len(by_fp) <= 1:
        level = "L2_ECHO" if len(quoted) > 1 else "L1_SINGLE"
    elif rate_origins:
        # Two documents, but the second only speaks to the standing rate.
        level = "L2_RATE"
    else:
        level = "L3_WEAK" if len(families) == 1 else "L4_STRONG"

    return FieldCorroboration(field, level, distinct_origins, sorted(set(echoes)),
                              families, rate_origins)


LEVEL_ORDER = {"L0_NONE": 0, "L1_SINGLE": 1, "L2_ECHO": 2, "L2_RATE": 2,
               "L3_WEAK": 3, "L4_STRONG": 4}


def case_level(levels: list[str]) -> str:
    """Case level is the MINIMUM over AF-critical fields, not the average."""
    if not levels:
        return "L0_NONE"
    return min(levels, key=lambda x: LEVEL_ORDER.get(x, 0))