"""Offline replay corpus for the LLM-first research runtime.

The corpus exposes the documents captured by a baseline run as a read-only
tool environment.  It is deliberately a *tool* layer: the agent decides which
documents to list/search/read.  The corpus itself never picks an answer or
ranks research paths beyond normal text search.

A live tool adapter can replace this corpus without changing the agent loop:
tools are registered in the same ToolRegistry.
"""
from __future__ import annotations

from dataclasses import dataclass, field
import json
from pathlib import Path
import re
from urllib.parse import urlsplit

from ..model import SourceType
from .state import DocumentRecord

_STOPWORDS = frozenset("""
a an and are as at be by for from has have in into is it its of on or that the
to was were will with within this those these their they them then than as
""".split())


def _tokens(value: str) -> list[str]:
    return [t for t in re.findall(r"[a-z0-9]+", (value or "").lower())
            if len(t) >= 2 and t not in _STOPWORDS]


def _squash(value: str) -> str:
    return re.sub(r"\s+", " ", value or "").strip()


def _source_for(url: str) -> SourceType:
    host = (urlsplit(url).hostname or "").lower()
    if host in {"www.sec.gov", "sec.gov", "data.sec.gov"} or host.endswith(".sec.gov"):
        return SourceType.REGULATOR
    if any(word in host for word in ("nasdaq.com", "nyse.com", "theocc.com", "miaxglobal.com")):
        return SourceType.EXCHANGE
    return SourceType.ISSUER


@dataclass
class CorpusLoadReport:
    case_dir: str
    task_jsons: list[str] = field(default_factory=list)
    documents: int = 0
    skipped: list[str] = field(default_factory=list)
    extra_cache_dirs: list[str] = field(default_factory=list)
    supplemental: list[str] = field(default_factory=list)
    task_input: dict = field(default_factory=dict)
    company_name: str = ""
    cache_dir: str = ""

    def to_dict(self) -> dict:
        return {
            "case_dir": self.case_dir,
            "task_jsons": self.task_jsons,
            "documents": self.documents,
            "skipped": self.skipped,
            "extra_cache_dirs": self.extra_cache_dirs,
            "supplemental": self.supplemental,
            "task_input": self.task_input,
            "company_name": self.company_name,
            "cache_dir": self.cache_dir,
        }


class ReplayCorpus:
    def __init__(self, documents: list[DocumentRecord], *, name: str = "",
                 task_input: dict | None = None, company_name: str = "",
                 load_report: CorpusLoadReport | None = None) -> None:
        self.name = name
        self.task_input = dict(task_input or {})
        self.company_name = company_name
        self.load_report = load_report
        self._documents: dict[str, DocumentRecord] = {}
        for doc in documents:
            if doc.url:
                self._documents[doc.url] = doc

    def __len__(self) -> int:
        return len(self._documents)

    def metadata(self) -> list[dict]:
        return [doc.metadata() for doc in self._documents.values()]

    def urls(self) -> list[str]:
        return list(self._documents)

    def get(self, url: str) -> DocumentRecord | None:
        return self._documents.get(url)

    def list_documents(self, *, form: str = "", date_from: str = "",
                       date_to: str = "", url_contains: str = "") -> list[DocumentRecord]:
        rows = []
        form_n = form.strip().upper()
        needle = url_contains.strip().lower()
        ticker = str(self.task_input.get("ticker") or "").lower()
        company = (self.company_name or "").lower()
        for doc in self._documents.values():
            if form_n and doc.form.strip().upper() != form_n:
                continue
            if date_from and doc.filed and doc.filed < date_from[:10]:
                continue
            if date_to and doc.filed and doc.filed > date_to[:10]:
                continue
            haystack = " ".join((doc.url, doc.title, doc.form, doc.source_type, ticker, company)).lower()
            if needle and needle not in haystack:
                continue
            rows.append(doc)
        return sorted(rows, key=lambda d: (d.filed or "", d.form or "", d.url))

    def search(self, query: str, *, limit: int = 5) -> list[dict]:
        terms = _tokens(query)
        if not terms:
            return []
        matches: list[dict] = []
        for doc in self._documents.values():
            text = doc.text or ""
            low = text.lower()
            title_low = (doc.title or "").lower()
            counts = {term: low.count(term) for term in terms}
            matched = [term for term, count in counts.items() if count]
            if not matched:
                continue
            title_hits = sum(1 for term in terms if term in title_low)
            score = len(matched) * 10 + sum(min(counts[t], 8) for t in matched) + title_hits * 3
            snippets = []
            seen_offsets = set()
            for term in matched:
                start = 0
                while len(snippets) < 2:
                    pos = low.find(term, start)
                    if pos < 0:
                        break
                    lo = max(0, pos - 180)
                    hi = min(len(text), pos + len(term) + 260)
                    coarse = lo // 120
                    if coarse not in seen_offsets:
                        seen_offsets.add(coarse)
                        snippets.append({
                            "offset": lo,
                            "text": _squash(text[lo:hi]),
                            "truncated_before": bool(lo),
                            "truncated_after": bool(hi < len(text)),
                        })
                    start = pos + len(term)
                if len(snippets) >= 2:
                    break
            matches.append({
                "url": doc.url,
                "title": doc.title,
                "form": doc.form,
                "filed": doc.filed,
                "source_type": doc.source_type,
                "score": score,
                "matched_terms": matched,
                "snippets": snippets,
            })
        matches.sort(key=lambda m: (-m["score"], m["filed"] or "", m["url"]))
        return matches[:max(1, min(int(limit), 20))]

    @classmethod
    def from_case_artifacts(
        cls,
        case_dir: str | Path,
        cache_dir: str | Path | None = None,
        *,
        task_json: str | Path | None = None,
        extra_cache_dirs: list[str | Path] | None = None,
    ) -> "ReplayCorpus":
        """Load the documents a baseline run captured for one case.

        This is a replay source, not a claim that the baseline capture is a
        complete search of the world.  The runtime records the replay corpus in
        its run envelope so the limitation is visible in every report.
        """
        from ..net import Fetcher, Recorder

        case_dir = Path(case_dir)
        if task_json is None:
            candidates = sorted((case_dir / "tasks").glob("*.json"))
            if not candidates:
                raise FileNotFoundError(f"no task json found in {case_dir / 'tasks'}")
            task_json = candidates[0]
        task_json = Path(task_json)
        task = json.loads(task_json.read_text(encoding="utf-8"))
        if cache_dir is None:
            cache_dir = case_dir.parents[1] / "cache" if len(case_dir.parents) >= 2 else None
        if cache_dir is None:
            raise FileNotFoundError("cache_dir is required when it cannot be inferred from case_dir")
        cache_dir = Path(cache_dir)
        fetcher = Fetcher(cache_dir, Recorder("agent-replay"), mode="replay", content_parse=True)
        extra_paths = [Path(p) for p in (extra_cache_dirs or [])]
        fetchers = [fetcher]
        for extra_path in extra_paths:
            fetchers.append(Fetcher(
                extra_path, Recorder("agent-replay-supplemental"),
                mode="replay", content_parse=True,
            ))
        company = str(task.get("company_name") or "")
        task_input = dict(task.get("input") or {})
        ticker = str(task_input.get("ticker") or "").upper()
        report = CorpusLoadReport(
            case_dir=str(case_dir), task_jsons=[str(task_json)],
            task_input=task_input, company_name=company, cache_dir=str(cache_dir),
            extra_cache_dirs=[str(path) for path in extra_paths],
        )
        docs: list[DocumentRecord] = []
        seen: set[str] = set()
        for meta in task.get("documents") or []:
            url = str(meta.get("url") or "")
            if not url or url in seen:
                continue
            seen.add(url)
            fetched = None
            used_supplemental = False
            failures: list[str] = []
            for index, active_fetcher in enumerate(fetchers):
                try:
                    candidate = active_fetcher.fetch(
                        url,
                        source_type=_source_for(url),
                        step="agent-replay-read",
                        published_at=str(meta.get("filed") or "") or None,
                        title=f"{meta.get('form') or 'document'} filed {meta.get('filed') or ''}",
                        form=str(meta.get("form") or ""),
                    )
                except Exception as exc:  # source failure is recorded, not hidden
                    failures.append(f"{type(exc).__name__}: {exc}")
                    continue
                if candidate.ok and (candidate.text or "").strip():
                    fetched = candidate
                    used_supplemental = index > 0
                    break
                failures.append(
                    f"HTTP {candidate.http_status}; "
                    f"{candidate.error or candidate.content_quality or 'no text'}")
            if fetched is None:
                report.skipped.append(f"{url}: " + " | ".join(failures))
                continue
            if used_supplemental:
                report.supplemental.append(url)
            headline = _squash(fetched.text)[:150]
            docs.append(DocumentRecord(
                url=url,
                text=fetched.text,
                title=(
                    f"[{ticker}] {headline} — {meta.get('form') or fetched.form or 'document'} "
                    f"filed {meta.get('filed') or fetched.published_at or ''} "
                    f"({(url.rsplit('/', 1)[-1])[:80]})"
                ).strip(" —"),
                form=str(meta.get("form") or fetched.form or ""),
                filed=str(meta.get("filed") or fetched.published_at or ""),
                source_type=_source_for(url).value,
                sha256=fetched.sha256 or str(meta.get("sha256") or ""),
                snapshot_path=fetched.snapshot_path or "",
                content_quality=fetched.content_quality or "",
            ))
        report.documents = len(docs)
        return cls(
            docs,
            name=f"replay:{case_dir.name}",
            task_input=task_input,
            company_name=company,
            load_report=report,
        )
