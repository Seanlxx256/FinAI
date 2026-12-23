"""Sanitised task loading and scoring for the all-CA benchmark.

The agent-facing task deliberately contains only ticker and announcement date.
Ground-truth action type, fields and source URLs are loaded by the evaluator
after predictions are produced.
"""
from __future__ import annotations

import json
import re
from dataclasses import dataclass
from datetime import date
from decimal import Decimal, InvalidOperation
from pathlib import Path
from typing import Iterable

from .ca_action_spec import required_fields_for_reference


@dataclass(frozen=True)
class BenchmarkTask:
    task_id: str
    ticker: str
    announcement_date: str
    cohort: str
    reference_ids: tuple[str, ...] = ()

    def as_input(self) -> dict:
        return {"task_id": self.task_id, "ticker": self.ticker,
                "announcement_date": self.announcement_date}


def load_references(path: str | Path) -> list[dict]:
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    return list(data.get("references") or [])


def build_tasks(references: Iterable[dict]) -> list[BenchmarkTask]:
    """Strip all answer-side fields from the reference before the agent sees it."""
    tasks = []
    for index, ref in enumerate(references):
        source = ref.get("source") or {}
        cohort = "legacy_regular_dividend" if source.get("source_type") == "legacy_groundtruth_db" else "source_backed"
        # Do not use the GT reference id as the task id: it contains the action
        # type (e.g. CA-stock_split_reverse-01), which would leak the label.
        tasks.append(BenchmarkTask(
            task_id=f"ca-{index:04d}",
            ticker=str(ref["ticker"]).upper(),
            announcement_date=str(ref["announcement_date"]),
            cohort=cohort,
            reference_ids=(str(ref["reference_id"]),),
        ))
    return tasks


def build_pair_tasks(references: Iterable[dict]) -> list[BenchmarkTask]:
    """One task per unique ticker/date; a task may own several references.

    This is the task shape used for engine validation.  It prevents the same
    ticker/date input being sent twice when two distinct events share a date
    (for example GE HealthCare and GE Vernova spin-offs).
    """
    refs = list(references)
    groups: dict[tuple[str, str], list[dict]] = {}
    for ref in refs:
        key = (str(ref["ticker"]).upper(), str(ref["announcement_date"]))
        groups.setdefault(key, []).append(ref)
    tasks = []
    for index, ((ticker, day), group) in enumerate(groups.items()):
        legacy = [(r.get("source") or {}).get("source_type") == "legacy_groundtruth_db"
                  for r in group]
        cohort = ("legacy_regular_dividend" if all(legacy)
                  else "source_backed" if not any(legacy) else "mixed")
        tasks.append(BenchmarkTask(
            task_id=f"ca-{index:04d}",
            ticker=ticker,
            announcement_date=day,
            cohort=cohort,
            reference_ids=tuple(str(r["reference_id"]) for r in group),
        ))
    return tasks


def _parse_number(value) -> Decimal | None:
    if isinstance(value, bool) or value is None:
        return None
    if isinstance(value, (int, float, Decimal)):
        try:
            return Decimal(str(value))
        except InvalidOperation:
            return None
    text = str(value).strip().lower().replace(",", "")
    # Treat "5 million" / "$5.0 billion" as a number when possible.
    m = re.search(r"-?\d+(?:\.\d+)?", text)
    if not m:
        return None
    try:
        number = Decimal(m.group(0))
    except InvalidOperation:
        return None
    scale = 1_000_000_000 if "billion" in text or " bn" in f" {text}" else (
        1_000_000 if "million" in text or " mn" in f" {text}" else 1)
    return number * scale


def _date(value) -> str | None:
    if not value:
        return None
    text = str(value).strip()
    try:
        return date.fromisoformat(text).isoformat()
    except ValueError:
        return text


def _norm_text(value) -> str:
    text = str(value or "").lower().replace("–", "-").replace("—", "-")
    text = re.sub(r"[^a-z0-9$%.:\-]+", " ", text)
    return re.sub(r"\s+", " ", text).strip()


def _norm_ratio(value) -> str:
    if isinstance(value, dict) and "new" in value and "old" in value:
        return f"{value['new']}-for-{value['old']}"
    text = _norm_text(value)
    # "0.0056 shares of common stock per share of common stock" == "0.0056 shares per share"
    text = re.sub(r"\bof\s+(?:common|preferred|ordinary|capital)\s+(?:stock|shares)\b", "", text)
    text = re.sub(r"\s+", " ", text).strip()
    m = re.search(r"(\d+)\s*(?:-\s*)?(?:for|to)\s*(?:-\s*)?(\d+)", text)
    if m:
        return f"{int(m.group(1))}-for-{int(m.group(2))}"
    return text


_RATIO_WORDS = {
    "zero": 0, "one": 1, "two": 2, "three": 3, "four": 4, "five": 5,
    "six": 6, "seven": 7, "eight": 8, "nine": 9, "ten": 10,
    "eleven": 11, "twelve": 12, "fifteen": 15, "twenty": 20,
    "twenty five": 25, "twenty-five": 25,
}


def _ratio_number(value) -> Decimal | None:
    if isinstance(value, bool) or value is None:
        return None
    if isinstance(value, (int, float, Decimal)):
        try:
            return Decimal(str(value))
        except InvalidOperation:
            return None
    text = str(value).strip().lower().replace(",", "")
    if text in _RATIO_WORDS:
        return Decimal(_RATIO_WORDS[text])
    if re.fullmatch(r"\d+(?:\.\d+)?", text):
        try:
            return Decimal(text)
        except InvalidOperation:
            return None
    return None


def _stock_rate_pair(value):
    """Return (child, parent) for both GT dict shapes and narrative ratios."""
    if isinstance(value, dict):
        for child_key, parent_key in (("child", "parent"), ("new", "old")):
            if child_key in value and parent_key in value:
                child = _ratio_number(value.get(child_key))
                parent = _ratio_number(value.get(parent_key))
                if child is not None and parent is not None and parent > 0:
                    return child, parent
        return None
    if not isinstance(value, str):
        return None
    text = value.strip()
    number = r"(?:\d+(?:\.\d+)?|zero|one|two|three|four|five|six|seven|eight|nine|ten|eleven|twelve|fifteen|twenty(?:[- ]five)?)"
    # Canonical short forms: "1:2", "1-for-2", "1 for 2", "1 to 2".
    match = re.search(r"(?<![\d.])(" + number + r")\s*(?::|-?for-?|to)\s*(" + number + r")\b", text, re.I)
    if match:
        child, parent = _ratio_number(match.group(1)), _ratio_number(match.group(2))
        if child is not None and parent is not None and parent > 0:
            return child, parent
    # Narrative forms: "one share of X for every four shares of Y".
    match = re.search(
        r"(?<![\d.])(" + number + r")\s+(?:[A-Za-z0-9.&'’-]+\s+){0,8}?shares?\b"
        r"[^.;]{0,140}?\bfor\s+(?:every|each)\s+"
        r"(?:(" + number + r")\s+)?(?:[A-Za-z0-9.&'’-]+\s+){0,5}?shares?\b",
        text, re.I,
    )
    if match:
        child = _ratio_number(match.group(1))
        parent = _ratio_number(match.group(2)) if match.group(2) else Decimal(1)
        if child is not None and parent is not None and parent > 0:
            return child, parent
    return None


def _stock_rate_matches(expected, predicted) -> bool:
    left, right = _stock_rate_pair(expected), _stock_rate_pair(predicted)
    if left is not None and right is not None:
        return left[0] * right[1] == right[0] * left[1]
    if isinstance(expected, str) and isinstance(predicted, str):
        return _norm_text(expected) == _norm_text(predicted)
    return False


def _approx_percent_match(left, right) -> bool:
    """GT may describe an explicitly approximate percentage: 'approx. 9%' vs '9%'."""
    def one(a, b):
        if not isinstance(a, str) or not isinstance(b, str):
            return False
        m = re.search(r"approx(?:imately)?\.?\s*(\d+(?:\.\d+)?)\s*%", a, re.I)
        n = re.fullmatch(r"\s*(\d+(?:\.\d+)?)\s*%\s*", b)
        return bool(m and n and abs(float(m.group(1)) - float(n.group(1))) < 1e-9)
    return one(left, right) or one(right, left)


def _norm_money(value) -> Decimal | None:
    return _parse_number(value)


def _name_match(a, b) -> bool:
    left, right = _norm_text(a), _norm_text(b)
    if not left or not right:
        return False
    if left == right or left in right or right in left:
        return True
    lt = {w for w in left.split() if len(w) > 2}
    rt = {w for w in right.split() if len(w) > 2}
    return bool(lt & rt)


_MONEY_FIELDS = {"amount_per_share", "cash_per_share",
                 "authorization_amount", "subscription_price", "price_range"}
_DATE_FIELDS = {"record_date", "ex_date", "payment_date", "distribution_date",
                "effective_date", "last_trading_date", "completion_date",
                "suspension_start", "suspension_end", "subscription_period",
                "expiration_date", "announcement_date", "declaration_date"}
_NAME_FIELDS = {"ticker", "parent", "subsidiary", "acquirer", "target",
                "security", "exchange", "market", "security_issued", "share_class"}


def field_matches(field: str, expected, predicted) -> bool:
    """A deliberately small, auditable normaliser for the benchmark fields."""
    if expected is None or predicted is None:
        return False
    if isinstance(expected, bool):
        return bool(expected) == bool(predicted) if isinstance(predicted, bool) else \
            str(expected).lower() == str(predicted).lower()
    if field == "stock_rate":
        return _stock_rate_matches(expected, predicted)
    if isinstance(expected, dict):
        if isinstance(predicted, str) and field in ("split_ratio", "distribution_ratio"):
            return (_norm_ratio(expected) == _norm_ratio(predicted)
                    or _approx_percent_match(str(expected), predicted))
        if not isinstance(predicted, dict):
            return False
        if set(expected) != set(predicted):
            return False
        return all(field_matches(k, expected[k], predicted[k]) for k in expected)
    if field in ("split_ratio", "distribution_ratio", "price_range"):
        if isinstance(expected, dict) and isinstance(predicted, dict):
            return all(str(expected.get(k)).strip() == str(predicted.get(k)).strip()
                       for k in expected)
        return (_norm_ratio(expected) == _norm_ratio(predicted)
                or (field != "price_range" and _approx_percent_match(str(expected), str(predicted))))
    if field in _DATE_FIELDS:
        return _date(expected) == _date(predicted)
    if field in _MONEY_FIELDS:
        left, right = _norm_money(expected), _norm_money(predicted)
        if left is not None and right is not None:
            return abs(left - right) <= max(Decimal("0.0001"), abs(left) * Decimal("0.02"))
    if field in _NAME_FIELDS:
        return _name_match(expected, predicted)
    return _norm_text(expected) == _norm_text(predicted) or \
        _norm_text(expected) in _norm_text(predicted) or \
        _norm_text(predicted) in _norm_text(expected)


def _select_prediction(ref: dict, predictions: list[dict]) -> tuple[dict | None, list[dict]]:
    expected_type = str(ref.get("action_type", "")).upper()
    candidates = [p for p in predictions
                  if str(p.get("action_type", "")).upper() == expected_type]
    if not candidates:
        return None, predictions
    # Prefer a prediction that also agrees on subtype when the reference has one.
    subtype = (ref.get("subtype") or "").lower()
    if subtype:
        same = [p for p in candidates if str(p.get("subtype") or "").lower() == subtype]
        candidates = same or candidates

    def score(p):
        fields = ref.get("required_fields") or {}
        names = required_fields_for_reference(str(ref.get("action_type") or ""), fields)
        return sum(1 for k in names
                   if fields.get(k) not in (None, "", [], {})
                   and field_matches(k, fields[k], (p.get("fields") or {}).get(k)))

    return max(candidates, key=score), predictions


def evaluate_reference(ref: dict, predictions: list[dict]) -> dict:
    """Score one reference against a prediction list.

    Fields absent from the frozen reference are not required.  This is
    important for first-announcement references where a later date or ratio was
    not yet disclosed.
    """
    prediction, all_predictions = _select_prediction(ref, predictions)
    all_fields = ref.get("required_fields") or {}
    minimal_names = required_fields_for_reference(str(ref.get("action_type") or ""), all_fields)
    gt_not_disclosed_fields = tuple(
        k for k in minimal_names if all_fields.get(k) in (None, "", [], {}))
    expected = {k: all_fields.get(k) for k in minimal_names
                if all_fields.get(k) not in (None, "", [], {})}
    full_expected = {k: v for k, v in all_fields.items()
                     if v not in (None, "", [], {})}
    predicted_fields = ((prediction or {}).get("fields") or {})
    details = {}
    for field, value in expected.items():
        got = predicted_fields.get(field)
        details[field] = {"expected": value, "predicted": got,
                          "ok": field_matches(field, value, got) if got is not None else False}
    hits = sum(item["ok"] for item in details.values())
    total = len(details)
    full_hits = sum(1 for field, value in full_expected.items()
                    if field_matches(field, value, predicted_fields.get(field))
                    if predicted_fields.get(field) is not None)
    return {
        "task_id": ref.get("reference_id"),
        "cohort": "legacy_regular_dividend"
        if (ref.get("source") or {}).get("source_type") == "legacy_groundtruth_db"
        else "source_backed",
        "action_type": ref.get("action_type"),
        "ticker": ref.get("ticker"),
        "announcement_date": ref.get("announcement_date"),
        "event_found": prediction is not None,
        "prediction_count": len(all_predictions),
        "minimal_required_fields": minimal_names,
        "gt_not_disclosed_fields": gt_not_disclosed_fields,
        "field_status": {field: ("expected" if field in expected else
                                 "not_disclosed_at_first_announcement")
                         for field in minimal_names},
        "fields_hit": hits,
        "fields_total": total,
        "field_accuracy": (hits / total) if total else None,
        "field_scoreable": total > 0,
        "full_fields_hit": full_hits,
        "full_fields_total": len(full_expected),
        "fields": details,
        "predicted_action_type": (prediction or {}).get("action_type"),
        "predicted_subtype": (prediction or {}).get("subtype"),
    }


def evaluate_dataset(references: Iterable[dict], predictions_by_task: dict[str, list[dict]],
                     task_ids: Iterable[str] | None = None) -> dict:
    refs = list(references)
    ids = list(task_ids) if task_ids is not None else [str(r["reference_id"]) for r in refs]
    if len(ids) != len(refs):
        raise ValueError("task_ids must align with references")
    rows = []
    for ref, task_id in zip(refs, ids):
        rows.append(evaluate_reference(ref, predictions_by_task.get(task_id, [])))
    by_type: dict[str, dict] = {}
    for row in rows:
        bucket = by_type.setdefault(row["action_type"], {
            "events": 0, "event_found": 0, "fields_hit": 0, "fields_total": 0,
            "field_scored_events": 0,
        })
        bucket["events"] += 1
        bucket["event_found"] += int(row["event_found"])
        bucket["fields_hit"] += row["fields_hit"]
        bucket["fields_total"] += row["fields_total"]
        bucket["field_scored_events"] += int(row["fields_total"] > 0)
    for bucket in by_type.values():
        bucket["event_recall"] = bucket["event_found"] / bucket["events"] if bucket["events"] else 0
        bucket["field_accuracy"] = (bucket["fields_hit"] / bucket["fields_total"]
                                    if bucket["fields_total"] else None)
    return {
        "overall": {
            "events": len(rows),
            "event_found": sum(int(r["event_found"]) for r in rows),
            "event_recall": sum(int(r["event_found"]) for r in rows) / len(rows) if rows else 0,
            "fields_hit": sum(r["fields_hit"] for r in rows),
            "fields_total": sum(r["fields_total"] for r in rows),
            "field_scored_events": sum(1 for r in rows if r["fields_total"] > 0),
            "field_accuracy": (sum(r["fields_hit"] for r in rows) /
                               sum(r["fields_total"] for r in rows))
            if sum(r["fields_total"] for r in rows) else None,
        },
        "by_action_type": by_type,
        "references": rows,
    }
