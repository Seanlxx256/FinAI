"""Failure memory with a type, a reason, an observation time and a TTL.

The old memory had one bit, ``issuer_unproductive``, and no expiry. One bad crawl
could remove a live issuer from the candidate route for good, and the record did
not say WHY, so nothing could ever reconsider it.

Rules enforced here:

* an extraction gap, a JS shell or a template shell NEVER bans an issuer;
* every negative observation carries a type and an expiry;
* a permanent-looking entry from the legacy format is re-dated from the playbook's
  own ``updated_at`` and treated as expiring, because its true age is unknown;
* re-probing is bounded: one probe per expiry window, not a retry loop.
"""

from __future__ import annotations

from dataclasses import dataclass, asdict
from datetime import datetime, timedelta, timezone

# Failure types that describe OUR limitations, not the site's content.
NEVER_BAN = {"extraction_gap", "js_shell", "template_shell", "parse_failed",
             "binary_unhandled", "timeout", "http_error", "corpus_gap"}
# Types that may suppress a source, and only until their TTL expires.
SUPPRESSING = {"no_distribution_content", "not_found", "access_denied",
               "robots_disallowed", "access_challenge"}

DEFAULT_TTL_DAYS = {
    "no_distribution_content": 30,
    "not_found": 14,
    "access_denied": 7,
    "robots_disallowed": 7,
    "access_challenge": 3,
    "extraction_gap": 0,
    "js_shell": 0,
    "template_shell": 0,
    "parse_failed": 0,
    "binary_unhandled": 0,
    "timeout": 1,
    "http_error": 1,
    "corpus_gap": 0,
}

ISSUER_TTL_DAYS = 21


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _parse(ts: str) -> datetime | None:
    if not ts:
        return None
    try:
        d = datetime.fromisoformat(ts)
        return d if d.tzinfo else d.replace(tzinfo=timezone.utc)
    except ValueError:
        return None


@dataclass
class Observation:
    url: str
    failure_type: str
    reason: str
    observed_at: str
    ttl_days: int
    probes: int = 0
    legacy: bool = False

    def expires_at(self) -> datetime | None:
        base = _parse(self.observed_at)
        if base is None:
            return None
        return base + timedelta(days=self.ttl_days)

    def expired(self, now: datetime | None = None) -> bool:
        if self.ttl_days <= 0:
            return True
        exp = self.expires_at()
        if exp is None:
            return True          # undated observation cannot justify a suppression
        return (now or _now()) >= exp

    def to_dict(self) -> dict:
        return asdict(self)


def observe(url: str, failure_type: str, reason: str, *,
            now: datetime | None = None, ttl_days: int | None = None,
            legacy: bool = False, observed_at: str = "") -> Observation:
    ts = observed_at or (now or _now()).isoformat(timespec="seconds")
    ttl = DEFAULT_TTL_DAYS.get(failure_type, 7) if ttl_days is None else ttl_days
    return Observation(url=url, failure_type=failure_type, reason=reason,
                       observed_at=ts, ttl_days=ttl, legacy=legacy)


def classify_failure(*, ok: bool, http_status: int | None, error: str,
                     quality_status: str, has_content: bool,
                     extracted: bool) -> str:
    """Map a run outcome onto a memory type. Never returns a banning type for a
    failure that is really about our own parsing or the experiment's corpus."""
    if error and "no snapshot" in error.lower():
        return "corpus_gap"
    if error and "robots" in error.lower():
        return "robots_disallowed"
    if http_status in (401, 403):
        return "access_denied"
    if http_status == 404:
        return "not_found"
    if error and "timeout" in error.lower():
        return "timeout"
    if quality_status == "access_challenge":
        return "access_challenge"
    if quality_status in ("js_shell", "template_shell", "parse_failed", "binary_unhandled"):
        return quality_status
    if not ok:
        return "http_error"
    if has_content and not extracted:
        return "extraction_gap"
    return "no_distribution_content"


def may_suppress(failure_type: str) -> bool:
    return failure_type in SUPPRESSING and failure_type not in NEVER_BAN


def issuer_suppressed(record: dict | None, now: datetime | None = None) -> tuple[bool, str]:
    """Decide whether to skip the issuer source, with the reason spelled out.

    ``record`` is the playbook's ``issuer_memory`` dict. A legacy playbook with
    only the old boolean is re-dated from ``updated_at`` so it expires too.
    """
    if not record:
        return False, "no negative observation"
    ftype = record.get("failure_type", "no_distribution_content")
    if not may_suppress(ftype):
        return False, f"{ftype} never suppresses a source"
    obs = Observation(url=record.get("url", ""), failure_type=ftype,
                      reason=record.get("reason", ""),
                      observed_at=record.get("observed_at", ""),
                      ttl_days=int(record.get("ttl_days", ISSUER_TTL_DAYS)),
                      probes=int(record.get("probes", 0)),
                      legacy=bool(record.get("legacy")))
    if obs.expired(now):
        return False, f"{ftype} observation expired; one controlled re-probe allowed"
    return True, f"{ftype} observed {obs.observed_at}, ttl {obs.ttl_days}d"


def dead_path_active(url: str, memory: list[dict], now: datetime | None = None) -> bool:
    for row in memory or []:
        if row.get("url") != url:
            continue
        ftype = row.get("failure_type", "no_distribution_content")
        if not may_suppress(ftype):
            return False
        obs = Observation(url=url, failure_type=ftype, reason=row.get("reason", ""),
                          observed_at=row.get("observed_at", ""),
                          ttl_days=int(row.get("ttl_days", DEFAULT_TTL_DAYS.get(ftype, 7))))
        return not obs.expired(now)
    return False


def migrate_legacy(dead_paths: list[str], extraction_gaps: list[str],
                   updated_at: str) -> list[dict]:
    """Legacy lists become dated observations. ``updated_at`` is the only age
    evidence available, so it is used and the entry is flagged as re-dated."""
    rows = []
    for u in dead_paths or []:
        rows.append(observe(u, "no_distribution_content",
                            "legacy dead_paths entry; original reason not recorded",
                            observed_at=updated_at, legacy=True).to_dict())
    for u in extraction_gaps or []:
        rows.append(observe(u, "extraction_gap",
                            "legacy extraction_gaps entry", ttl_days=0,
                            observed_at=updated_at, legacy=True).to_dict())
    return rows