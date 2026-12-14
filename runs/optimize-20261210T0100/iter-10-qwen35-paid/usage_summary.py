import json
import statistics
from pathlib import Path
p = Path(r"runs/optimize-20261210T0100/iter-10-qwen35-paid/score.json")
r = json.loads(p.read_text(encoding="utf-8-sig"))
overall = r["overall"]
rows = [x for x in r["tasks"] if x.get("finished")]
walls = [x.get("elapsed_seconds") for x in rows if x.get("elapsed_seconds") is not None]
print("finished", len(rows), "refs", overall["evaluated_references"])
print("elapsed", overall["elapsed_seconds"], "sum_task_wall", sum(walls),
      "mean_task_wall", statistics.mean(walls) if walls else None,
      "median_task_wall", statistics.median(walls) if walls else None)
print("input", overall["reported_input"], "output", overall["reported_output"],
      "total", overall["reported_input"] + overall["reported_output"])
n = len(rows)
print("per_task input", overall["reported_input"]/n,
      "output", overall["reported_output"]/n,
      "total", (overall["reported_input"] + overall["reported_output"])/n)
print("api_attempts", overall["api_attempts"], "per_task", overall["api_attempts"]/n)
print("web_calls", overall["web_calls_reported"], "per_task", overall["web_calls_reported"]/n)
