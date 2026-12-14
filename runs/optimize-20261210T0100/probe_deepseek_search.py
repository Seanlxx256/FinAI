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
body = {
    "model": "deepseek-v4.1-flash",
    "input": [{"role": "user", "content": "Find the official Apple dividend announcement for November 2026. Return source URLs."}],
    "tools": [{"type": "web_search"}], "store": False,
    "max_output_tokens": 120, "max_tool_calls": 2, "tool_choice": "required",
}
try:
    payload = json.loads(_system_curl_post(_WINDOWS_CURL, responses, key,
                                           json.dumps(body).encode(), 90))
    calls = [x for x in payload.get("output") or [] if x.get("type") == "web_search_call"]
    print("STATUS", payload.get("status"), "CALLS", len(calls))
    for call in calls:
        print("ACTION", json.dumps(call.get("action") or {}, ensure_ascii=False)[:2000])
    usage = payload.get("usage") or {}
    print("USAGE", json.dumps({k: v for k, v in usage.items() if k in ("input_tokens", "output_tokens", "x_tools")},
                              ensure_ascii=False)[:1000])
except urllib.error.HTTPError as exc:
    print("HTTP", exc.code, exc.read().decode("utf-8", "replace")[:1200])
except Exception as exc:
    print(type(exc).__name__, str(exc)[:500])
