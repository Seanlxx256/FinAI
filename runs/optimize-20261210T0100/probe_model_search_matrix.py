import json
import sys
import urllib.error
from pathlib import Path

root = Path(r"E:\work\_UBS\combined-ca")
sys.path.insert(0, str(root))
from d2d.ai.client import _system_curl_post, _WINDOWS_CURL

env = {}
for line in (root / ".env.ca-evidence").read_text(encoding="utf-8").splitlines():
    line = line.strip()
    if line and not line.startswith("#") and "=" in line:
        k, v = line.split("=", 1)
        env[k.strip()] = v.strip().strip('"').strip("'")
base = env["CA_EVIDENCE_MODEL_ENDPOINT"]
key = env["CA_EVIDENCE_MODEL_API_KEY"]
responses = base.replace("/chat/completions", "/responses")
models = [
    "tongyi-xiaomi-analysis-pro", "tongyi-xiaomi-analysis-flash",
    "gui-plus", "qwen3.5-35b-a3b", "qwen3.5-ocr", "qwen3-vl-plus",
    "qwen4-35b-a3b", "qwen3.8-flash", "qwen3.8-2.4t-a95b",
    "glm-5.4", "glm-5.3", "deepseek-v4-pro-0813", "MiniMax-M2.5",
    "qwen-plus-character", "qwen-flash-character",
    "qwen-mt-lite", "qwen-mt-flash", "qwen-mt-plus",
    "tongyi-intent-detect-v3", "decision-model",
]

def post(url, body, timeout=45):
    return json.loads(_system_curl_post(_WINDOWS_CURL, url, key, json.dumps(body).encode(), timeout))

def count_sources(payload):
    calls = []
    output = payload.get("output")
    if isinstance(output, list):
        calls = [x for x in output if isinstance(x, dict) and x.get("type") == "web_search_call"]
    usage = payload.get("usage") or {}
    tools = usage.get("x_tools") or {}
    web = tools.get("web_search") or tools.get("search") or {}
    count = web.get("count") if isinstance(web, dict) else None
    return len(calls), count, any((c.get("action") or {}).get("sources") for c in calls)

for model in models:
    line = {"model": model}
    try:
        p = post(responses, {
            "model": model,
            "input": [{"role": "user", "content": "Find the official Apple dividend announcement for November 2026. Return source URLs."}],
            "tools": [{"type": "web_search"}], "store": False,
            "max_output_tokens": 80, "max_tool_calls": 1, "tool_choice": "required",
        })
        calls, count, sources = count_sources(p)
        line.update(responses="ok", status=p.get("status"), calls=calls, count=count, sources=sources)
        if calls or count:
            print(json.dumps(line, ensure_ascii=False), flush=True)
            continue
    except urllib.error.HTTPError as exc:
        line["responses"] = f"http_{exc.code}"
    except Exception as exc:
        line["responses"] = type(exc).__name__
    try:
        p = post(base, {
            "model": model,
            "messages": [{"role": "user", "content": "Find the official Apple dividend announcement for November 2026. Return source URLs."}],
            "enable_search": True, "include_tool_usage": True,
            "search_options": {"search_strategy": "turbo", "forced_search": True, "enable_source": True},
            "max_tokens": 80, "temperature": 0,
        })
        usage = p.get("usage") or {}
        tools = usage.get("x_tools") or {}
        web = tools.get("search") or tools.get("web_search") or {}
        count = web.get("count") if isinstance(web, dict) else None
        info = p.get("search_info") or {}
        results = info.get("search_results") if isinstance(info, dict) else None
        line.update(chat="ok", chat_count=count, chat_sources=len(results) if isinstance(results, list) else 0)
    except urllib.error.HTTPError as exc:
        line["chat"] = f"http_{exc.code}"
    except Exception as exc:
        line["chat"] = type(exc).__name__
    print(json.dumps(line, ensure_ascii=False), flush=True)
