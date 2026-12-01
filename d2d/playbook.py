"""Per-issuer retrieval playbook: distil a reusable recipe from a successful run.

Motivation
----------
Issuer sites differ wildly. Some are static HTML with a press-release archive,
others are JS-driven Q4/Notified platforms where the homepage exposes no useful
links at all. Rediscovering this on every event wastes requests.

A playbook records what actually worked for an issuer -- which source produced
evidence, which filing forms and exhibit naming convention carried the dividend
text, which IR paths are dead ends -- so the next event for the same issuer
starts from that knowledge instead of from scratch.

This is the concrete "routing improvement" candidate measured by the harness.
"""

import json
from dataclasses import dataclass, field, asdict
from pathlib import Path

from .net import now_iso


@dataclass
class Playbook:
    ticker: str
    issuer_name: str = ""
    cik: int | None = None
    ir_home: str = ""
    preferred_source: str = ""          # REGULATOR | ISSUER
    sec_forms: list[str] = field(default_factory=list)
    sec_window_before: int = 75
    sec_window_after: int = 10
    last_successful_url: str = ""
    productive_paths: list[str] = field(default_factory=list)
    # dead_paths: page genuinely carries no distribution content -> skip forever.
    dead_paths: list[str] = field(default_factory=list)
    # extraction_gaps: page HAS content but our extractor failed -> keep visiting
    # and fix the extractor. Conflating the two permanently skips useful pages.
    extraction_gaps: list[str] = field(default_factory=list)
    issuer_unproductive: bool = False
    # --- P1 failure memory. Typed, dated, expiring. The two legacy lists above
    # are kept so old playbooks still load; they are migrated on read.
    path_memory: list[dict] = field(default_factory=list)
    issuer_memory: dict = field(default_factory=dict)
    successes: int = 0
    failures: int = 0
    total_attempts_on_success: list[int] = field(default_factory=list)
    updated_at: str = ""

    @property
    def mean_attempts(self) -> float:
        if not self.total_attempts_on_success:
            return 0.0
        return sum(self.total_attempts_on_success) / len(self.total_attempts_on_success)


class PlaybookStore:
    def __init__(self, directory: Path):
        self.dir = Path(directory)
        self.dir.mkdir(parents=True, exist_ok=True)

    def _path(self, ticker: str) -> Path:
        return self.dir / f"{ticker.upper()}.json"

    def load(self, ticker: str) -> Playbook | None:
        p = self._path(ticker)
        if not p.exists():
            return None
        try:
            data = json.loads(p.read_text())
        except (OSError, json.JSONDecodeError):
            return None
        known = {f for f in Playbook.__dataclass_fields__}
        pb = Playbook(**{k: v for k, v in data.items() if k in known})
        self._migrate(pb)
        return pb

    @staticmethod
    def _migrate(pb: Playbook) -> None:
        """Give legacy negative memory a type and an expiry, in memory only.

        A legacy record has no observation time. ``updated_at`` is the only age
        evidence available, so it is used and the entry is flagged ``legacy``.
        Nothing is written back until a run saves the playbook.
        """
        from .memory import migrate_legacy, observe, ISSUER_TTL_DAYS
        if not pb.path_memory and (pb.dead_paths or pb.extraction_gaps):
            pb.path_memory = migrate_legacy(pb.dead_paths, pb.extraction_gaps,
                                            pb.updated_at or "")
        if pb.issuer_unproductive and not pb.issuer_memory:
            pb.issuer_memory = observe(
                pb.ir_home or "", "no_distribution_content",
                "legacy issuer_unproductive bit; original reason and date not recorded",
                ttl_days=ISSUER_TTL_DAYS, legacy=True,
                observed_at=pb.updated_at or "").to_dict()

    def save(self, pb: Playbook) -> None:
        pb.updated_at = now_iso()
        self._path(pb.ticker).write_text(json.dumps(asdict(pb), indent=2, ensure_ascii=False))

    def record_success(self, ticker: str, *, issuer_name: str, cik: int | None,
                       ir_home: str, source: str, attempts: int,
                       url: str, forms: list[str] | None = None,
                       dead_paths: list[str] | None = None,
                       extraction_gaps: list[str] | None = None,
                       productive_paths: list[str] | None = None,
                       issuer_unproductive: bool = False,
                       observations: list[dict] | None = None) -> Playbook:
        pb = self.load(ticker) or Playbook(ticker=ticker.upper())
        pb.issuer_name = issuer_name or pb.issuer_name
        pb.cik = cik if cik is not None else pb.cik
        pb.ir_home = ir_home or pb.ir_home
        pb.preferred_source = source
        pb.successes += 1
        pb.total_attempts_on_success.append(attempts)
        pb.last_successful_url = url
        if forms:
            pb.sec_forms = sorted(set(forms))
        if dead_paths:
            pb.dead_paths = sorted(set(pb.dead_paths) | set(dead_paths))[:40]
        if extraction_gaps:
            pb.extraction_gaps = sorted(set(pb.extraction_gaps) | set(extraction_gaps))[:40]
        winners = list(productive_paths or [])
        if source == "ISSUER" and url:
            winners.append(url)
        if winners:
            pb.productive_paths = sorted(set(pb.productive_paths) | set(winners))[:20]
            # A path that once worked is no longer a dead end.
            pb.dead_paths = [u for u in pb.dead_paths if u not in pb.productive_paths]
            pb.extraction_gaps = [u for u in pb.extraction_gaps
                                  if u not in pb.productive_paths]
        pb.issuer_unproductive = issuer_unproductive
        if observations:
            self._merge_observations(pb, observations)
        if not issuer_unproductive:
            pb.issuer_memory = {}
        if winners:
            won = set(winners)
            pb.path_memory = [r for r in pb.path_memory if r.get("url") not in won]
        self.save(pb)
        return pb

    def record_failure(self, ticker: str, *, dead_paths: list[str] | None = None,
                       extraction_gaps: list[str] | None = None,
                       issuer_unproductive: bool = False,
                       observations: list[dict] | None = None,
                       issuer_observation: dict | None = None) -> None:
        pb = self.load(ticker) or Playbook(ticker=ticker.upper())
        pb.failures += 1
        if dead_paths:
            pb.dead_paths = sorted(set(pb.dead_paths) | set(dead_paths))[:40]
        if extraction_gaps:
            pb.extraction_gaps = sorted(set(pb.extraction_gaps) | set(extraction_gaps))[:40]
        if observations:
            self._merge_observations(pb, observations)
        if issuer_observation:
            from .memory import may_suppress
            if may_suppress(issuer_observation.get("failure_type", "")):
                pb.issuer_memory = dict(issuer_observation)
                pb.issuer_unproductive = True
            else:
                # An extractor or rendering limitation must never ban a source.
                pb.issuer_memory = {}
                pb.issuer_unproductive = False
        else:
            pb.issuer_unproductive = pb.issuer_unproductive or issuer_unproductive
        self.save(pb)

    @staticmethod
    def _merge_observations(pb: Playbook, rows: list[dict]) -> None:
        from .memory import may_suppress
        by_url = {r.get("url"): r for r in pb.path_memory}
        for row in rows:
            url = row.get("url")
            if not url:
                continue
            prev = by_url.get(url)
            if prev and not may_suppress(row.get("failure_type", "")):
                # A non-suppressing observation clears an older suppression: the
                # site answered, our reading of it was the problem.
                by_url[url] = row
            elif prev and prev.get("failure_type") == row.get("failure_type"):
                row = {**row, "probes": int(prev.get("probes", 0)) + 1}
                by_url[url] = row
            else:
                by_url[url] = row
        pb.path_memory = sorted(by_url.values(), key=lambda r: r.get("url", ""))[:60]

    def all(self) -> list[Playbook]:
        out = []
        for p in sorted(self.dir.glob("*.json")):
            pb = self.load(p.stem)
            if pb:
                out.append(pb)
        return out