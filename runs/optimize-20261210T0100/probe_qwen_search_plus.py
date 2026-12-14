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
body = json.dumps({
    "model": "qwen-plus",
    "messages": [{"role": "user", "content": "Find the official Bristol Myers Squibb dividend announcement for September 16, 2026. Return official URL."}],
    "enable_search": True,
    "include_tool_usage": True,
    "search_options": {"search_strategy": "turbo", "forced_search": True, "enable_source": True},
    "temperature": 0,
}).encode()
p = json.loads(_system_curl_post(_WINDOWS_CURL, env["CA_EVIDENCE_MODEL_ENDPOINT"], env["CA_EVIDENCE_MODEL_API_KEY"], body, 90))
print("KEYS", sorted(p.keys()))
print("SEARCH_INFO", json.dumps(p.get("search_info"), ensure_ascii=False)[:1500])
print("USAGE", json.dumps(p.get("usage"), ensure_ascii=False)[:1200])
print("TEXT", json.dumps(p.get("choices", [{}])[0].get("message", {}).get("content"), ensure_ascii=False)[:800])
