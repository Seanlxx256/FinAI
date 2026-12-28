"""Explicit, loopback-only Ollama transport for public evidence and bounded JSON tasks."""
import http.client
import json
import math
import re
import sqlite3
import time
from .client import ModelResponse, estimate_tokens
from .usage import UsageStore, request_hash

class LocalResearchClient:
    def __init__(self, model, *, usage_db=None):
        if not re.fullmatch(r"[a-z0-9][a-z0-9_.-]{0,63}:[a-z0-9][a-z0-9_.-]{0,63}",model) or "cloud" in model:
            raise ValueError("an explicitly installed local model tag is required")
        self.model_id=model
        self.usage_store=UsageStore("ollama.local",model,path=usage_db)

    def complete(self, *, system, user, max_output_tokens, timeout):
        if not math.isfinite(timeout) or timeout<=0 or not 1<=max_output_tokens<=2048:
            raise ValueError("invalid model limits")
        estimate=estimate_tokens(system+user)
        fp=request_hash("ollama-local-v1",self.model_id,system,user,max_output_tokens)
        try:
            eid=self.usage_store.start(fp,input_estimate=estimate,output_limit=max_output_tokens)
        except (OSError,sqlite3.Error):
            return ModelResponse(error="usage_ledger_unavailable",error_kind="usage_ledger_unavailable",skipped=True)
        start=time.monotonic()
        conn=http.client.HTTPConnection("127.0.0.1",11434,timeout=min(120,timeout))
        try:
            payload={"model":self.model_id,"stream":False,"format":"json","keep_alive":"1m",
                "messages":[{"role":"system","content":system},{"role":"user","content":user}],
                "options":{"temperature":0,"seed":42,"num_predict":max_output_tokens,"num_ctx":8192}}
            conn.request("POST","/api/chat",body=json.dumps(payload).encode(),headers={"Content-Type":"application/json"})
            resp=conn.getresponse()
            if resp.status!=200:raise ValueError("local_http_"+str(resp.status))
            raw=resp.read(262145)
            if len(raw)>262144:raise ValueError("local_response_too_large")
            data=json.loads(raw)
            if (data.get("model")!=self.model_id or data.get("done") is not True or
                    not isinstance(data.get("message",{}).get("content"),str)):
                raise ValueError("invalid_local_response")
            inp,out=data.get("prompt_eval_count"),data.get("eval_count")
            if type(inp) is not int or type(out) is not int or min(inp,out)<0:raise ValueError("missing_local_usage")
            r=ModelResponse(text=data["message"]["content"],input_tokens=inp,output_tokens=out,
                input_reported=True,output_reported=True,usage_known=True,finish_reason=data.get("done_reason",""),
                model_id=self.model_id)
        except (ValueError,TypeError,KeyError,AttributeError,OSError,http.client.HTTPException) as e:
            kind=str(e) if type(e) is ValueError and str(e).startswith("local_http_") else type(e).__name__
            r=ModelResponse(error=kind,error_kind=kind,model_id=self.model_id)
        finally:conn.close()
        r.latency_ms=round((time.monotonic()-start)*1000);r.usage_event_id=eid
        self.usage_store.finish(eid,r,estimate,("local-provider-fee-v1",
            {("ollama.local",self.model_id,"default"):{"input":0,"output":0,"cached_input":0}}))
        return r
