"""Re-run the cash-dividend questions previously missing official leads."""
import argparse
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from urllib.parse import urlsplit
import importlib.util
import json
import os
from pathlib import Path
import sqlite3
import subprocess
import sys
import time

ROOT = Path(__file__).resolve().parents[1]
PREVIOUS = ROOT / "runs/ca-dividend-full-20261208-132555"
MODEL = "gpt-4.1"
MODEL_ENDPOINT = "https://api.openai.com/v1/chat/completions"
MODEL_PROFILE = "completion_tokens"
PRICE_OVERRIDE = None
SEARCH_USD = .01


def read(path):
    return json.loads(path.read_bytes())


def run_task(task, out):
    case = task["id"]
    env = os.environ | {
        "CA_EVIDENCE_MODEL_ID": MODEL,
        "CA_EVIDENCE_MODEL_ENDPOINT": MODEL_ENDPOINT,
        "CA_EVIDENCE_MODEL_PROFILE": MODEL_PROFILE,
        "CA_EVIDENCE_MODEL_TRANSPORT": "python",
        "CA_EVIDENCE_MODEL_PRICES": str(ROOT / "data/model-prices.json"),
        "CA_EVIDENCE_MODEL_USAGE_DB": str(out / f"{case}-usage.sqlite"),
        "PYTHONIOENCODING": "utf-8",
        "PYTHONDONTWRITEBYTECODE": "1",
    }
    args = [sys.executable, "-", "--ticker", task["ticker"], "--start", task["start"],
            "--end", task["end"], "--registry", "data/watchlists/jglo-us-46",
            "--out", str(out / case), "--progress", "--model", "required",
            "--expected-model", MODEL, "--expected-model-host", urlsplit(MODEL_ENDPOINT).hostname,
            "--web-search", "openai", "--research-policy", "agent",
            "--search-index", "issuer", "--max-model-tokens", "48000", "--planner-max-tokens", "32000",
            "--max-model-calls", "6", "--max-research-seconds", "90",
            "--max-research-actions", "14", "--research-rounds", "2"]
    if task["type"] == "pay":
        args.extend(("--target-payment-date", task["target"]))
    started = time.monotonic()
    lane = out / f"{case}.log"
    with lane.open("x", encoding="utf-8") as log:
        try:
            code = subprocess.run(args, cwd=ROOT, env=env, stdout=log, stderr=subprocess.STDOUT,
                                  input=(PREVIOUS / "windows_research_launcher.py").read_bytes(),
                                  timeout=480).returncode
        except subprocess.TimeoutExpired:
            log.write("\nRunner timeout after 480 seconds\n")
            code = 124
    errors = [line for line in lane.read_text(encoding="utf-8", errors="replace").splitlines()
              if line.startswith("OPENAI_ERROR_METADATA")]
    return {"id": case, "exit_code": code, "wall_seconds": round(time.monotonic() - started, 2),
            "provider_errors": errors, "model_requested": True}


def priced(row, path):
    if not path.is_file():
        return
    with sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True) as db:
        count, cached, search, inputs, outputs, unknown = db.execute("""
            SELECT count(*), sum(CASE WHEN input_basis='reported' THEN cached_input_tokens END),
                   sum(web_search_calls), sum(CASE WHEN input_basis='reported' THEN input_tokens END),
                   sum(CASE WHEN output_basis='reported' THEN output_tokens END),
                   sum(CASE WHEN input_basis IS NOT 'reported' OR output_basis IS NOT 'reported'
                            OR input_tokens IS NULL OR output_tokens IS NULL THEN 1 ELSE 0 END)
              FROM llm_event WHERE state IN ('started','failed','succeeded')""").fetchone()
    prices = read(ROOT / "data/model-prices.json")
    rate = PRICE_OVERRIDE or next(entry["usd_per_million"] for entry in prices["rates"]
                if entry["host"] == "api.openai.com" and MODEL in entry["models"] and entry["tier"] == "default")
    token_cost = None
    if inputs is not None:
        discounted = cached or 0
        token_cost = ((inputs - discounted) * float(rate["input"])
                      + discounted * float(rate["cached_input"])
                      + (outputs or 0) * float(rate["output"])) / 1_000_000
    row["usage_cost"] = {"calls": count, "cached_input_tokens": cached, "web_calls": search,
                         "estimated_model_usd": round(token_cost, 8) if token_cost is not None else None,
                         "estimated_web_usd": round(search * SEARCH_USD, 8) if search is not None else None,
                         "unpriced_calls": unknown or 0}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    out = args.out.resolve()
    out.mkdir(parents=True, exist_ok=False)
    frozen = read(PREVIOUS / "reference_answers.json")["answers"]
    old = read(PREVIOUS / "final_summary.json")["tasks"]
    selected = [row for row in old if row["finished"] and any(
        not reference["located_source"] for reference in row["references"])]
    if len(selected) != 11:
        raise RuntimeError(f"Expected 11 prior problem tasks, got {len(selected)}")
    spec = importlib.util.spec_from_file_location("frozen_scorer", PREVIOUS / "score_full_audit.py")
    scorer = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(scorer)
    scorer.RUN = out
    began = time.monotonic()
    rows = []
    with (out / "progress.jsonl").open("x", encoding="utf-8") as journal:
        with ThreadPoolExecutor(max_workers=4) as pool:
            for completed in pool.map(lambda row: run_task(row["task"], out), selected):
                print(json.dumps(completed), flush=True)
                print(json.dumps(completed), file=journal, flush=True)
                prior = next(row for row in selected if row["task"]["id"] == completed["id"])
                current = scorer.score(prior["task"], frozen[completed["id"]], completed)
                current["prior"] = scorer.totals([prior])
                current["run_result"] = completed
                priced(current, out / f"{completed['id']}-usage.sqlite")
                rows.append(current)
    tickers = defaultdict(list)
    for row in rows:
        tickers[row["task"]["ticker"]].append(row)
    (out / "summary.json").write_text(json.dumps({
        "model": MODEL, "provider_host": urlsplit(MODEL_ENDPOINT).hostname, "wall_seconds": round(time.monotonic() - began, 2),
        "baseline": scorer.totals(selected), "current": scorer.totals(rows),
        "groups": {name: scorer.totals([row for row in rows if row["task"]["type"].startswith(kind)])
                   for name, kind in (("forward", "ann"), ("back", "pay"))},
        "by_ticker": {key: scorer.totals(value) for key, value in tickers.items()},
        "tasks": rows,
    }, indent=2, ensure_ascii=False), encoding="utf-8")


if __name__ == "__main__":
    main()