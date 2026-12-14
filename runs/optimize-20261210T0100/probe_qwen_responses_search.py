import json
import sys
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
endpoint = env["CA_EVIDENCE_MODEL_ENDPOINT"].replace("/chat/completions", "/responses")
key = env["CA_EVIDENCE_MODEL_API_KEY"]
for model in ("qwen3.7-plus", "qwen3.7-max", "qwen3.8-max"):
    body = json.dumps({
        "model": model,
        "input": [
            {"role": "system", "content": "You are a search assistant. Search the web and cite official sources."},
            {"role": "user", "content": "Find the official Bristol Myers Squibb dividend announcement for September 16, 2026. Return the official URL."},
        ],
        "tools": [{"type": "web_search"}],
        "store": False,
        "max_output_tokens": 600,
        "max_tool_calls": 1,
        "tool_choice": "required",
    }).encode()
    try:
        raw = _system_curl_post(_WINDOWS_CURL, endpoint, key, body, 90)
        p = json.loads(raw)
        print("MODEL", model)
        print("KEYS", sorted(p.keys()))
        print("STATUS", p.get("status"))
        out = p.get("output")
        if isinstance(out, list):
            for item in out:
                if isinstance(item, dict) and item.get("type") == "web_search_call":
                    print("SEARCH_CALL", json.dumps(item, ensure_ascii=False)[:2000])
                if isinstance(item, dict) and item.get("type") == "message":
                    print("MESSAGE", json.dumps(item.get("content"), ensure_ascii=False)[:1200])
        print("USAGE", json.dumps(p.get("usage"), ensure_ascii=False)[:800])
    except Exception as exc:
        print("MODEL", model, "ERROR", type(exc).__name__, str(exc)[:500])
