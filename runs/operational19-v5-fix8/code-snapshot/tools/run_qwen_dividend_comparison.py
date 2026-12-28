"""Run the same FinAI 11-question cohort against Alibaba Model Studio."""
import argparse
import json
import os
from pathlib import Path
import sys
from urllib.parse import urlsplit

import retarget_dividend_audit as audit

sys.path.insert(0, str(audit.ROOT))
from d2d.ai.client import EnvHttpClient, is_qwen_host


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", required=True, type=Path)
    args = parser.parse_args()
    base = urlsplit(os.environ.get("CA_QWEN_BASE_URL", "").rstrip("/"))
    host = base.hostname
    if (base.scheme != "https" or not is_qwen_host(host) or base.netloc != host
            or base.path != "/compatible-mode/v1" or base.query or base.fragment):
        raise SystemExit("Use the HTTPS Alibaba Model Studio base URL ending in /compatible-mode/v1.")
    key = os.environ.get("CA_EVIDENCE_MODEL_API_KEY", "")
    if not key:
        raise SystemExit("A Model Studio API key is required.")
    audit.MODEL = "qwen4-max"
    audit.MODEL_ENDPOINT = base.geturl() + "/chat/completions"
    audit.MODEL_PROFILE = "qwen_chat"
    os.environ["CA_EVIDENCE_MODEL_ALLOWED_HOSTS"] = host
    # Published Beijing/Global rate. Count cache at the ordinary rate for a conservative estimate.
    audit.PRICE_OVERRIDE = {"input": 1.413, "cached_input": 1.413, "output": 4.24}
    audit.SEARCH_USD = .000573411
    if host == "dashscope-intl.aliyuncs.com" or ".ap-southeast-1." in host:
        audit.PRICE_OVERRIDE = {"input": 1.50, "cached_input": 1.50, "output": 4.50}
        audit.SEARCH_USD = .01
    preflight_path = args.out.resolve().with_suffix(".preflight.json")
    client = EnvHttpClient(audit.MODEL_ENDPOINT, key, audit.MODEL, (host,),
                           profile=audit.MODEL_PROFILE,
                           usage_db=preflight_path.with_suffix(".sqlite"))
    chat = client.complete(system="Reply with a single JSON object.", user='Return {"ready": true}.',
                           max_output_tokens=64, timeout=20)
    results = {"model": audit.MODEL, "chat_ok": chat.ok, "chat_error": chat.error_kind,
               "response_model": chat.model_id, "chat_input_tokens": chat.input_tokens,
               "chat_output_tokens": chat.output_tokens,
               "rate_per_million_usd": audit.PRICE_OVERRIDE, "search_usd": audit.SEARCH_USD}
    if chat.ok:
        web = client.web_search_client().complete(
            system="You must use web search. Cite an official SEC URL in the answer.",
            user="Search for the official SEC EDGAR company filings search page.",
            max_output_tokens=640, timeout=35)
        details = json.loads(web.text) if web.text else {}
        results.update(web_ok=web.ok, web_error=web.error_kind, web_search_calls=web.web_search_calls,
                       source_count=details.get("source_count", 0), web_input_tokens=web.input_tokens,
                       web_output_tokens=web.output_tokens)
    preflight_path.write_text(json.dumps(results, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(results), flush=True)
    if not results.get("web_ok") or not results.get("source_count"):
        raise SystemExit("Preflight failed. The 11 questions were not started.")
    audit.main()


if __name__ == "__main__":
    main()