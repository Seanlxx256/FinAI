"""Replaceable model clients. Credentials come from the environment only.

Three implementations, deliberately distinguishable in every report:

* FixtureClient    - deterministic, SIMULATED. Exercises control logic offline.
* EnvHttpClient    - real provider over HTTPS, built only when explicitly enabled
                     and credentials are present.
* UnavailableClient- returns a named skip. The rule path continues regardless.

No client can reach an arbitrary host: the endpoint must be https and on an
allowlist. No client logs a credential, and an error string is redacted before it
is stored. A model failure is a recorded outcome, never an exception that kills
the run.
"""

from __future__ import annotations

import io
import json
import os
import re
import socket
import ssl
import sqlite3
import subprocess
import sys
import time
import urllib.error
import urllib.request
import http.client
from dataclasses import dataclass, field
from pathlib import Path
from ..transport import verified_tls_context as model_tls_context
from .usage import UsageStore, read_prices, request_hash

ENV_ENDPOINT = "CA_EVIDENCE_MODEL_ENDPOINT"
ENV_API_KEY = "CA_EVIDENCE_MODEL_API_KEY"
ENV_MODEL_ID = "CA_EVIDENCE_MODEL_ID"
ENV_ALLOW_HOSTS = "CA_EVIDENCE_MODEL_ALLOWED_HOSTS"
ENV_PROFILE = "CA_EVIDENCE_MODEL_PROFILE"
ENV_TRANSPORT = "CA_EVIDENCE_MODEL_TRANSPORT"

DEFAULT_ALLOWED_HOSTS = ("api.openai.com",)
REQUEST_PROFILES = {"chat", "completion_tokens", "responses_web", "qwen_chat",
                    "qwen_responses_web", "qwen_chat_turbo", "qwen_chat_web_turbo"}


def is_qwen_host(host):
    return bool(host and (
        host in {"dashscope.aliyuncs.com", "dashscope-intl.aliyuncs.com", "dashscope-us.aliyuncs.com"}
        or re.fullmatch(r"[a-z0-9-]+\.(?:cn-beijing|ap-southeast-1|cn-hongkong|us-east-1|eu-central-1|ap-northeast-1)\.maas\.aliyuncs\.com", host)
    ))
_SYSTEM_CURL = "/usr/bin/curl"
_WINDOWS_CURL = Path(os.environ.get("SystemRoot", r"C:\Windows")) / "System32" / "curl.exe"
_MAX_RESPONSE_BYTES = 2_000_000


class ModelTransportError(OSError):
    def __init__(self, kind):
        super().__init__(kind)
        self.kind = kind


def _macos_post(endpoint, api_key, body, timeout):
    return _system_curl_post(_SYSTEM_CURL, endpoint, api_key, body, timeout)


def _system_curl_post(curl_path, endpoint, api_key, body, timeout):
    """Use system curl's native trust. Pass credentials through stdin only."""
    # curl config accepts double-quoted values and escaped backslashes/quotes.
    config = ('header = ' + json.dumps('Authorization: Bearer ' + api_key) + '\n'
              'data-binary = ' + json.dumps(body.decode('ascii')) + '\n')
    env = {k: v for k, v in os.environ.items() if k not in (ENV_API_KEY, "OPENAI_API_KEY")}
    try:
        result = subprocess.run(
            [str(curl_path), "--disable", "--silent", "--show-error", "--proto", "=https",
             "--connect-timeout", str(timeout), "--max-time", str(timeout),
             "--max-filesize", str(_MAX_RESPONSE_BYTES), "--header", "Content-Type: application/json",
             "--config", "-", "--write-out", "\n%{http_code}", "--url", endpoint],
            input=config.encode('ascii'), capture_output=True, timeout=timeout, env=env)
    except subprocess.TimeoutExpired:
        raise TimeoutError("model response deadline exceeded") from None
    if result.returncode:
        known = {6: "dns_lookup_failed", 7: "connection_failed", 28: "request_timeout",
                 35: "tls_error", 51: "tls_certificate_verification_failed",
                 60: "tls_certificate_verification_failed", 63: "response_too_large",
                 77: "tls_trust_store_error"}
        raise ModelTransportError(known.get(result.returncode, "provider_or_transport_error"))
    raw, separator, status = result.stdout.rpartition(b"\n")
    if not separator or len(status) != 3 or not status.isdigit() or len(raw) > _MAX_RESPONSE_BYTES:
        raise ValueError("invalid provider response")
    code = int(status)
    if not 200 <= code < 300:
        raise urllib.error.HTTPError(endpoint, code, "model request rejected", None, io.BytesIO(raw))
    return raw


def _request_error(exc):
    if isinstance(exc, ModelTransportError):
        return exc.kind
    if isinstance(exc, urllib.error.HTTPError):
        return f"http_{exc.code}"
    reason = exc.reason if isinstance(exc, urllib.error.URLError) else exc
    if isinstance(reason, ssl.SSLCertVerificationError):
        return "tls_certificate_verification_failed"
    if isinstance(reason, ssl.SSLError):
        return "tls_error"
    if isinstance(reason, socket.gaierror):
        return "dns_lookup_failed"
    if isinstance(reason, TimeoutError):
        return "request_timeout"
    if isinstance(reason, ConnectionRefusedError):
        return "connection_refused"
    if isinstance(reason, ConnectionResetError):
        return "connection_reset"
    if isinstance(reason, ValueError):
        return "invalid_provider_response"
    return "provider_or_transport_error"


class NoRedirect(urllib.request.HTTPRedirectHandler):
    """Credentials never follow a redirect, including same-host redirects."""
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        if fp is not None:
            fp.close()
        raise urllib.error.HTTPError(req.full_url, code, "model_redirect_refused", headers, None)


class DeadlineSocket:
    """Set a remaining-time timeout before every underlying socket read."""
    def __init__(self, sock, deadline):
        self.sock, self.deadline = sock, deadline

    def __getattr__(self, name):
        return getattr(self.sock, name)

    def recv_into(self, *args):
        remaining = self.deadline - time.monotonic()
        if remaining <= 0:
            raise TimeoutError("model response deadline exceeded")
        self.sock.settimeout(remaining)
        return self.sock.recv_into(*args)

    def makefile(self, mode="r", buffering=None, **kwargs):
        import io
        import socket
        if mode != "rb":
            raise ValueError("model response requires binary reading")
        # SocketIO owns a reference via the socket's makefile accounting.
        self.sock._io_refs += 1
        return io.BufferedReader(socket.SocketIO(self, "rb"))


class DeadlineHTTPSConnection(http.client.HTTPSConnection):
    def __init__(self, *args, deadline, **kwargs):
        self.deadline = deadline
        super().__init__(*args, **kwargs)

    def connect(self):
        remaining = self.deadline - time.monotonic()
        if remaining <= 0:
            raise TimeoutError("model connection deadline exceeded")
        self.timeout = min(self.timeout, remaining)
        super().connect()
        self.sock = DeadlineSocket(self.sock, self.deadline)


class DeadlineHTTPSHandler(urllib.request.HTTPSHandler):
    def __init__(self, deadline, *, context=None):
        super().__init__(context=context)
        self.deadline = deadline

    def https_open(self, req):
        return self.do_open(lambda *a, **kw: DeadlineHTTPSConnection(*a, deadline=self.deadline, **kw), req)


@dataclass
class ModelResponse:
    text: str = ""
    input_tokens: int = 0
    output_tokens: int = 0
    usage_known: bool = False
    latency_ms: int = 0
    finish_reason: str = ""
    error: str = ""
    simulated: bool = False
    model_id: str = ""
    # A client that never issued a request (no credentials, disabled, misconfigured).
    # Distinct from a call that was made and failed: it must not consume budget or
    # appear as spend in the cost ledger.
    skipped: bool = False
    cached: bool = False
    retryable: bool = False
    error_kind: str = ""
    cached_input_tokens: int | None = None
    service_tier: str = ""
    usage_event_id: str | None = None
    input_reported: bool = False
    output_reported: bool = False
    web_search_calls: int | None = 0

    @property
    def ok(self) -> bool:
        return not self.error


def estimate_tokens(text: str) -> int:
    """Deterministic estimate, always labelled as an estimate downstream."""
    return max(1, (len(text) + 3) // 4)


def redact(text: str, secrets: list[str]) -> str:
    out = text
    for s in secrets:
        if s:
            out = out.replace(s, "[REDACTED]")
    return out


class FixtureClient:
    """SIMULATED client. Reports simulated=True on every response."""

    def __init__(self, responses: list[str] | list[dict], model_id: str = "fixture-model",
                 usage_known: bool = True, latency_ms: int = 5,
                 error: str = "", finish_reason: str = "stop"):
        self.model_id = model_id
        self._responses = list(responses)
        self._i = 0
        self._usage_known = usage_known
        self._latency = latency_ms
        self._error = error
        self._finish = finish_reason
        self.calls: list[dict] = []

    def complete(self, *, system: str, user: str, max_output_tokens: int,
                 timeout: float) -> ModelResponse:
        self.calls.append({"system_chars": len(system), "user_chars": len(user),
                           "max_output_tokens": max_output_tokens, "timeout": timeout})
        if self._error:
            return ModelResponse(error=self._error, simulated=True, model_id=self.model_id,
                                 latency_ms=self._latency)
        if self._i >= len(self._responses):
            return ModelResponse(error="fixture exhausted", simulated=True,
                                 model_id=self.model_id)
        item = self._responses[self._i]
        self._i += 1
        text = item if isinstance(item, str) else json.dumps(item)
        return ModelResponse(text=text, input_tokens=estimate_tokens(system + user),
                             output_tokens=estimate_tokens(text),
                             usage_known=self._usage_known, latency_ms=self._latency,
                             finish_reason=self._finish, simulated=True, model_id=self.model_id)


class UnavailableClient:
    def __init__(self, reason: str = "no_credentials", model_id: str = "none"):
        self.model_id = model_id
        self.reason = reason

    def complete(self, **kwargs) -> ModelResponse:
        return ModelResponse(error=f"skipped: {self.reason}", model_id=self.model_id,
                             skipped=True)


class EnvHttpClient:
    """Real provider call. Constructed only with explicit enablement + credentials."""

    def __init__(self, endpoint: str, api_key: str, model_id: str,
                 allowed_hosts: tuple[str, ...] = DEFAULT_ALLOWED_HOSTS, *, profile: str = "chat",
                 transport: str = "python", usage_db=None, prices=None):
        from urllib.parse import urlsplit
        parts = urlsplit(endpoint)
        if parts.scheme != "https":
            raise ValueError("model endpoint must be https")
        if parts.hostname not in allowed_hosts:
            raise ValueError(f"model host {parts.hostname!r} is not on the allowlist")
        if parts.username or parts.password or parts.query or parts.fragment or parts.port not in (None, 443):
            raise ValueError("model endpoint must use port 443 without credentials, query or fragment")
        if not api_key or not api_key.isascii() or not api_key.isprintable() or any(c.isspace() for c in api_key):
            raise ValueError("model credential must be nonempty printable ASCII without whitespace")
        if profile not in REQUEST_PROFILES:
            raise ValueError("unsupported model request profile")
        if profile == "responses_web" and endpoint != "https://api.openai.com/v1/responses":
            raise ValueError("web search requires the official OpenAI Responses endpoint")
        if profile.startswith("qwen_"):
            expected_path = ("/compatible-mode/v1/responses" if profile == "qwen_responses_web"
                             else "/compatible-mode/v1/chat/completions")
            if not is_qwen_host(parts.hostname) or parts.path != expected_path:
                raise ValueError("Qwen requires an Alibaba Model Studio compatible endpoint")
        self.profile = profile
        valid_transport = (transport == "python"
                           or (transport == "macos_curl" and sys.platform == "darwin"
                               and Path(_SYSTEM_CURL).is_file())
                           or (transport == "windows_curl" and sys.platform == "win32"
                               and _WINDOWS_CURL.is_file()))
        if not valid_transport:
            raise ValueError("unsupported model transport")
        self.transport = transport
        self.usage_store = UsageStore(parts.hostname, model_id, usage_db, prices)
        self.usage_receipt_sink = None
        self.endpoint = endpoint
        self.model_id = model_id
        self._key = api_key
        self._secrets = [api_key]

    def web_search_client(self):
        from urllib.parse import urlsplit
        if self.profile == "qwen_chat_turbo":
            host = urlsplit(self.endpoint).hostname
            return EnvHttpClient(self.endpoint, self._key, self.model_id, (host,),
                                 profile="qwen_chat_web_turbo", transport=self.transport,
                                 usage_db=self.usage_store.path, prices=self.usage_store.prices)
        if self.profile == "qwen_chat":
            parts = urlsplit(self.endpoint)
            endpoint = f"https://{parts.hostname}/compatible-mode/v1/responses"
            return EnvHttpClient(endpoint, self._key, self.model_id, (parts.hostname,),
                                 profile="qwen_responses_web", transport=self.transport,
                                 usage_db=self.usage_store.path, prices=self.usage_store.prices)
        if urlsplit(self.endpoint).hostname != 'api.openai.com':
            raise ValueError('OpenAI web search requires the existing OpenAI credential')
        return EnvHttpClient('https://api.openai.com/v1/responses', self._key, self.model_id,
                             profile='responses_web', transport=self.transport,
                             usage_db=self.usage_store.path, prices=self.usage_store.prices)

    @classmethod
    def from_env(cls):
        endpoint = os.environ.get(ENV_ENDPOINT, "")
        key = os.environ.get(ENV_API_KEY, "")
        model = os.environ.get(ENV_MODEL_ID, "")
        if not (endpoint and key and model):
            return UnavailableClient("no_credentials")
        extra = tuple(h.strip() for h in os.environ.get(ENV_ALLOW_HOSTS, "").split(",") if h.strip())
        try:
            return cls(endpoint, key, model, DEFAULT_ALLOWED_HOSTS + extra,
                       profile=os.environ.get(ENV_PROFILE, "chat"),
                       transport=os.environ.get(ENV_TRANSPORT, "python"))
        except ValueError as exc:
            return UnavailableClient(f"configuration_rejected: {exc}")

    def complete(self, *, system: str, user: str, max_output_tokens: int,
                 timeout: float) -> ModelResponse:
        estimate = estimate_tokens(system + user)
        fingerprint = request_hash(self.model_id, self.profile, system, user, max_output_tokens)
        try:
            try:
                prices = read_prices(self.usage_store.prices)
            except (ValueError, KeyError, TypeError, OSError):
                reason = "invalid_price_table"
                event = self.usage_store.start(fingerprint, state="suppressed", reason=reason)
                return ModelResponse(skipped=True, error=reason, error_kind=reason, model_id=self.model_id,
                                     usage_event_id=event)
            event = self.usage_store.start(fingerprint, input_estimate=estimate, output_limit=max_output_tokens)
        except (OSError, sqlite3.Error):
            return ModelResponse(skipped=True, error="usage_ledger_unavailable", error_kind="usage_ledger_unavailable",
                                 model_id=self.model_id)
        try:
            response = self._send(system, user, max_output_tokens, timeout)
        except Exception:
            # No exception body or provider content belongs in the usage database.
            self.usage_store.finish(event, ModelResponse(error="transport failed", error_kind="client_exception",
                                                         model_id=self.model_id), estimate, prices)
            raise
        response.usage_event_id = event
        self.usage_store.finish(event, response, estimate, prices)
        return response

    def _send(self, system, user, max_output_tokens, timeout):
        chat_web = self.profile == "qwen_chat_web_turbo"
        web = self.profile in ('responses_web', 'qwen_responses_web')
        if chat_web:
            system += (' Return a JSON object with a results array. Each element must have a url and title. '
                       'Use only URLs actually found in the search. Return an empty array if no source matches.')
        request = {"model": self.model_id,
                   "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}]}
        if self.profile == "qwen_responses_web":
            request = dict(model=self.model_id, input=request["messages"], store=False,
                           max_output_tokens=max_output_tokens, reasoning={"effort": "low"},
                           tools=[{"type": "web_search"}])
        elif web:
            request = dict(model=self.model_id, instructions=system, input=user, store=False,
                           max_output_tokens=max_output_tokens, max_tool_calls=1, tool_choice='required',
                           tools=[{"type":"web_search","search_context_size":"low"}],
                           include=["web_search_call.action.sources"])
        elif self.profile == "completion_tokens":
            request["max_completion_tokens"] = max_output_tokens
        else:
            from urllib.parse import urlsplit
            request.update(max_tokens=max_output_tokens, temperature=0)
            allow_thinking = os.environ.get("CA_EVIDENCE_ENABLE_THINKING", "").strip().lower() in ("1", "true", "yes")
            if not allow_thinking and (
                self.profile in ("qwen_chat", "qwen_chat_turbo", "qwen_chat_web_turbo")
                or is_qwen_host(urlsplit(self.endpoint).hostname)
            ):
                request["enable_thinking"] = False
            if chat_web:
                request.update(enable_search=True, include_tool_usage=True,
                               search_options={"search_strategy": "turbo", "forced_search": True,
                                               "enable_source": True},
                               response_format={"type": "json_object"})
        body = json.dumps(request).encode()
        t0 = time.monotonic()
        try:
            if timeout <= 0:
                raise TimeoutError("model call has no remaining time")
            if self.transport == "macos_curl":
                raw = _macos_post(self.endpoint, self._key, body, timeout)
            elif self.transport == "windows_curl":
                raw = _system_curl_post(_WINDOWS_CURL, self.endpoint, self._key, body, timeout)
            else:
                req = urllib.request.Request(self.endpoint, data=body, headers={
                    "Content-Type": "application/json", "Authorization": "Bearer " + self._key})
                context, _ = model_tls_context()
                opener = urllib.request.build_opener(NoRedirect(), DeadlineHTTPSHandler(t0 + timeout, context=context))
                with opener.open(req, timeout=timeout) as resp:
                    raw = resp.read(_MAX_RESPONSE_BYTES + 1)
            if len(raw) > _MAX_RESPONSE_BYTES:
                raise ValueError("model response exceeds size limit")
            payload = json.loads(raw.decode("utf-8"))
            if time.monotonic() - t0 > timeout:
                raise TimeoutError("model response deadline exceeded")
        except (urllib.error.URLError, TimeoutError, OSError, ValueError) as exc:
            latency = int((time.monotonic() - t0) * 1000)
            response = ModelResponse(model_id=self.model_id, latency_ms=latency)
            if isinstance(exc, urllib.error.HTTPError):
                try:
                    if time.monotonic() - t0 < timeout:
                        raw_error = exc.read(_MAX_RESPONSE_BYTES + 1)
                        if len(raw_error) <= _MAX_RESPONSE_BYTES:
                            response = self._provider_usage(json.loads(raw_error), latency)
                except (OSError, ValueError, KeyError, TypeError, http.client.HTTPException):
                    pass
                finally:
                    exc.close()
            response.error = redact(f"{type(exc).__name__}: {exc}", self._secrets)
            response.error_kind = _request_error(exc)
            if web or chat_web:
                response.web_search_calls = None
            response.retryable = (exc.code in (429, 500, 502, 503, 504) if isinstance(exc, urllib.error.HTTPError)
                                  else isinstance(exc, (urllib.error.URLError, TimeoutError)))
            return response
        latency = int((time.monotonic() - t0) * 1000)
        try:
            response = self._provider_usage(payload, latency)
        except (KeyError, TypeError, ValueError):
            return ModelResponse(error="invalid_provider_response", error_kind="invalid_provider_response",
                                 latency_ms=latency, model_id=self.model_id,
                                 web_search_calls=None if web or chat_web else 0)
        if chat_web:
            return self._qwen_chat_search_sources(payload, response)
        if web:
            return self._web_sources(payload, response)
        try:
            text = payload["choices"][0]["message"]["content"]
            finish = payload["choices"][0].get("finish_reason", "")
            if not isinstance(text, str) or not isinstance(finish, str):
                raise TypeError("invalid provider content")
            response.text, response.finish_reason = text, finish
        except (KeyError, IndexError, TypeError):
            response.error = response.error_kind = "invalid_provider_response"
        return response

    def _qwen_chat_search_sources(self, payload, response):
        from urllib.parse import urlsplit

        try:
            count = payload["usage"]["x_tools"]["search"]["count"]
        except (KeyError, TypeError):
            count = None
        response.web_search_calls = count if type(count) is int and count >= 0 else None
        if not response.web_search_calls:
            response.error = response.error_kind = "web_search_not_confirmed"
            return response
        # Prefer the provider's own search_info.search_results. These URLs come
        # from the search backend, unlike URLs embedded in the model answer.
        source_results = ((payload.get("search_info") or {}).get("search_results")
                          if isinstance(payload.get("search_info"), dict) else None)
        hits = {}
        source_status = "unverified_search_leads"
        if isinstance(source_results, list):
            for item in source_results:
                if not isinstance(item, dict):
                    continue
                url, title = item.get("url"), item.get("title")
                if not isinstance(url, str) or len(url) > 2050 or any(c.isspace() for c in url):
                    continue
                try:
                    parts = urlsplit(url)
                    if parts.scheme == "https" and parts.hostname and not (parts.username or parts.password):
                        hits.setdefault(url, title[:200] if isinstance(title, str) else "")
                except ValueError:
                    continue
            if hits:
                source_status = "provider_search_sources"
        if not hits:
            try:
                choice = payload["choices"][0]
                results = json.loads(choice["message"]["content"])["results"]
                if choice["finish_reason"] != "stop" or not isinstance(results, list):
                    raise ValueError("search result incomplete")
            except (IndexError, KeyError, TypeError, ValueError):
                response.error = response.error_kind = "invalid_search_result"
                return response
            for item in results:
                if not isinstance(item, dict):
                    continue
                url, title = item.get("url"), item.get("title")
                if not isinstance(url, str) or len(url) > 2050 or any(c.isspace() for c in url):
                    continue
                try:
                    parts = urlsplit(url)
                    if parts.scheme == "https" and parts.hostname and not (parts.username or parts.password):
                        hits.setdefault(url, title[:200] if isinstance(title, str) else "")
                except ValueError:
                    continue
        approved = [{"url": url, "title": title} for url, title in list(hits.items())[:64]]
        response.text = redact(json.dumps(dict(results=approved, source_count=len(hits),
                                               retained_count=len(approved),
                                               response_status=source_status)), self._secrets)
        response.finish_reason = "stop"
        return response

    def _web_sources(self, payload, response):
        output = payload.get('output')
        calls = [item for item in output if isinstance(item,dict) and item.get('type')=='web_search_call'] if isinstance(output,list) else []
        response.web_search_calls = len(calls) if isinstance(output,list) else None
        completed = [call for call in calls if call.get('status')=='completed']
        if self.profile == "qwen_responses_web":
            tool_usage = payload.get("tool_usage") or {}
            search_usage = tool_usage.get("web_search") or {}
            count = search_usage.get("num_requests")
            if type(count) is int and count >= 0:
                response.web_search_calls = count
        hits = {}
        for item in output if isinstance(output,list) else []:
            if not isinstance(item,dict) or item.get('type')!='message' or not isinstance(item.get('content'),list):
                continue
            for part in item['content']:
                if not isinstance(part,dict) or not isinstance(part.get('annotations'),list):
                    continue
                for citation in part['annotations']:
                    if isinstance(citation,dict) and citation.get('type')=='url_citation' and isinstance(citation.get('url'),str):
                        hits[citation['url']] = citation.get('title') or ''
        for call in completed:
            action = call.get('action')
            sources = action.get('sources') if isinstance(action,dict) else None
            if isinstance(sources,list):
                for source in sources:
                    if isinstance(source,dict) and isinstance(source.get('url'),str):
                        hits.setdefault(source['url'], '')
        approved = [{"url": url, "title": title[:200] if isinstance(title,str) else ''}
                    for url,title in hits.items() if 0<len(url)<=2050]
        status = payload.get('status')
        status = status if status in ('completed','incomplete','failed','cancelled','queued','in_progress') else 'unknown'
        response.text = redact(json.dumps(dict(results=approved[:64], source_count=len(hits),
                                               retained_count=min(64,len(approved)),
                                               response_status=status)), self._secrets)
        if not completed or status not in ('completed','incomplete') or (status=='incomplete' and not approved):
            response.error = response.error_kind = 'web_search_not_completed'
            return response
        response.finish_reason = 'stop'
        return response

    def _provider_usage(self, payload, latency):
        if not isinstance(payload, dict):
            raise TypeError("provider payload must be an object")
        usage = payload.get("usage")
        if self.usage_receipt_sink is not None and isinstance(usage, dict):
            # Preserve only numeric billing fields, before normalizing the response into a ledger entry.
            receipt = {k: usage[k] for k in ("prompt_tokens", "completion_tokens", "total_tokens")
                       if type(usage.get(k)) is int}
            details = usage.get("prompt_tokens_details")
            if isinstance(details, dict) and type(details.get("cached_tokens")) is int:
                receipt["prompt_tokens_details"] = {"cached_tokens": details["cached_tokens"]}
            self.usage_receipt_sink(receipt)
        if usage is None:
            usage = {}
        if not isinstance(usage, dict):
            raise TypeError("invalid provider usage")
        if self.profile in ('responses_web', 'qwen_responses_web'):
            usage = {target:usage[source] for target,source in (
                ('prompt_tokens','input_tokens'), ('completion_tokens','output_tokens'),
                ('prompt_tokens_details','input_tokens_details')) if source in usage}
        for key in ("prompt_tokens", "completion_tokens"):
            if key in usage and (type(usage[key]) is not int or usage[key] < 0):
                raise ValueError("invalid provider token count")
        details = usage.get("prompt_tokens_details") or {}
        cached = details.get("cached_tokens") if isinstance(details, dict) else None
        if cached is not None and (type(cached) is not int or not 0 <= cached <= usage.get("prompt_tokens", 0)):
            raise ValueError("invalid cached token count")
        model = payload.get("model", self.model_id)
        tier = payload.get("service_tier") or "default"
        if not isinstance(model, str) or not isinstance(tier, str):
            raise ValueError("invalid model or service tier")
        return ModelResponse(input_tokens=usage.get("prompt_tokens", 0), output_tokens=usage.get("completion_tokens", 0),
                             usage_known="prompt_tokens" in usage and "completion_tokens" in usage,
                             latency_ms=latency, cached_input_tokens=cached, input_reported="prompt_tokens" in usage,
                             output_reported="completion_tokens" in usage, service_tier=tier, model_id=model)
