import sys
sys.path.insert(0, ".")
import tools.run_ca_agent as r
c = r.model_client()
print("client", type(c).__name__, getattr(c, "unavailable", None))
resp = c.complete(system="Return JSON only.", user='Return {"ok": true}', max_output_tokens=64, timeout=60)
print("type", type(resp).__name__)
for k in ("text", "input_tokens", "output_tokens", "latency_ms", "error", "finish_reason"):
    print(k, repr(getattr(resp, k, None)))
print("dict", getattr(resp, "__dict__", None))
