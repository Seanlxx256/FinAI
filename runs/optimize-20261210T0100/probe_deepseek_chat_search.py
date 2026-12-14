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
body = {
    "model": "deepseek-v4.1-flash",
    "messages": [{"role": "user", "content": "Find the official Apple dividend announcement for November 2026. Return source URLs."}],
    "enable_search": True, "include_tool_usage": True,
    "search_options": {"search_strategy": "turbo", "forced_search": True, "enable_source": True},
    "max_tokens": 200, "temperature": 0,
}
try:
    payload = json.loads(_system_curl_post(_WINDOWS_CURL, base, key, json.dumps(body).encode(), 90))
    usage = payload.get("usage") or {}
    info = payload.get("search_info") or {}
    print("USAGE", json.dumps({k: v for k, v in usage.items() if k in ("x_tools", "input_tokens", "output_tokens")}, ensure_ascii=False)[:1200])
    print("SEARCH_INFO", json.dumps(info, ensure_ascii=False)[:2000])
    content = ((payload.get("choices") or [{}])[0].get("message") or {}).get("content") or ""
    print("CONTENT", content[:800])
except urllib.error.HTTPError as exc:
    print("HTTP", exc.code, exc.read().decode("utf-8", "replace")[:1200])
except Exception as exc:
    print(type(exc).__name__, str(exc)[:500])
