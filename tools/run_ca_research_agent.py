#!/usr/bin/env python3
"""Run the LLM-first CA research agent on one replay case (M&A pilot).

The agent receives only ticker + announcement date and controls its research
path through typed tools.  The run is offline-replay: tools expose the documents
captured by an existing baseline run; no network source discovery is performed
by this first milestone.  The report records that limitation in source_policy.

Example:
  python3 tools/run_ca_research_agent.py \
    --case-dir runs/ca-live-baseline-mini-4w-20261225/o/094_IBCP_2026-03-18 \
    --out runs/ca-agent-runtime/ibcp-smoke --model-env .env.ca-evidence
"""
from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import sys
import time

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from d2d.agent_runtime import (
    AgentRuntime,
    Budget,
    GuardrailEngine,
    ReplayCorpus,
    ToolRegistry,
    register_contract_tools,
    register_replay_tools,
)
from d2d.ai.config import configure as configure_model


def _safe_out(value: str) -> Path:
    path = Path(value)
    return path if path.is_absolute() else ROOT / path


def find_case(args) -> Path:
    if args.case_dir:
        return _safe_out(args.case_dir)
    if args.run_dir:
        if not args.ticker or not args.date:
            raise SystemExit("--run-dir requires --ticker and --date (or use --case-dir)")
        run_dir = _safe_out(args.run_dir)
        matches = sorted((run_dir / "o").glob(f"*_{args.ticker.upper()}_{args.date}"))
        if not matches:
            raise SystemExit(f"no case directory for {args.ticker} {args.date} under {run_dir / 'o'}")
        return matches[0]
    raise SystemExit("provide --case-dir or (--run-dir + --ticker + --date)")


def build_model(args, out_dir: Path):
    env = dict(os.environ)
    env.setdefault("CA_EVIDENCE_MODEL_USAGE_DB", str(out_dir / "model-usage.sqlite"))
    env_file = Path(args.model_env) if args.model_env else ROOT / ".env.ca-evidence"
    if not env_file.is_absolute():
        env_file = (ROOT / env_file).resolve()
    if env_file.is_file():
        client, cfg = configure_model(path=env_file, environ=env)
    else:
        client, cfg = configure_model(path=None, environ=env)
    if client is None:
        raise SystemExit(f"model configuration is not available: {cfg}")
    return client, cfg


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--case-dir", help="case artifact dir containing tasks/*.json")
    parser.add_argument("--run-dir", help="baseline run dir (contains o/ and cache/)")
    parser.add_argument("--ticker", default="")
    parser.add_argument("--date", default="", help="announcement date YYYY-MM-DD")
    parser.add_argument("--task-json", default="", help="specific task JSON inside case dir")
    parser.add_argument("--cache-dir", default="", help="cache dir; inferred from run/case dir by default")
    parser.add_argument("--extra-cache-dir", action="append", default=[],
                        help="additional read-only replay cache dir (repeatable) for supplemental official documents")
    parser.add_argument("--out", default="", help="output run dir")
    parser.add_argument("--model-env", default=".env.ca-evidence",
                        help="model env file (default .env.ca-evidence; e.g. .env.ca-evidence.sol.bak)")
    parser.add_argument("--region", default="US")
    parser.add_argument("--max-steps", type=int, default=18)
    parser.add_argument("--max-model-calls", type=int, default=18)
    parser.add_argument("--max-tool-calls", type=int, default=16)
    parser.add_argument("--max-total-input-tokens", type=int, default=200_000)
    parser.add_argument("--max-total-output-tokens", type=int, default=32_000)
    parser.add_argument("--max-total-tokens", type=int, default=0,
                        help="combined input+output token cap (0 disables; baseline-equality runs use 60000)")
    parser.add_argument("--max-seconds", type=float, default=300.0)
    parser.add_argument("--max-output-tokens-per-call", type=int, default=6000)
    parser.add_argument("--model-timeout", type=float, default=180.0)
    parser.add_argument("--max-observation-chars", type=int, default=24000)
    parser.add_argument("--run-id", default="")
    args = parser.parse_args()

    case_dir = find_case(args)
    if not case_dir.is_dir():
        raise SystemExit(f"case dir not found: {case_dir}")
    out_dir = _safe_out(args.out) if args.out else (
        ROOT / "runs" / "ca-agent-runtime" / f"{case_dir.name}-{time.strftime('%Y%m%d-%H%M%S')}")
    out_dir.mkdir(parents=True, exist_ok=True)

    cache_dir = _safe_out(args.cache_dir) if args.cache_dir else None
    task_json = _safe_out(args.task_json) if args.task_json else None
    extra_cache_dirs = [_safe_out(value) for value in args.extra_cache_dir if value]
    corpus = ReplayCorpus.from_case_artifacts(
        case_dir, cache_dir, task_json=task_json, extra_cache_dirs=extra_cache_dirs)
    if not len(corpus):
        raise SystemExit(f"replay corpus has no readable documents: {case_dir}")
    task = {"ticker": str(corpus.task_input.get("ticker") or args.ticker).upper(),
            "announcement_date": str(corpus.task_input.get("announcement_date") or args.date)}

    registry = ToolRegistry()
    register_contract_tools(registry)
    register_replay_tools(registry, corpus)
    guardrails = GuardrailEngine(region=args.region, allowed_urls=set(corpus.urls()))
    budgets = Budget(
        max_steps=args.max_steps,
        max_model_calls=args.max_model_calls,
        max_tool_calls=args.max_tool_calls,
        max_total_input_tokens=args.max_total_input_tokens,
        max_total_output_tokens=args.max_total_output_tokens,
        max_total_tokens=args.max_total_tokens,
        max_seconds=args.max_seconds,
    )
    client, model_cfg = build_model(args, out_dir)
    source_policy = {
        "mode": "replay_corpus",
        "note": "Offline replay of documents captured by an existing baseline run; not live source discovery.",
        "corpus": corpus.name,
        "case_dir": str(case_dir),
        "cache_dir": str(corpus.load_report.cache_dir if corpus.load_report else cache_dir or ""),
        "documents": len(corpus),
        "extra_cache_dirs": [str(path) for path in extra_cache_dirs],
        "supplemental_documents": (corpus.load_report.supplemental if corpus.load_report else []),
        "skipped": (corpus.load_report.skipped if corpus.load_report else []),
    }
    runtime = AgentRuntime(
        task=task,
        llm=client,
        tools=registry,
        guardrails=guardrails,
        out_dir=out_dir,
        budgets=budgets,
        region=args.region,
        source_policy=source_policy,
        run_id=args.run_id or f"agent-{case_dir.name}-{time.strftime('%Y%m%d-%H%M%S')}",
        max_output_tokens_per_call=args.max_output_tokens_per_call,
        model_call_timeout=args.model_timeout,
        max_observation_chars=args.max_observation_chars,
        repo_root=ROOT,
    )
    report = runtime.run()
    summary = {
        "status": report["status"],
        "stop_reason": report["stop_reason"],
        "events": len(report["events"]),
        "proposed_events": len(report["proposed_events"]),
        "guardrail_ok": (report.get("guardrail") or {}).get("ok"),
        "guardrail_errors": [e.get("code") for e in ((report.get("guardrail") or {}).get("errors") or [])],
        "guardrail_warnings": [w.get("code") for w in ((report.get("guardrail") or {}).get("warnings") or [])],
        "tools_used": report["research"]["tools_used"],
        "model_id": model_cfg.get("model_id") or getattr(client, "model_id", ""),
        "usage": report["usage"],
        "out_dir": str(out_dir),
    }
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
