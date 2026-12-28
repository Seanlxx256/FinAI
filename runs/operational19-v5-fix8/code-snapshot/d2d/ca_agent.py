"""One-call LLM agent for an untyped CA task.

The task payload contains only ticker and announcement_date.  Rule candidates
are optional internal hints; the LLM must identify action types and fields from
the supplied official documents.
"""
from __future__ import annotations

import json
import re
import time

from .ca_action_spec import ACTION_TYPES, spec
from .ca_engine_spec import ENGINE_REQUIRED_FIELDS


def _schema_text() -> str:
    lines = []
    for action in ACTION_TYPES:
        item = spec(action)
        text = f"- {action}: " + (", ".join(item.required_fields) or "(no price-impact required fields)")
        if item.conditional_required_fields:
            cond = []
            for gate, values, extra in item.conditional_required_fields:
                cond.append(f"{gate} in {values} -> {', '.join(extra)}")
            text += " | conditional: " + "; ".join(cond)
        lines.append(text)
    return "\n".join(lines)


def build_prompt(ticker: str, anchor: str, docs: list[dict],
                 rule_candidates: list[dict] | None = None, max_docs: int = 5,
                 max_chars: int = 7000) -> str:
    excerpts = []
    for doc in docs[:max_docs]:
        excerpts.append(
            f"--- {doc.get('form')} filed {doc.get('filed')} {doc.get('url')}\n"
            f"{(doc.get('text') or '')[:max_chars]}"
        )
    hints = ""
    if rule_candidates:
        hints = "\nInternal rule candidates (may be incomplete or wrong):\n" + json.dumps(
            rule_candidates[:8], ensure_ascii=False)
    return (
        "You are a Corporate Actions research agent.  The task is identified only "
        "by ticker and announcement date.\n\n"
        f"Ticker: {ticker}\nAnnouncement date: {anchor}\n\n"
        "Identify every corporate action actually disclosed on this date and extract "
        "only facts stated in the supplied official documents.  Never use wires, "
        "third-party summaries, unstated values, or the existence of a ticker/date "
        "as evidence.\n\n"
        "Allowed action types and canonical fields:\n"
        f"{_schema_text()}\n\n"
        "Return exactly one JSON object with this shape:\n"
        '{"events": [{"action_type": "...", "subtype": null, '
        '"fields": {"field": "value"}, "quotes": {"field": "exact source sentence"}}]}\n\n'
        "Rules:\n"
        "- Multiple events are allowed; keep regular and special dividends separate.\n"
        "- Omit a field when the document does not state it; do not invent it.\n"
        "- Prefer exact source sentences in quotes.\n"
        "- If no corporate action is found, return {\"events\": []}.\n"
        "- Do not copy internal rule hints unless the documents support them.\n\n"
        f"Official document excerpts:\n" + "\n\n".join(excerpts) + hints
    )


SYSTEM = (
    "You are a careful corporate-actions evidence analyst. "
    "Use only the supplied first-party documents and return valid JSON."
)


def parse_response(text: str) -> list[dict]:
    raw = (text or "").strip()
    # Accept fenced JSON and surrounding prose.
    if raw.startswith("```"):
        raw = re.sub(r"^```(?:json)?\s*", "", raw, flags=re.I)
        raw = re.sub(r"\s*```$", "", raw)
    match = re.search(r"\{.*\}", raw, re.S)
    if not match:
        return []
    try:
        payload = json.loads(match.group(0))
    except (TypeError, ValueError):
        return []
    events = payload.get("events") if isinstance(payload, dict) else None
    if not isinstance(events, list):
        if isinstance(payload, dict) and payload.get("action_type"):
            events = [payload]
        else:
            return []
    out = []
    for event in events:
        if not isinstance(event, dict):
            continue
        action = str(event.get("action_type") or "").upper()
        if action not in ACTION_TYPES:
            continue
        fields = event.get("fields") if isinstance(event.get("fields"), dict) else {}
        quotes = event.get("quotes") if isinstance(event.get("quotes"), dict) else {}
        # Drop ticker/announcement values that the agent might echo only; keep
        # action-relevant fields.
        fields = {k: v for k, v in fields.items() if k not in ("ticker", "announcement_date")}
        out.append({"action_type": action, "subtype": event.get("subtype"),
                    "fields": fields, "quotes": quotes})
    return out


ENGINE_STATUSES = ("PRESENT", "NOT_DISCLOSED_AT_ANNOUNCEMENT", "DERIVED", "NOT_APPLICABLE")


def _engine_schema_text() -> str:
    lines = []
    for action in ACTION_TYPES:
        fields = ENGINE_REQUIRED_FIELDS.get(action, ())
        label = ", ".join(fields) if fields else "(no engine required fields; event detection only)"
        lines.append(f"- {action}: {label}")
    return "\n".join(lines)


def build_engine_prompt(ticker: str, anchor: str, docs: list[dict],
                        rule_candidates: list[dict] | None = None, max_docs: int = 5,
                        max_chars: int = 7000) -> str:
    excerpts = []
    for doc in docs[:max_docs]:
        excerpts.append(
            f"--- {doc.get('form')} filed {doc.get('filed')} {doc.get('url')}\n"
            f"{(doc.get('text') or '')[:max_chars]}"
        )
    hints = ""
    if rule_candidates:
        hints = "\nInternal rule candidates (may be incomplete or wrong):\n" + json.dumps(
            rule_candidates[:8], ensure_ascii=False)
    return (
        "You are a Corporate Actions research agent for the US market. "
        "The task is identified only by ticker and announcement date.\n\n"
        f"Ticker: {ticker}\nAnnouncement date: {anchor}\nMarket: US\n\n"
        "Identify every corporate action actually disclosed on this date and return "
        "only facts stated in the supplied official documents. Never use wires, "
        "third-party summaries, unstated values, or the existence of a ticker/date "
        "as evidence.\n\n"
        "Allowed action types and engine required fields (US):\n"
        f"{_engine_schema_text()}\n\n"
        "Return exactly one JSON object with this shape:\n"
        '{"events": [{"action_type": "...", "subtype": null, '
        '"fields": {"field": {"value": "value", "status": "PRESENT", '
        '"quote": "exact source sentence"}}}]}\n\n'
        "Rules:\n"
        "- For every required field of the predicted action type, return an entry "
        "with value, status, and quote.\n"
        "- PRESENT: the supplied documents state the value; quote the exact sentence.\n"
        "- NOT_DISCLOSED_AT_ANNOUNCEMENT: the supplied documents do not state it; "
        "set value to null.\n"
        "- DERIVED: only for a value derived from an official rule or an official "
        "date in the documents; include a basis in the field object.\n"
        "- NOT_APPLICABLE: only when the field does not apply to this action "
        "(for example stock consideration fields on a cash-only merger).\n"
        "- Omit a field only when it is not part of the predicted action type.\n"
        "- Multiple events are allowed.\n"
        "- If no corporate action is found, return {\"events\": []}.\n"
        "- Do not copy internal rule hints unless the documents support them.\n\n"
        f"Official document excerpts:\n" + "\n\n".join(excerpts) + hints
    )


def parse_engine_response(text: str) -> list[dict]:
    raw = (text or "").strip()
    if raw.startswith("```"):
        raw = re.sub(r"^```(?:json)?\s*", "", raw, flags=re.I)
        raw = re.sub(r"\s*```$", "", raw)
    match = re.search(r"\{.*\}", raw, re.S)
    if not match:
        return []
    try:
        payload = json.loads(match.group(0))
    except (TypeError, ValueError):
        return []
    events = payload.get("events") if isinstance(payload, dict) else None
    if not isinstance(events, list):
        return []
    out = []
    for event in events:
        if not isinstance(event, dict):
            continue
        action = str(event.get("action_type") or "").upper()
        if action not in ACTION_TYPES:
            continue
        raw_fields = event.get("fields") if isinstance(event.get("fields"), dict) else {}
        fields, statuses, quotes = {}, {}, {}
        for name, item in raw_fields.items():
            if name in ("ticker", "announcement_date"):
                continue
            if isinstance(item, dict):
                value = item.get("value")
                status = str(item.get("status") or "").upper()
                if status not in ENGINE_STATUSES:
                    status = "PRESENT" if value not in (None, "", [], {}) else "NOT_DISCLOSED_AT_ANNOUNCEMENT"
                if item.get("quote"):
                    quotes[name] = item["quote"]
            else:
                value = item
                status = "PRESENT" if value not in (None, "", [], {}) else "NOT_DISCLOSED_AT_ANNOUNCEMENT"
            fields[name] = value
            statuses[name] = status
        # Optional separate status map.
        separate = event.get("field_status")
        if isinstance(separate, dict):
            for name, status in separate.items():
                status = str(status or "").upper()
                if status in ENGINE_STATUSES:
                    statuses[name] = status
        out.append({"action_type": action, "subtype": event.get("subtype"),
                    "fields": fields, "field_status": statuses, "quotes": quotes})
    return out


def run_engine_agent(client, ticker: str, anchor: str, docs: list[dict],
                     rule_candidates: list[dict] | None = None) -> tuple[list[dict], dict, str]:
    prompt = build_engine_prompt(ticker, anchor, docs, rule_candidates=rule_candidates)
    started = time.monotonic()
    response = None
    attempts = 0
    for attempt in range(3):
        attempts = attempt + 1
        response = client.complete(system=SYSTEM, user=prompt, max_output_tokens=8192, timeout=300)
        if not getattr(response, "error", ""):
            break
        if attempt < 2:
            time.sleep(2 + attempt * 3)
    text = getattr(response, "text", "") or ""
    events = parse_engine_response(text)
    tokens_in = int(getattr(response, "input_tokens", 0) or 0)
    tokens_out = int(getattr(response, "output_tokens", 0) or 0)
    latency = int(getattr(response, "latency_ms", 0) or 0) or int((time.monotonic() - started) * 1000)
    usage = {"calls": attempts, "input_tokens": tokens_in, "output_tokens": tokens_out,
             "latency_ms": latency, "response_text": text[:4000],
             "prompt_chars": len(prompt), "attempts": attempts,
             "error": getattr(response, "error", "") or "",
             "finish_reason": getattr(response, "finish_reason", "") or ""}
    return events, usage, text


def run_agent(client, ticker: str, anchor: str, docs: list[dict],
              rule_candidates: list[dict] | None = None) -> tuple[list[dict], dict, str]:
    prompt = build_prompt(ticker, anchor, docs, rule_candidates=rule_candidates)
    started = time.monotonic()
    response = None
    attempts = 0
    for attempt in range(3):
        attempts = attempt + 1
        response = client.complete(system=SYSTEM, user=prompt, max_output_tokens=8192, timeout=300)
        if not getattr(response, "error", ""):
            break
        if attempt < 2:
            time.sleep(2 + attempt * 3)
    text = getattr(response, "text", "") or ""
    events = parse_response(text)
    tokens_in = int(getattr(response, "input_tokens", 0) or 0)
    tokens_out = int(getattr(response, "output_tokens", 0) or 0)
    latency = int(getattr(response, "latency_ms", 0) or 0) or int((time.monotonic() - started) * 1000)
    usage = {"calls": attempts, "input_tokens": tokens_in, "output_tokens": tokens_out,
             "latency_ms": latency, "response_text": text[:4000],
             "prompt_chars": len(prompt), "attempts": attempts,
             "error": getattr(response, "error", "") or "",
             "finish_reason": getattr(response, "finish_reason", "") or ""}
    return events, usage, text
