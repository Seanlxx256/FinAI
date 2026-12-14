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
body = json.dumps({
    "model": "deepseek-v4.1-flash",
    "input": [
        {"role": "system", "content": "Search the web and cite official sources."},
        {"role": "user", "content": "Find the official McDonald's dividend announcement for September 17, 2026."},
    ],
    "tools": [{"type": "web_search"}],
    "store": False,
    "max_output_tokens": 300,
    "max_tool_calls": 1,
    "tool_choice": "required",
}).encode()
try:
    p = json.loads(_system_curl_post(_WINDOWS_CURL, endpoint, env["CA_EVIDENCE_MODEL_API_KEY"], body, 90))
    print("KEYS", sorted(p.keys()))
    print("STATUS", p.get("status"))
    print("USAGE", json.dumps(p.get("usage"), ensure_ascii=False)[:800])
    for item in p.get("output") or []:
        if isinstance(item, dict) and item.get("type") == "web_search_call":
            print("SEARCH", json.dumps(item.get("action", {}).get("sources"), ensure_ascii=False)[:1200])
except Exception as exc:
    print("ERROR", type(exc).__name__, str(exc)[:800])
