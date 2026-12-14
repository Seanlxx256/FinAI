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
model = "deepseek-v4.1-flash"

def probe(name, url, body):
    try:
        payload = json.loads(_system_curl_post(_WINDOWS_CURL, url, key,
                                               json.dumps(body).encode(), 60))
        print(name, "OK", "status=", payload.get("status"),
              "outputs=", len(payload.get("output") or []),
              "choices=", len(payload.get("choices") or []))
    except urllib.error.HTTPError as exc:
        raw = exc.read().decode("utf-8", "replace")
        try:
            err = json.loads(raw)
            print(name, "HTTP", exc.code, json.dumps(err.get("error") or err, ensure_ascii=False)[:800])
        except Exception:
            print(name, "HTTP", exc.code, raw[:800])
    except Exception as exc:
        print(name, type(exc).__name__, str(exc)[:300])

probe("responses", responses, {
    "model": model,
    "input": [{"role": "user", "content": "Reply with OK."}],
    "store": False, "max_output_tokens": 16,
})
probe("chat", base, {
    "model": model,
    "messages": [{"role": "user", "content": "Reply with OK."}],
    "max_tokens": 16, "temperature": 0,
})
