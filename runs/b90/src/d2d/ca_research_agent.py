"""Generic LLM-guided CA research loop.

A light-weight version of the dividend Observe/Plan/Act path for the 11 CA
families: the model sees a compact document menu, selects the next document to
inspect, then receives only the target action's engine schema and keyword
windows.  Every call returns token usage.
"""
from __future__ import annotations

import json
import re
import time

from .ca_action_spec import ACTION_TYPES
from .ca_agent import ENGINE_STATUSES, parse_engine_response
from .ca_engine_spec import ENGINE_REQUIRED_FIELDS

_TERMS = (
    "dividend", "special", "return of capital", "tax", "stock split", "split",
    "stock dividend", "bonus", "spin", "separation", "merger", "acquisition",
    "repurchase", "buyback", "tender", "rights", "subscription", "delisting",
    "suspension", "exchange ratio", "record date", "payment date", "ex-date",
    "effective date", "distribution",
)


def _compact(text: str, width: int = 520, windows: int = 2) -> str:
    text = re.sub(r"\s+", " ", text or "").strip()
    if not text:
        return ""
    if len(text) <= width * 2:
        return text
    windows_out = []
    low = text.lower()
    for term in _TERMS:
        start = 0
        while len(windows_out) < windows:
            index = low.find(term, start)
            if index < 0:
                break
            left = max(0, index - width // 2)
            right = min(len(text), index + width)
            windows_out.append(text[left:right])
            start = index + len(term)
            break
    if not windows_out:
        windows_out.append(text[: width * 2])
    return " | ".join(windows_out)


def _menu(docs: list[dict], max_docs: int = 8) -> str:
    lines = []
    for index, doc in enumerate(docs[:max_docs]):
        lines.append(
            f"[{index}] {doc.get('form')} {doc.get('filed')} {doc.get('url')}\n"
            f"    {_compact(doc.get('text') or '')}"
        )
    return "\n".join(lines)


def _fields_text(action_type: str) -> str:
    fields = ENGINE_REQUIRED_FIELDS.get(action_type, ())
    return ", ".join(fields) if fields else "(no engine required fields; event detection only)"


def build_plan_prompt(ticker: str, anchor: str, docs: list[dict],
                      predicted: list[dict] | None = None, rule_candidates: list[dict] | None = None) -> str:
    allowed = "\n".join(f"- {a}: {_fields_text(a)}" for a in ACTION_TYPES)
    hints = ""
    if rule_candidates:
        hints = "\nRule hints (may be wrong):\n" + json.dumps(rule_candidates[:6], ensure_ascii=False)
    current = []
    for event in predicted or []:
        action = event.get("action_type")
        if not action:
            continue
        required = ENGINE_REQUIRED_FIELDS.get(action, ())
        statuses = event.get("field_status") or {}
        fields = event.get("fields") or {}
        missing = [name for name in required
                   if statuses.get(name) == "NOT_DISCLOSED_AT_ANNOUNCEMENT"
                   or (name not in fields and name not in statuses)]
        if not missing:
            missing = [name for name in required if name not in fields]
        current.append({"action_type": action, "missing_fields": missing})
    return (
        "You are planning a corporate-action investigation using only the supplied "
        "official documents. Select the next action/document to inspect.\n\n"
        f"Ticker: {ticker}\nAnnouncement date: {anchor}\n"
        f"Already extracted events: {json.dumps(current, ensure_ascii=False)}\n\n"
        f"Allowed action types and engine fields:\n{allowed}\n\n"
        "Return exactly one JSON object:\n"
        '{"actions":[{"action_type":"...", "doc_index":0, '
        '"reason":"what missing evidence this document should answer"}]}\n'
        "Rules:\n"
        "- Select only actions actually supported by the document menu.\n"
        "- A document may contain multiple actions.\n"
        "- If an action was already extracted but still lacks fields, select another "
        "relevant document for that action.\n"
        "- Return {\"actions\": []} when no new action or useful document remains.\n\n"
        f"Document menu:\n{_menu(docs)}" + hints
    )


def build_extract_prompt(ticker: str, anchor: str, action_type: str, doc: dict) -> str:
    fields = ENGINE_REQUIRED_FIELDS.get(action_type, ())
    field_text = "\n".join(f"- {name}" for name in fields)
    return (
        "Extract ONLY one corporate-action event from the supplied official document.\n\n"
        f"Ticker: {ticker}\nAnnouncement date: {anchor}\n"
        f"Action type: {action_type}\n"
        f"Engine required fields:\n{field_text}\n\n"
        "Return exactly one JSON object:\n"
        '{"events":[{"action_type":"' + action_type + '", "fields": {'
        '"field": {"value":"...", "status":"PRESENT|NOT_DISCLOSED_AT_ANNOUNCEMENT|'
        'DERIVED|NOT_APPLICABLE", "quote":"exact sentence", "basis":"..."}}}]}\n\n'
        "Use only the text below. Every PRESENT value must have an exact quote. "
        "Do not use outside knowledge.\n\n"
        f"Document: {doc.get('form')} {doc.get('filed')} {doc.get('url')}\n"
        f"{doc.get('text', '')[:14000]}"
    )


def _complete(events: list[dict]) -> bool:
    if not events:
        return False
    for event in events:
        required = ENGINE_REQUIRED_FIELDS.get(event.get("action_type") or "", ())
        statuses = event.get("field_status") or {}
        for field in required:
            if statuses.get(field) not in {"PRESENT", "DERIVED", "NOT_APPLICABLE"}:
                return False
    return True


def _merge_events(events: list[dict], new_events: list[dict]) -> None:
    by_type = {event["action_type"]: event for event in events}
    for event in new_events:
        target = by_type.get(event["action_type"])
        if target is None:
            events.append(event)
            by_type[event["action_type"]] = event
            continue
        for key, value in (event.get("fields") or {}).items():
            target.setdefault("fields", {}).setdefault(key, value)
        for key, value in (event.get("field_status") or {}).items():
            target.setdefault("field_status", {}).setdefault(key, value)
        for key, value in (event.get("quotes") or {}).items():
            target.setdefault("quotes", {}).setdefault(key, value)


def run_guided_agent(client, ticker: str, anchor: str, docs: list[dict],
                     rule_candidates: list[dict] | None = None,
                     max_rounds: int = 2) -> tuple[list[dict], list[dict], str]:
    """Return events, usage records, and concatenated response text."""
    if not docs:
        return [], [], ""
    events: list[dict] = []
    usages: list[dict] = []
    texts: list[str] = []
    chosen = set()
    for _round in range(max_rounds):
        prompt = build_plan_prompt(ticker, anchor, docs, events, rule_candidates)
        started = time.monotonic()
        response = client.complete(
            system="You are a careful corporate-actions research planner. Return valid JSON.",
            user=prompt, max_output_tokens=1200, timeout=180,
        )
        texts.append(getattr(response, "text", "") or "")
        usages.append({
            "profile": "guided_ca_plan",
            "calls": 1,
            "input_tokens": int(getattr(response, "input_tokens", 0) or 0),
            "output_tokens": int(getattr(response, "output_tokens", 0) or 0),
            "latency_ms": int(getattr(response, "latency_ms", 0) or 0)
            or int((time.monotonic() - started) * 1000),
            "error": getattr(response, "error", "") or "",
            "finish_reason": getattr(response, "finish_reason", "") or "",
            "prompt_chars": len(prompt),
        })
        if getattr(response, "error", ""):
            break
        match = re.search(r"\{.*\}", getattr(response, "text", "") or "", re.S)
        if not match:
            break
        try:
            payload = json.loads(match.group(0))
        except (TypeError, ValueError):
            break
        actions = payload.get("actions") if isinstance(payload, dict) else None
        if not isinstance(actions, list) or not actions:
            break
        progressed = False
        for item in actions[:4]:
            if not isinstance(item, dict):
                continue
            action = str(item.get("action_type") or "").upper()
            if action not in ACTION_TYPES:
                continue
            try:
                doc_index = int(item.get("doc_index"))
            except (TypeError, ValueError):
                continue
            if doc_index < 0 or doc_index >= len(docs):
                continue
            doc = docs[doc_index]
            key = (action, doc_index)
            if key in chosen:
                continue
            chosen.add(key)
            extract_prompt = build_extract_prompt(ticker, anchor, action, doc)
            extract_started = time.monotonic()
            extract_response = client.complete(
                system="You are a careful corporate-actions evidence analyst. Use only the supplied document and return valid JSON.",
                user=extract_prompt, max_output_tokens=8192, timeout=240,
            )
            texts.append(getattr(extract_response, "text", "") or "")
            usages.append({
                "profile": "guided_ca_extract",
                "calls": 1,
                "input_tokens": int(getattr(extract_response, "input_tokens", 0) or 0),
                "output_tokens": int(getattr(extract_response, "output_tokens", 0) or 0),
                "latency_ms": int(getattr(extract_response, "latency_ms", 0) or 0)
                or int((time.monotonic() - extract_started) * 1000),
                "error": getattr(extract_response, "error", "") or "",
                "finish_reason": getattr(extract_response, "finish_reason", "") or "",
                "prompt_chars": len(extract_prompt),
                "action_type": action,
                "doc_index": doc_index,
            })
            if getattr(extract_response, "error", ""):
                continue
            parsed = parse_engine_response(getattr(extract_response, "text", "") or "")
            _merge_events(events, [event for event in parsed if event["action_type"] == action])
            progressed = True
        if not progressed or _complete(events):
            break
    return events, usages, "\n".join(texts)
