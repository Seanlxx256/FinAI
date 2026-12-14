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
body = json.dumps({
    "model": "qwen3.8-max",
    "messages": [{"role": "user", "content": "Reply with OK."}],
    "max_tokens": 10,
    "temperature": 0,
}).encode()
try:
    raw = _system_curl_post(_WINDOWS_CURL, env["CA_EVIDENCE_MODEL_ENDPOINT"], env["CA_EVIDENCE_MODEL_API_KEY"], body, 30)
    print("OK", raw[:500])
except urllib.error.HTTPError as exc:
    print("HTTP", exc.code)
    try:
        print("BODY", exc.read(4000).decode("utf-8", "replace"))
    except Exception as inner:
        print("BODY_ERR", type(inner).__name__)
except Exception as exc:
    print("ERR", type(exc).__name__, str(exc)[:1000])
