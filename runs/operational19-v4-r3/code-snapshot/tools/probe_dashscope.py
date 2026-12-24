import json
import os
import urllib.error
import urllib.request
from pathlib import Path

for line in Path(".env.ca-evidence").read_text().splitlines():
    if "=" in line and not line.startswith("#"):
        k, v = line.split("=", 1)
        os.environ[k.strip()] = v.strip()
endpoint = os.environ["CA_EVIDENCE_MODEL_ENDPOINT"]
key = os.environ["CA_EVIDENCE_MODEL_API_KEY"]
model = os.environ["CA_EVIDENCE_MODEL_ID"]
body = json.dumps({
    "model": model,
    "messages": [{"role": "user", "content": "Return JSON: {\"ok\": true}"}],
    "max_tokens": 32,
}).encode()
req = urllib.request.Request(endpoint, data=body, headers={
    "Content-Type": "application/json",
    "Authorization": "Bearer " + key,
})
try:
    with urllib.request.urlopen(req, timeout=60) as resp:
        print("STATUS", resp.status)
        print(resp.read(1000).decode("utf-8", "replace"))
except urllib.error.HTTPError as exc:
    print("STATUS", exc.code)
    print(exc.read(2000).decode("utf-8", "replace"))
