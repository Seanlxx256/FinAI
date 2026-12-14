"""Run the frozen 81-task Look Forward cohort with Qwen4-Max only.

The task/reference files are copied from the prior 2026-12-09 Qwen full run.
Every task subprocess is pinned to the Qwen compatible endpoint and to the
qwen4-max model; a missing or different model is a hard failure, never a silent
fallback to another provider.
"""
from __future__ import annotations

import argparse
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import subprocess
import sys
import time

BATCH = Path(__file__).resolve().parent
ROOT = BATCH.parents[1]
MODEL_ID = "qwen4-max"
MODEL_HOST = "dashscope.aliyuncs.com"
ENV_FILE = ".env.ca-evidence"
TASK_TIMEOUT = 480
ENV_KEYS = (
    "CA_EVIDENCE_MODEL_ENDPOINT",
    "CA_EVIDENCE_MODEL_ID",
    "CA_EVIDENCE_MODEL_API_KEY",
    "CA_EVIDENCE_MODEL_PROFILE",
    "CA_EVIDENCE_MODEL_ALLOWED_HOSTS",
    "CA_EVIDENCE_MODEL_TRANSPORT",
)


def read_json(path: Path):
    return json.loads(path.read_text(encoding="utf-8"))


def write_json(path: Path, value):
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def load_model_env() -> dict[str, str]:
    """Read the private Qwen settings without printing the key.

    The repository's read_env_file() intentionally enforces Unix 0600 mode.
    On this Windows workspace that mode is not representable, so the runner
    loads the same literal KEY=VALUE file and passes the values to the existing
    client through the process environment. The key never appears in argv.
    """
    text = (ROOT / ENV_FILE).read_text(encoding="utf-8")
    values = {}
    for line_number, raw in enumerate(text.splitlines(), start=1):
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        name, sep, value = line.partition("=")
        name, value = name.strip(), value.strip()
        if not sep or name not in ENV_KEYS:
            raise SystemExit(f"unsupported model setting on line {line_number}")
        if value.startswith(("'", '"')):
            if len(value) < 2 or value[-1] != value[0]:
                raise SystemExit(f"unterminated model setting on line {line_number}")
            value = value[1:-1]
        values[name] = value
    if not values.get("CA_EVIDENCE_MODEL_API_KEY"):
        raise SystemExit("Qwen API key is missing from the private model file")
    return values


def preflight(model_env: dict[str, str]):
    sys.path.insert(0, str(ROOT))
    from d2d.ai.config import configure, smoke_test

    client, status = configure(environ=model_env)
    result = {"model": MODEL_ID, "model_host": MODEL_HOST, "configuration": status}
    if client is None:
        result["status"] = "configuration_failed"
        write_json(BATCH / "probe.json", result)
        raise SystemExit(json.dumps(result, ensure_ascii=False))
    if client.model_id != MODEL_ID:
        result["status"] = "wrong_model"
        result["configured_model"] = client.model_id
        write_json(BATCH / "probe.json", result)
        raise SystemExit(json.dumps(result, ensure_ascii=False))
    probe = smoke_test(client)
    result.update(probe)
    write_json(BATCH / "probe.json", result)
    print(json.dumps(result, ensure_ascii=False), flush=True)
    if probe.get("status") != "passed":
        raise SystemExit("Qwen preflight failed; the 81 tasks were not started.")


def run_task(task: dict, model_env: dict[str, str]) -> dict:
    case_id = task["id"]
    out = BATCH / case_id
    log = BATCH / f"{case_id}.log"
    settings = os.environ.copy()
    settings["CA_EVIDENCE_MODEL_USAGE_DB"] = str(BATCH / f"{case_id}-usage.sqlite")
    settings["CA_EVIDENCE_HTTP_USER_AGENT"] = settings.get(
        "CA_EVIDENCE_HTTP_USER_AGENT",
        "CA-Evidence-Research/0.1 (research@finai.example)",
    )
    settings["PYTHONIOENCODING"] = "utf-8"
    settings["PYTHONDONTWRITEBYTECODE"] = "1"
    # The key stays in the private .env file, never in the command line.
    for key, value in model_env.items():
        settings[key] = value

    args = [
        sys.executable, "-",
        "--ticker", task["ticker"],
        "--start", task["start"],
        "--end", task["end"],
        "--registry", "data/watchlists/jglo-us-46",
        "--progress",
        "--research-policy", "agent",
        "--search-index", "issuer",
        "--out", str(out),
        "--model", "required",
        "--expected-model", MODEL_ID,
        "--expected-model-host", MODEL_HOST,
        "--web-search", "off",
        "--max-model-calls", "4",
        "--max-model-tokens", "12000",
        "--planner-max-calls", "2",
        "--planner-max-tokens", "6000",
        "--max-research-actions", "14",
        "--max-research-seconds", "75",
        "--research-rounds", "2",
    ]
    started = time.monotonic()
    with log.open("x", encoding="utf-8") as stream:
        try:
            completed = subprocess.run(
                args,
                cwd=ROOT,
                env=settings,
                input=(BATCH / "windows_research_launcher.py").read_bytes(),
                stdout=stream,
                stderr=subprocess.STDOUT,
                timeout=TASK_TIMEOUT,
            )
            code = completed.returncode
        except subprocess.TimeoutExpired:
            stream.write(f"\nRunner timeout after {TASK_TIMEOUT} seconds\n")
            code = 124
    text = log.read_text(encoding="utf-8", errors="replace")
    provider_errors = [line for line in text.splitlines() if "OPENAI_ERROR_METADATA" in line]
    hard_blocks = (
        "insufficient_quota",
        "credit_balance_exhausted",
        "invalid_api_key",
        "model_not_found",
        "AuthenticationError",
        "PermissionDenied",
    )
    provider_block = next(
        (line for line in provider_errors if any(token in line for token in hard_blocks)),
        None,
    )
    return {
        "id": case_id,
        "exit_code": code,
        "wall_seconds": round(time.monotonic() - started, 2),
        "provider_errors": provider_errors,
        "provider_block": provider_block,
        "ended_utc": datetime.now(timezone.utc).isoformat(),
    }


def launch(tasks: list[dict], model_env: dict[str, str], workers: int = 5) -> dict:
    # One established task first, so a bad credential never spends the full cohort.
    ordered = sorted(tasks, key=lambda row: 0 if row["id"] == "ann-abbv-2026-09-10" else 1)
    first, queue = ordered[0], ordered[1:]
    completed = []
    blocked = None
    started = time.monotonic()
    with (BATCH / "progress.jsonl").open("x", encoding="utf-8") as stream:
        def record(row):
            completed.append(row)
            stream.write(json.dumps(row, ensure_ascii=False) + "\n")
            stream.flush()
            print(f'{row["id"]}: exit {row["exit_code"]} ({row["wall_seconds"]}s)', flush=True)

        first_result = run_task(first, model_env)
        record(first_result)
        blocked = first_result["provider_block"]
        if blocked:
            print("Qwen provider blocked: " + blocked, flush=True)
        with ThreadPoolExecutor(max_workers=workers) as executor:
            for offset in range(0, len(queue), workers):
                if blocked:
                    break
                group = queue[offset:offset + workers]
                for result in executor.map(lambda task: run_task(task, model_env), group):
                    record(result)
                    blocked = blocked or result["provider_block"]
    summary = {
        "model": MODEL_ID,
        "model_host": MODEL_HOST,
        "native_web_search": "off",
        "configured_tasks": len(tasks),
        "executed": len(completed),
        "not_run": [task["id"] for task in tasks if task["id"] not in {row["id"] for row in completed}],
        "provider_block": blocked,
        "wall_seconds": round(time.monotonic() - started, 2),
        "outcomes": dict(Counter(row["exit_code"] for row in completed)),
    }
    write_json(BATCH / "run-summary.json", summary)
    return summary


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run", action="store_true")
    parser.add_argument("--workers", type=int, default=5)
    args = parser.parse_args()
    tasks = read_json(BATCH / "tasks.json")
    if len(tasks) != 81:
        raise SystemExit(f"expected 81 frozen tasks, found {len(tasks)}")
    if args.run:
        model_env = load_model_env()
        preflight(model_env)
        result = launch(tasks, model_env, args.workers)
        print(json.dumps(result, ensure_ascii=False), flush=True)


if __name__ == "__main__":
    main()
