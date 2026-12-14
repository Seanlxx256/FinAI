"""Run the 40 announcement-day tasks (41 references) with Qwen model rotation."""
from __future__ import annotations

import argparse
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import threading
import time

ROOT = Path(__file__).resolve().parents[2]
BASE = Path(__file__).resolve().parent
MODEL_HOST = "dashscope.aliyuncs.com"
DEFAULT_MODELS = [
    "qwen4-max",
    "qwen3.8-max",
    "qwen3.7-max",
    "qwen3.6-plus",
    "qwen3.8-flash",
    "qwen3.6-flash",
    "qwen3.5-flash",
    "qwen-flash",
    "qwen-plus",
    "qwen-long",
    "qwen3.8-27b",
    "qwen4-35b-a3b",
]
ENV_KEYS = (
    "CA_EVIDENCE_MODEL_ENDPOINT",
    "CA_EVIDENCE_MODEL_API_KEY",
    "CA_EVIDENCE_MODEL_ID",
    "CA_EVIDENCE_MODEL_PROFILE",
    "CA_EVIDENCE_MODEL_ALLOWED_HOSTS",
    "CA_EVIDENCE_MODEL_TRANSPORT",
)


def read_json(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))


def write_json(path, value):
    Path(path).write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def load_env(profile="qwen_chat", transport="python", web_search="off"):
    values = {}
    for line in (ROOT / ".env.ca-evidence").read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if line and not line.startswith("#") and "=" in line:
            key, value = line.split("=", 1)
            values[key.strip()] = value.strip().strip('"').strip("'")
    values["CA_EVIDENCE_MODEL_PROFILE"] = profile
    values["CA_EVIDENCE_MODEL_ALLOWED_HOSTS"] = MODEL_HOST
    values["CA_EVIDENCE_MODEL_TRANSPORT"] = transport
    return values


def task_args(task, out, model, cfg):
    return [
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
        "--expected-model", model,
        "--expected-model-host", MODEL_HOST,
        "--web-search", cfg["web_search"],
        "--max-model-calls", str(cfg["max_model_calls"]),
        "--max-model-tokens", str(cfg["max_model_tokens"]),
        "--planner-max-calls", str(cfg["planner_max_calls"]),
        "--planner-max-tokens", str(cfg["planner_max_tokens"]),
        "--max-research-actions", str(cfg["max_actions"]),
        "--max-research-seconds", str(cfg["max_seconds"]),
        "--research-rounds", str(cfg["rounds"]),
        "--max-ir-links", str(cfg["max_ir_links"]),
        "--max-ir-pages", str(cfg["max_ir_pages"]),
        "--max-filings", str(cfg["max_filings"]),
        "--max-docs", str(cfg["max_docs"]),
        "--max-archive-pages", str(cfg["max_archive_pages"]),
        "--announcement-date", task["target"],
    ]


def classify_model_failure(text):
    hard = (
        "insufficient_quota",
        "Arrearage",
        "allocation_quota",
        "model_not_found",
        "invalid_api_key",
        "http_404",
        "http_429",
        "rate limit",
        "quota",
    )
    lines = [line for line in text.splitlines() if "OPENAI_ERROR_METADATA" in line]
    for line in lines:
        if any(word.lower() in line.lower() for word in hard):
            return line
    return None


def run_task(task, iteration, model, model_env, cfg, dead, lock):
    task_id = task["id"]
    out = iteration / task_id
    log = iteration / f"{task_id}.log"
    settings = os.environ.copy()
    settings.update(model_env)
    settings["CA_EVIDENCE_MODEL_ID"] = model
    settings["CA_EVIDENCE_MODEL_USAGE_DB"] = str(iteration / f"{task_id}-usage.sqlite")
    settings["CA_EVIDENCE_HTTP_USER_AGENT"] = settings.get(
        "CA_EVIDENCE_HTTP_USER_AGENT", "CA-Evidence-Research/0.1 (research@finai.example)"
    )
    settings["PYTHONIOENCODING"] = "utf-8"
    settings["PYTHONDONTWRITEBYTECODE"] = "1"
    started = time.monotonic()
    with log.open("x", encoding="utf-8") as stream:
        try:
            completed = subprocess.run(
                task_args(task, out, model, cfg),
                cwd=ROOT,
                env=settings,
                input=(BASE / "windows_research_launcher.py").read_bytes(),
                stdout=stream,
                stderr=subprocess.STDOUT,
                timeout=cfg["task_timeout"],
            )
            code = completed.returncode
        except subprocess.TimeoutExpired:
            stream.write(f"\nRunner timeout after {cfg['task_timeout']} seconds\n")
            code = 124
    text = log.read_text(encoding="utf-8", errors="replace")
    failure = classify_model_failure(text)
    return {
        "id": task_id,
        "model": model,
        "exit_code": code,
        "model_failure": failure,
        "wall_seconds": round(time.monotonic() - started, 2),
        "ended_utc": datetime.now(timezone.utc).isoformat(),
    }


def run_iteration(name, models, cfg, workers, only=None):
    iteration = BASE / name
    if iteration.exists():
        raise SystemExit(f"iteration already exists: {iteration}")
    iteration.mkdir(parents=True)
    for source in ("tasks41.json", "reference_answers41.json", "score_full_audit.py"):
        shutil.copy2(BASE / source, iteration / source)
    shutil.copy2(BASE / "tasks41.json", iteration / "tasks.json")
    shutil.copy2(BASE / "reference_answers41.json", iteration / "reference_answers.json")
    model_env = load_env(cfg["profile"], cfg["transport"], cfg["web_search"])
    model_env["CA_EVIDENCE_MODEL_ID"] = models[0]
    tasks = read_json(BASE / "tasks41.json")
    if only:
        wanted = set(only)
        tasks = [task for task in tasks if task["id"] in wanted]
    lock = threading.Lock()
    dead = set()
    completed = []
    model_attempts = []

    def worker(task):
        for model in models:
            with lock:
                if model in dead:
                    continue
            result = run_task(task, iteration, model, model_env, cfg, dead, lock)
            model_attempts.append(result)
            if result["model_failure"]:
                with lock:
                    dead.add(model)
                # Remove the partial task directory before retrying.
                shutil.rmtree(iteration / result["id"], ignore_errors=True)
                (iteration / f"{result['id']}.log").unlink(missing_ok=True)
                for suffix in ("-usage.sqlite",):
                    (iteration / f"{result['id']}{suffix}").unlink(missing_ok=True)
                continue
            with lock:
                completed.append(result)
            return result
        return {"id": task["id"], "model": None, "exit_code": None, "model_failure": "all_models_failed"}

    started = time.monotonic()
    with ThreadPoolExecutor(max_workers=workers) as executor:
        for result in executor.map(worker, tasks):
            print(json.dumps(result, ensure_ascii=False), flush=True)
    write_json(iteration / "model_attempts.json", model_attempts)
    with (iteration / "progress.jsonl").open("w", encoding="utf-8") as stream:
        for result in completed:
            stream.write(json.dumps({
                "id": result["id"],
                "exit_code": result["exit_code"],
                "wall_seconds": result["wall_seconds"],
                "model": result["model"],
                "ended_utc": result["ended_utc"],
            }, ensure_ascii=False) + "\n")
    write_json(iteration / "run-summary.json", {
        "name": name,
        "models": models,
        "config": cfg,
        "tasks": len(tasks),
        "completed": len(completed),
        "dead_models": sorted(dead),
        "wall_seconds": round(time.monotonic() - started, 2),
    })
    score = subprocess.run(
        [sys.executable, str(iteration / "score_full_audit.py")],
        cwd=ROOT,
        text=True,
        encoding="utf-8",
        capture_output=True,
    )
    if score.returncode:
        raise SystemExit(score.stderr[-4000:])
    report = json.loads(score.stdout)
    write_json(iteration / "score.json", report)
    print(json.dumps({"name": name, "overall": report["overall"]}, ensure_ascii=False), flush=True)
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--name", required=True)
    parser.add_argument("--models", default=",".join(DEFAULT_MODELS))
    parser.add_argument("--workers", type=int, default=5)
    parser.add_argument("--max-model-calls", type=int, default=4)
    parser.add_argument("--max-model-tokens", type=int, default=12000)
    parser.add_argument("--planner-max-calls", type=int, default=2)
    parser.add_argument("--planner-max-tokens", type=int, default=6000)
    parser.add_argument("--max-actions", type=int, default=14)
    parser.add_argument("--max-seconds", type=int, default=75)
    parser.add_argument("--rounds", type=int, default=2)
    parser.add_argument("--max-ir-links", type=int, default=3)
    parser.add_argument("--max-ir-pages", type=int, default=2)
    parser.add_argument("--max-filings", type=int, default=3)
    parser.add_argument("--max-docs", type=int, default=2)
    parser.add_argument("--max-archive-pages", type=int, default=1)
    parser.add_argument("--task-timeout", type=int, default=420)
    parser.add_argument("--profile", default="qwen_chat", help="Qwen request profile")
    parser.add_argument("--transport", default="python", help="python, windows_curl, or macos_curl")
    parser.add_argument("--web-search", choices=("off", "openai", "brave"), default="off")
    parser.add_argument("--only", nargs="*", help="optional task ids for a targeted diagnostic")
    args = parser.parse_args()
    cfg = {k: getattr(args, k) for k in (
        "max_model_calls", "max_model_tokens", "planner_max_calls",
        "planner_max_tokens", "max_actions", "max_seconds", "rounds",
        "max_ir_links", "max_ir_pages", "max_filings", "max_docs",
        "max_archive_pages", "task_timeout", "profile", "transport", "web_search",
    )}
    run_iteration(args.name, [m.strip() for m in args.models.split(",") if m.strip()], cfg, args.workers, args.only)


if __name__ == "__main__":
    main()
