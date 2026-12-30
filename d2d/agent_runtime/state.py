"""Typed state for the LLM-first CA research runtime.

The agent owns the research path.  These dataclasses only record what it
decided, what it observed, and what the guardrails concluded; nothing in this
module selects a tool, ranks a candidate, or fills a field.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
import hashlib
import json
from typing import Any

RUNTIME_VERSION = "ca-agent-runtime-v4"
PROMPT_VERSION = "ca-agent-prompt-v15"

RESEARCHING = "RESEARCHING"
REVIEW_REQUIRED = "REVIEW_REQUIRED"
ESCALATED = "ESCALATED"

CLAIM_STATUSES = (
    "PRESENT",
    "DERIVED",
    "NOT_DISCLOSED_AT_ANNOUNCEMENT",
    "NOT_APPLICABLE",
    "UNRESOLVED",
)

_STATUS_ALIASES = {
    "PRESENT": "PRESENT",
    "EXPLICIT": "PRESENT",
    "DERIVED": "DERIVED",
    "NOT_DISCLOSED": "NOT_DISCLOSED_AT_ANNOUNCEMENT",
    "NOT_DISCLOSED_AT_ANNOUNCEMENT": "NOT_DISCLOSED_AT_ANNOUNCEMENT",
    "UNDISCLOSED": "NOT_DISCLOSED_AT_ANNOUNCEMENT",
    "NOT_APPLICABLE": "NOT_APPLICABLE",
    "N/A": "NOT_APPLICABLE",
    "UNRESOLVED": "UNRESOLVED",
    "MISSING": "UNRESOLVED",
    "UNKNOWN": "UNRESOLVED",
}


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def sha256_text(value: str) -> str:
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


class ProtocolError(ValueError):
    """The model response did not follow the research protocol."""


def _empty(value: Any) -> bool:
    return value is None or value == "" or value == [] or value == {}


@dataclass(frozen=True)
class Budget:
    max_steps: int = 12
    max_model_calls: int = 12
    max_tool_calls: int = 10
    max_total_input_tokens: int = 200_000
    max_total_output_tokens: int = 32_000
    max_total_tokens: int = 0  # input + output cap; 0 disables (baseline-equality runs use 60k)
    max_seconds: float = 300.0

    def to_dict(self) -> dict:
        return {
            "max_steps": self.max_steps,
            "max_model_calls": self.max_model_calls,
            "max_tool_calls": self.max_tool_calls,
            "max_total_input_tokens": self.max_total_input_tokens,
            "max_total_output_tokens": self.max_total_output_tokens,
            "max_total_tokens": self.max_total_tokens,
            "max_seconds": self.max_seconds,
        }


@dataclass
class DocumentRecord:
    url: str
    text: str = ""
    title: str = ""
    form: str = ""
    filed: str = ""
    source_type: str = ""
    sha256: str = ""
    snapshot_path: str = ""
    content_quality: str = ""

    def metadata(self) -> dict:
        return {
            "url": self.url,
            "title": self.title,
            "form": self.form,
            "filed": self.filed,
            "source_type": self.source_type,
            "sha256": self.sha256,
            "snapshot_path": self.snapshot_path,
            "content_quality": self.content_quality,
            "chars": len(self.text),
        }

    def to_dict(self, *, include_text: bool = False) -> dict:
        row = self.metadata()
        if include_text:
            row["text"] = self.text
        return row


@dataclass
class Claim:
    field: str
    status: str = "UNRESOLVED"
    value: Any = None
    quote: str = ""
    document_url: str = ""
    basis: str = ""
    note: str = ""
    span: list[int] | None = None

    def to_dict(self) -> dict:
        return {
            "field": self.field,
            "status": self.status,
            "value": self.value,
            "quote": self.quote,
            "document_url": self.document_url,
            "basis": self.basis,
            "note": self.note,
            "span": self.span,
        }

    @classmethod
    def from_raw(cls, name: str, raw: Any) -> "Claim":
        if not isinstance(raw, dict):
            raise ProtocolError(
                f"field {name!r} must be an object with status/value/quote/document_url")
        status_raw = raw.get("status")
        if not isinstance(status_raw, str) or not status_raw.strip():
            raise ProtocolError(f"field {name!r} is missing its status")
        status = _STATUS_ALIASES.get(status_raw.strip().upper())
        if status is None:
            raise ProtocolError(
                f"field {name!r} has unsupported status {status_raw!r}; "
                f"allowed: {', '.join(CLAIM_STATUSES)}")
        quote = raw.get("quote") or ""
        document_url = raw.get("document_url") or raw.get("source_url") or ""
        if quote is not None and not isinstance(quote, str):
            quote = str(quote)
        if document_url is not None and not isinstance(document_url, str):
            document_url = str(document_url)
        span = raw.get("span")
        if span is not None:
            if (not isinstance(span, list) or len(span) != 2
                    or not all(isinstance(x, int) for x in span)
                    or not 0 <= span[0] <= span[1]):
                raise ProtocolError(f"field {name!r} has an invalid span")
        note = raw.get("note") or ""
        basis = raw.get("basis") or ""
        return cls(
            field=name,
            status=status,
            value=raw.get("value"),
            quote=quote.strip() if isinstance(quote, str) else "",
            document_url=document_url.strip() if isinstance(document_url, str) else "",
            basis=basis.strip() if isinstance(basis, str) else str(basis),
            note=note.strip() if isinstance(note, str) else str(note),
            span=span,
        )


@dataclass
class EventProposal:
    action_type: str
    fields: dict[str, Claim] = field(default_factory=dict)
    summary: str = ""

    def values(self) -> dict[str, Any]:
        return {
            name: claim.value
            for name, claim in self.fields.items()
            if claim.status in ("PRESENT", "DERIVED") and not _empty(claim.value)
        }

    def to_dict(self) -> dict:
        return {
            "action_type": self.action_type,
            "summary": self.summary,
            "fields": {name: claim.to_dict() for name, claim in self.fields.items()},
        }

    @classmethod
    def from_raw(cls, raw: Any) -> "EventProposal":
        if not isinstance(raw, dict):
            raise ProtocolError("each event must be an object")
        action = raw.get("action_type")
        if not isinstance(action, str) or not action.strip():
            raise ProtocolError("each event must have a non-empty action_type")
        fields_raw = raw.get("fields")
        if not isinstance(fields_raw, dict):
            raise ProtocolError("each event must have a fields object")
        fields = {}
        for name, claim_raw in fields_raw.items():
            if not isinstance(name, str) or not name.strip():
                raise ProtocolError("field names must be non-empty strings")
            fields[name.strip()] = Claim.from_raw(name.strip(), claim_raw)
        return cls(
            action_type=action.strip().upper(),
            fields=fields,
            summary=str(raw.get("summary") or ""),
        )


def parse_event_proposals(raw: Any) -> list[EventProposal]:
    if raw is None:
        return []
    if not isinstance(raw, list):
        raise ProtocolError("events must be a list")
    return [EventProposal.from_raw(item) for item in raw]


@dataclass
class GuardrailIssue:
    code: str
    message: str
    field: str = ""
    action_type: str = ""
    severity: str = "error"
    suggested_quote: str = ""
    suggested_document_url: str = ""

    def to_dict(self) -> dict:
        data = {
            "code": self.code,
            "message": self.message,
            "field": self.field,
            "action_type": self.action_type,
            "severity": self.severity,
        }
        if self.suggested_quote:
            data["suggested_quote"] = self.suggested_quote
        if self.suggested_document_url:
            data["suggested_document_url"] = self.suggested_document_url
        return data


@dataclass
class GuardrailReport:
    ok: bool = False
    errors: list[GuardrailIssue] = field(default_factory=list)
    warnings: list[GuardrailIssue] = field(default_factory=list)
    metrics: dict = field(default_factory=dict)
    checked_events: int = 0

    def to_dict(self) -> dict:
        return {
            "ok": self.ok,
            "checked_events": self.checked_events,
            "errors": [i.to_dict() for i in self.errors],
            "warnings": [i.to_dict() for i in self.warnings],
            "metrics": self.metrics,
        }


@dataclass
class ResearchState:
    input: dict
    goal: str = ""
    region: str = "US"
    plan: list[str] = field(default_factory=list)
    hypotheses: list[str] = field(default_factory=list)
    status: str = RESEARCHING
    stop_reason: str = ""
    step: int = 0
    model_calls: int = 0
    tool_calls: int = 0
    input_tokens: int = 0
    output_tokens: int = 0
    started_at: str = ""
    elapsed_s: float = 0.0
    documents: dict[str, DocumentRecord] = field(default_factory=dict)
    tool_history: list[dict] = field(default_factory=list)
    observations: list[dict] = field(default_factory=list)
    guardrail_feedback: dict | None = None
    guardrail_history: list[dict] = field(default_factory=list)
    finish_attempts: list[dict] = field(default_factory=list)
    last_finish_events: list[EventProposal] = field(default_factory=list)
    final_events: list[EventProposal] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)
    invalid_outputs: int = 0
    prompt_chars_total: int = 0
    last_prompt_chars: int = 0

    def record_model(self, response: Any, elapsed: float | None = None) -> None:
        self.model_calls += 1
        self.input_tokens += int(getattr(response, "input_tokens", 0) or 0)
        self.output_tokens += int(getattr(response, "output_tokens", 0) or 0)
        if elapsed is not None:
            self.elapsed_s = round(max(self.elapsed_s, elapsed), 3)

    def add_document(self, doc: DocumentRecord) -> None:
        if not doc.url:
            return
        existing = self.documents.get(doc.url)
        if existing is None or (not existing.text and doc.text):
            self.documents[doc.url] = doc

    def add_tool_call(self, record: dict) -> None:
        self.tool_calls += 1
        self.tool_history.append(record)

    def add_observation(self, observation: dict) -> None:
        self.observations.append(observation)

    def to_dict(self, *, include_document_text: bool = False) -> dict:
        return {
            "input": self.input,
            "goal": self.goal,
            "region": self.region,
            "plan": self.plan,
            "hypotheses": self.hypotheses,
            "status": self.status,
            "stop_reason": self.stop_reason,
            "step": self.step,
            "model_calls": self.model_calls,
            "tool_calls": self.tool_calls,
            "input_tokens": self.input_tokens,
            "output_tokens": self.output_tokens,
            "started_at": self.started_at,
            "elapsed_s": self.elapsed_s,
            "documents": {
                url: doc.to_dict(include_text=include_document_text)
                for url, doc in self.documents.items()
            },
            "tool_history": list(self.tool_history),
            "guardrail_feedback": self.guardrail_feedback,
            "guardrail_history": list(self.guardrail_history),
            "finish_attempts": list(self.finish_attempts),
            "final_events": [e.to_dict() for e in self.final_events],
            "last_finish_events": [e.to_dict() for e in self.last_finish_events],
            "errors": list(self.errors),
            "invalid_outputs": self.invalid_outputs,
            "prompt_chars_total": self.prompt_chars_total,
            "last_prompt_chars": self.last_prompt_chars,
        }


def make_envelope(
    *,
    run_id: str,
    input: dict,
    model_id: str,
    budgets: Budget,
    tool_versions: dict[str, str],
    guardrail_version: str,
    code_commit: str = "",
    region: str = "US",
    source_policy: dict | None = None,
) -> dict:
    envelope = {
        "schema_version": RUNTIME_VERSION,
        "run_id": run_id,
        "created_at": utc_now(),
        "runtime_version": RUNTIME_VERSION,
        "prompt_version": PROMPT_VERSION,
        "guardrail_version": guardrail_version,
        "model_id": model_id,
        "code_commit": code_commit,
        "input": dict(input),
        "region": region,
        "budgets": budgets.to_dict(),
        "tool_versions": dict(tool_versions),
        "source_policy": dict(source_policy or {}),
    }
    canonical = json.dumps(envelope, sort_keys=True, ensure_ascii=True,
                           separators=(",", ":"), default=str)
    envelope["config_hash"] = sha256_text(canonical)
    return envelope
