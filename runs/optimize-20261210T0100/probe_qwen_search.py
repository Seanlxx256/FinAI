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
endpoint = env["CA_EVIDENCE_MODEL_ENDPOINT"]
key = env["CA_EVIDENCE_MODEL_API_KEY"]
body = json.dumps({
    "model": "qwen3.7-plus",
    "messages": [
        {"role": "system", "content": "You are a search assistant. Use search and return the URLs you found."},
        {"role": "user", "content": "Find the official Bristol Myers Squibb dividend announcement for September 16, 2026. Return official URL."},
    ],
    "enable_search": True,
    "search_options": {"search_strategy": "turbo", "forced_search": True, "enable_source": True},
    "temperature": 0,
}, ensure_ascii=False).encode()
raw = _system_curl_post(_WINDOWS_CURL, endpoint, key, body, 90)
payload = json.loads(raw)
print("TOP_KEYS", sorted(payload.keys()))
print("SEARCH_INFO", json.dumps(payload.get("search_info"), ensure_ascii=False)[:2000])
print("USAGE", json.dumps(payload.get("usage"), ensure_ascii=False)[:1000])
print("CONTENT", json.dumps(payload.get("choices", [{}])[0].get("message", {}).get("content"), ensure_ascii=False)[:1200])
