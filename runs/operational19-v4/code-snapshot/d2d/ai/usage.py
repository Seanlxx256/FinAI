"""Durable, project-wide accounting at the real model transport and local cache boundaries."""
from collections import Counter, defaultdict
from contextlib import closing, contextmanager
from contextvars import ContextVar
from datetime import date, datetime, time, timedelta, timezone
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
import hashlib
import json
import os
from pathlib import Path
import sqlite3
from uuid import uuid4
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parents[2]
ENV_DB = "CA_EVIDENCE_MODEL_USAGE_DB"
ENV_PRICES = "CA_EVIDENCE_MODEL_PRICES"
_CONTEXT = ContextVar("model_attribution", default={})
_SCHEMA = """
CREATE TABLE IF NOT EXISTS llm_event (
    id TEXT PRIMARY KEY, started TEXT NOT NULL, finished TEXT, task TEXT NOT NULL,
    task_id TEXT, tickers TEXT NOT NULL, document_id TEXT, operation TEXT NOT NULL,
    attempt INTEGER NOT NULL, retry_of TEXT, origin_id TEXT, request_hash TEXT NOT NULL,
    provider TEXT NOT NULL, requested_model TEXT NOT NULL, returned_model TEXT, service_tier TEXT,
    state TEXT NOT NULL, basis TEXT NOT NULL, input_tokens INTEGER, output_tokens INTEGER,
    input_basis TEXT, output_basis TEXT,
    cached_input_tokens INTEGER, input_estimate INTEGER, output_limit INTEGER, latency_ms INTEGER,
    error_kind TEXT, cache_layer TEXT, price_version TEXT, rate TEXT, cost_nusd INTEGER
);
CREATE INDEX IF NOT EXISTS llm_event_time ON llm_event(started);
CREATE INDEX IF NOT EXISTS llm_event_operation ON llm_event(operation);
"""


def db_path():
    return Path(os.environ.get(ENV_DB) or ROOT / "runs/model-local/llm-usage.sqlite")


def utcnow():
    return datetime.now(timezone.utc).isoformat(timespec="microseconds")


@contextmanager
def scope(**values):
    """Stack task, document and retry attribution without modifying provider prompts."""
    token = _CONTEXT.set({**_CONTEXT.get(), **values})
    try:
        yield
    finally:
        _CONTEXT.reset(token)


def new_id():
    return uuid4().hex


def request_hash(*parts):
    return hashlib.sha256(json.dumps(parts, separators=(",", ":")).encode()).hexdigest()


def read_prices(path):
    raw = json.loads(Path(path).read_text())
    if raw["currency"] != "USD" or not isinstance(raw["version"], str) or not raw["version"]:
        raise ValueError("invalid USD model price table")
    rates = {}
    for entry in raw["rates"]:
        values = entry["usd_per_million"]
        for name in ("input", "cached_input", "output"):
            try:
                value = Decimal(str(values[name]))
            except InvalidOperation as exc:
                raise ValueError("invalid model price") from exc
            if not value.is_finite() or value < 0:
                raise ValueError("invalid model price")
        for model in entry["models"]:
            key = (entry["host"], model, entry["tier"])
            if key in rates:
                raise ValueError("duplicate model price")
            rates[key] = values
    return raw["version"], rates


class UsageStore:
    def __init__(self, provider, model, path=None, prices=None):
        self.provider = provider
        self.model = model
        self.path = Path(path) if path else db_path()
        self.prices = Path(prices or os.environ.get(ENV_PRICES) or ROOT / "data/model-prices.json")

    @contextmanager
    def connect(self):
        self.path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        os.close(os.open(self.path, os.O_CREAT | os.O_WRONLY, 0o600))
        with closing(sqlite3.connect(self.path, timeout=10)) as db, db:
            db.executescript(_SCHEMA)
            if 'web_search_calls' not in {row[1] for row in db.execute('PRAGMA table_info(llm_event)')}:
                db.execute('BEGIN IMMEDIATE')
                if 'web_search_calls' not in {row[1] for row in db.execute('PRAGMA table_info(llm_event)')}:
                    db.execute('ALTER TABLE llm_event ADD COLUMN web_search_calls INTEGER DEFAULT 0')
                db.commit()
            yield db

    def start(self, fingerprint, *, input_estimate=None, output_limit=None, state="started",
              cache_layer=None, origin_id=None, reason=None):
        context = _CONTEXT.get()
        event = context.get("event_id") if state == "started" else None
        event = event or new_id()
        symbols = sorted({s.upper() for s in context.get("tickers", ()) if s})
        local = state != "started"
        now = utcnow()
        with self.connect() as db:
            db.execute("""INSERT INTO llm_event
                (id,started,finished,task,task_id,tickers,document_id,operation,attempt,retry_of,origin_id,
                 request_hash,provider,requested_model,state,basis,input_estimate,output_limit,
                 cache_layer,error_kind,input_tokens,output_tokens,cost_nusd)
                VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                       (event, now, now if local else None, context.get("task", "direct_api"),
                        context.get("task_id"), json.dumps(symbols), context.get("document_id"),
                        context.get("operation", event), context.get("attempt", 1), context.get("retry_of"),
                        origin_id, fingerprint, self.provider, self.model, state, "local" if local else "unknown",
                        input_estimate, output_limit, cache_layer, reason,
                        0 if local else None, 0 if local else None, 0 if local else None))
        return event

    def finish(self, event, response, input_estimate, prices):
        from .client import estimate_tokens
        fallback = "estimated" if response.ok else "unknown"
        input_basis = "reported" if response.usage_known or response.input_reported else fallback
        output_basis = "reported" if response.usage_known or response.output_reported else fallback
        basis = input_basis if input_basis == output_basis else "mixed"
        inputs = response.input_tokens if input_basis == "reported" else input_estimate if response.ok else None
        outputs = response.output_tokens if output_basis == "reported" else None
        if output_basis == "estimated":
            outputs = estimate_tokens(response.text) if response.text else 0

        version, rates = prices
        model = response.model_id or self.model
        tier = response.service_tier or "default"
        rate = rates.get((self.provider, model, tier))
        cost = None
        cached = response.cached_input_tokens
        search_calls = response.web_search_calls
        if rate is not None and inputs is not None and outputs is not None and search_calls is not None:
            discounted = cached or 0
            # USD per million tokens times 1000 gives integer nanodollars per token.
            amount = ((inputs - discounted) * Decimal(str(rate["input"])) +
                      discounted * Decimal(str(rate["cached_input"])) + outputs * Decimal(str(rate["output"])))
            # OpenAI non-preview web search fees are in addition to billed model tokens.
            cost = int((amount * 1000).to_integral_value(rounding=ROUND_HALF_UP)) + search_calls * 10_000_000
        with self.connect() as db:
            db.execute("""UPDATE llm_event SET finished=?,returned_model=?,service_tier=?,state=?,basis=?,
                input_tokens=?,output_tokens=?,input_basis=?,output_basis=?,cached_input_tokens=?,latency_ms=?,error_kind=?,
                price_version=?,rate=?,cost_nusd=?,web_search_calls=? WHERE id=? AND state='started'""",
                       (utcnow(), model, tier, "succeeded" if response.ok else "failed", basis,
                        inputs, outputs, input_basis, output_basis, cached, response.latency_ms, response.error_kind or None,
                        version, json.dumps(rate) if rate else None, cost, search_calls, event))


def local_event(client, fingerprint, layer, *, origin=None, reason=None):
    store = getattr(client, "usage_store", None)
    if isinstance(store, UsageStore):
        return store.start(fingerprint, state="suppressed" if reason else "cache_hit", cache_layer=layer,
                           origin_id=origin, reason=reason)
    return None


def money(nanodollars):
    return format(Decimal(nanodollars).scaleb(-9), ".9f")


def share(value, index, count):
    quotient, remainder = divmod(value, count)
    return quotient + int(index < remainder)


def report(path, *, group="day", day=None, ticker=None, task=None, task_id=None, operation=None, event_id=None,
           timezone_name="Asia/Shanghai", limit=100):
    """Aggregate in the requested local calendar. Per-stock integer allocation conserves totals."""
    tz = ZoneInfo(timezone_name)
    clauses, args = [], []
    if day:
        local = date.fromisoformat(day)
        for bound, operator in ((local, ">="), (local + timedelta(days=1), "<")):
            stamp = datetime.combine(bound, time.min, tz).astimezone(timezone.utc).isoformat(timespec="microseconds")
            clauses.append(f"started {operator} ?")
            args.append(stamp)
    for column, value in (("task", task), ("task_id", task_id), ("operation", operation), ("id", event_id)):
        if value:
            clauses.append(column + "=?")
            args.append(value)
    if ticker:
        clauses.append("EXISTS (SELECT 1 FROM json_each(tickers) WHERE value=?)")
        args.append(ticker.upper())
    where = " WHERE " + " AND ".join(clauses) if clauses else ""
    details = group == "events"
    if group not in ("day", "ticker", "day-ticker", "events") or not 1 <= limit <= 10000:
        raise ValueError("invalid grouping or detail limit")
    result = {"timezone": timezone_name, "group": group, "currency": "USD", "rows": []}
    if not details:
        result.update(distinct_events=0, distinct_api_attempts=0)
    if not Path(path).exists():
        return result
    aggregates = defaultdict(Counter)
    with closing(sqlite3.connect(Path(path).resolve().as_uri() + "?mode=ro", uri=True)) as db:
        db.row_factory = sqlite3.Row
        query = "SELECT * FROM llm_event" + where
        if details:
            query += " ORDER BY started DESC, id DESC LIMIT ?"
            args.append(limit)
        for row in db.execute(query, args):
            symbols = json.loads(row["tickers"])
            cost = row["cost_nusd"]
            if details:
                item = dict(row)
                item.pop("cost_nusd")
                item.update(tickers=symbols, rate=json.loads(row["rate"]) if row["rate"] else None,
                            estimated_cost_usd=money(cost) if cost is not None else None)
                result["rows"].append(item)
                continue
            result["distinct_events"] += 1
            result["distinct_api_attempts"] += int(row["basis"] != "local")
            local_day = datetime.fromisoformat(row["started"]).astimezone(tz).date().isoformat()
            per_stock = group != "day" or ticker is not None
            owners = (symbols or [None]) if per_stock else [None]
            for index, owner in enumerate(owners):
                if ticker and owner != ticker.upper():
                    continue
                key = (local_day if group != "ticker" else None, owner if group != "day" else None)
                bucket = aggregates[key]
                bucket[row["state"]] += 1
                if row["basis"] != "local":
                    bucket["api_attempts"] += 1
                    if "web_search_calls" in row.keys() and row["web_search_calls"] is not None:
                        bucket["web_search_calls"] += share(row["web_search_calls"],index,len(owners))
                if row["retry_of"] or row["attempt"] > 1:
                    bucket["retry_steps"] += 1
                if len(symbols) > 1:
                    bucket["shared_events"] += 1
                basis = row["basis"]
                if basis != "local" and (row["input_tokens"] is None or row["output_tokens"] is None):
                    bucket["unknown_usage_events"] += 1
                for field in ("input_tokens", "output_tokens"):
                    if row[field] is not None and basis != "local":
                        field_basis = row["input_basis"] if field == "input_tokens" else row["output_basis"]
                        bucket[field_basis + "_" + field] += share(row[field], index, len(owners))
                if cost is None:
                    bucket["unpriced_events"] += 1
                else:
                    bucket["cost"] += share(cost, index, len(owners))
    for (stamp, stock), bucket in sorted(aggregates.items(), key=lambda pair: tuple(v or "" for v in pair[0])):
        subtotal = money(bucket.pop("cost", 0))
        record = {field: bucket[field] for field in (
            "api_attempts", "web_search_calls", "succeeded", "failed", "started", "cache_hit", "suppressed", "retry_steps",
            "shared_events", "reported_input_tokens", "reported_output_tokens", "estimated_input_tokens",
            "estimated_output_tokens", "unknown_usage_events", "unpriced_events")}
        if group != "ticker":
            record["day"] = stamp
        if group != "day":
            record["ticker"] = stock
        record.update(priced_subtotal_usd=subtotal, estimated_cost_usd=None if bucket["unpriced_events"] else subtotal)
        result["rows"].append(record)
    return result
