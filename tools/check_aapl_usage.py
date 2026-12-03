"""Make at most one AAPL model request and reconcile its provider receipt with project accounts."""
from contextlib import closing
from datetime import datetime
from decimal import Decimal, ROUND_HALF_UP
import fcntl
import getpass
import hashlib
import json
import os
from pathlib import Path
import sqlite3
import sys
import tempfile
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from d2d.ai.client import ENV_API_KEY, ENV_TRANSPORT
from d2d.ai.config import configure, read_env_file
from d2d.ai.references import prepare_reference_input
from d2d.ai.usage import new_id, report, scope, utcnow
from d2d.snapshots import atomic_write
from d2d.us_sec_smoke import load_sec_documents

OUT = ROOT / "runs/model-local/usage-ledger-acceptance/aapl-live"
TASK = "single-stock-usage-check"
TICKER = "AAPL"


def save(path, value):
    atomic_write(path, (json.dumps(value, indent=2, ensure_ascii=False) + "\n").encode())


def read(path):
    return json.loads(path.read_bytes())


def reconcile(directory, request):
    event = request["event_id"]
    ledger = Path(request["ledger"])
    receipt_path = directory / "provider-usage.json"
    receipt = read(receipt_path) if receipt_path.exists() else {}
    result = {"status": "unconfirmed", "event_id": event, "ticker": TICKER, "provider_usage": receipt}
    rows = report(ledger, group="events", event_id=event)["rows"]
    if not rows:
        return {**result, "reason": "no matching ledger entry"}
    row, = rows
    result["ledger_entry"] = row
    if row["state"] != "succeeded":
        return {**result, "reason": row["error_kind"] or row["state"]}
    if not all(type(receipt.get(k)) is int and receipt[k] >= 0 for k in ("prompt_tokens", "completion_tokens")):
        return {**result, "reason": "provider did not report both usage counts"}
    if not row["rate"] or row["estimated_cost_usd"] is None:
        return {**result, "reason": "event cost could not be priced"}

    inputs, outputs = receipt["prompt_tokens"], receipt["completion_tokens"]
    cached = receipt.get("prompt_tokens_details", {}).get("cached_tokens")
    rates = {k: Decimal(str(v)) for k, v in row["rate"].items()}
    usd = ((inputs - (cached or 0)) * rates["input"] + (cached or 0) * rates["cached_input"] +
           outputs * rates["output"]) / 1_000_000
    usd = usd.quantize(Decimal("0.000000001"), rounding=ROUND_HALF_UP)
    checks = {"provider_input": row["input_basis"] == "reported" and row["input_tokens"] == inputs,
              "provider_output": row["output_basis"] == "reported" and row["output_tokens"] == outputs,
              "provider_cached_input": cached == row["cached_input_tokens"],
              "attribution": row["tickers"] == [TICKER] and row["task"] == TASK and row["task_id"] == event
                             and row["document_id"] == request["document_sha256"],
              "single_attempt": report(ledger, task_id=event)["distinct_api_attempts"] == 1,
              "cost_from_receipt_and_frozen_rate": Decimal(row["estimated_cost_usd"]) == usd}
    if "total_tokens" in receipt:
        checks["provider_total"] = receipt["total_tokens"] == inputs + outputs
    day = datetime.fromisoformat(row["started"]).astimezone(ZoneInfo("Asia/Shanghai")).date().isoformat()
    aggregates = {}
    # Work on a consistent copy. Other cases may already contribute to either total.
    with tempfile.TemporaryDirectory() as tmp:
        snapshot = Path(tmp) / "accounts.sqlite"
        with closing(sqlite3.connect(ledger.resolve().as_uri() + "?mode=ro", uri=True)) as source:
            with closing(sqlite3.connect(snapshot)) as target:
                source.backup(target)
        views = {"day": {"group": "day", "day": day}, "stock": {"group": "ticker", "ticker": TICKER}}
        for name, query in views.items():
            aggregates[name] = {"including_event": report(snapshot, **query)["rows"][0]}
        with closing(sqlite3.connect(snapshot)) as db, db:
            db.execute("DELETE FROM llm_event WHERE id=?", (event,))
        for name, query in views.items():
            others = report(snapshot, **query)["rows"]
            before = others[0] if others else {}
            after = aggregates[name]["including_event"]
            delta = Decimal(after["priced_subtotal_usd"]) - Decimal(before.get("priced_subtotal_usd", "0"))
            aggregates[name].update(without_event=before, event_contribution_usd=format(delta, ".9f"))
            checks[name + "_usd"] = delta == usd
            for key, expected in [("api_attempts", 1), ("reported_input_tokens", inputs), ("reported_output_tokens", outputs)]:
                checks[name + "_" + key] = after[key] - before.get(key, 0) == expected
    return {**result, "status": "passed" if all(checks.values()) else "mismatch", "timezone": "Asia/Shanghai",
            "day": day, "recalculated_usd": format(usd, ".9f"), "checks": checks, "aggregates": aggregates}


def run(directory, *, allow_prompt):
    marker = directory / "request.json"
    if marker.exists():
        return reconcile(directory, read(marker))
    (security, doc, _, tables), = load_sec_documents(ROOT, [TICKER])
    prepared = prepare_reference_input(doc, security, tables)
    if not prepared.sources:
        raise ValueError("No usable source in the pinned AAPL filing")
    settings_path = ROOT / ".env.ca-evidence"
    path = settings_path if settings_path.is_file() else None
    env = dict(os.environ)
    settings = read_env_file(path) if path else {}
    # Use the same native TLS transport as the existing interactive model check.
    if sys.platform == "darwin" and ENV_TRANSPORT not in settings:
        env.setdefault(ENV_TRANSPORT, "macos_curl")
    client, config = configure(path, environ=env)
    preflight = {"checked_at": utcnow(), "ticker": TICKER, "source": doc.url, "document_sha256": doc.sha256,
                 "max_provider_attempts": 1, "network_requests": 0, "configuration": config}
    save(directory / "preflight.json", preflight)
    if client is None and allow_prompt and sys.stdin.isatty() and config.get("missing") == [ENV_API_KEY]:
        env[ENV_API_KEY] = getpass.getpass("OpenAI API key (hidden, for this run only): ")
        client, config = configure(path, environ=env)
        env.pop(ENV_API_KEY)
        save(directory / "preflight.json", {**preflight, "checked_at": utcnow(), "configuration": config})
    if client is None:
        return {"status": "waiting_for_configuration", "configuration": config, "real_model_calls": 0}
    event = new_id()
    request = {"event_id": event, "task": TASK, "ticker": TICKER, "source": doc.url,
               "document_sha256": doc.sha256, "ledger": str(client.usage_store.path.resolve()),
               "price_table_sha256": hashlib.sha256(client.usage_store.prices.read_bytes()).hexdigest(),
               "model": client.model_id, "output_limit": 256, "reserved_at": utcnow()}
    save(marker, request)
    client.usage_receipt_sink = lambda usage: save(directory / "provider-usage.json", usage)
    with scope(event_id=event, operation=event, task=TASK, task_id=event, tickers=(TICKER,), document_id=doc.sha256):
        response = client.complete(system=prepared.system, user=prepared.user, max_output_tokens=256, timeout=30)
    save(directory / "transport.json", {"event_id": response.usage_event_id, "provider_error": response.error_kind or None,
                                        "skipped": response.skipped, "finish_reason": response.finish_reason,
                                        "latency_ms": response.latency_ms})
    return reconcile(directory, request)


def main():
    OUT.mkdir(parents=True, exist_ok=True, mode=0o700)
    with (OUT / ".lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        try:
            outcome = run(OUT, allow_prompt=True)
        except (OSError, ValueError, KeyError, sqlite3.Error, EOFError) as exc:
            outcome = {"status": "unconfirmed", "error_type": type(exc).__name__,
                       "request_reserved": (OUT / "request.json").exists()}
        save(OUT / "reconciliation.json", outcome)
    print(outcome["status"], OUT / "reconciliation.json", flush=True)
    return 0 if outcome["status"] == "passed" else 1


if __name__ == "__main__":
    sys.exit(main())
