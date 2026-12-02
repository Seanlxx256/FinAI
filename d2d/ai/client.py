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

import json
import os
import socket
import ssl
import subprocess
import sys
import time
import urllib.error
import urllib.request
import http.client
from dataclasses import dataclass, field
from pathlib import Path

ENV_ENDPOINT = "CA_EVIDENCE_MODEL_ENDPOINT"
ENV_API_KEY = "CA_EVIDENCE_MODEL_API_KEY"
ENV_MODEL_ID = "CA_EVIDENCE_MODEL_ID"
ENV_ALLOW_HOSTS = "CA_EVIDENCE_MODEL_ALLOWED_HOSTS"
ENV_PROFILE = "CA_EVIDENCE_MODEL_PROFILE"
ENV_TRANSPORT = "CA_EVIDENCE_MODEL_TRANSPORT"

DEFAULT_ALLOWED_HOSTS = ("api.openai.com",)
REQUEST_PROFILES = {"chat", "completion_tokens"}
_SYSTEM_CURL = "/usr/bin/curl"
_MAX_RESPONSE_BYTES = 2_000_000


class ModelTransportError(OSError):
    def __init__(self, kind):
        super().__init__(kind)
        self.kind = kind


def _macos_post(endpoint, api_key, body, timeout):
    """Use system curl's native trust. Pass credentials through stdin only."""
    # curl config accepts double-quoted values and escaped backslashes/quotes.
    config = ('header = ' + json.dumps('Authorization: Bearer ' + api_key) + '\n'
              'data-binary = ' + json.dumps(body.decode('ascii')) + '\n')
    env = {k: v for k, v in os.environ.items() if k not in (ENV_API_KEY, "OPENAI_API_KEY")}
    try:
        result = subprocess.run(
            [_SYSTEM_CURL, "--disable", "--silent", "--show-error", "--proto", "=https",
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
        raise urllib.error.HTTPError(endpoint, code, "model request rejected", None, None)
    return raw


def model_tls_context():
    """Keep verification active when macOS Python has no default CA bundle."""
    context = ssl.create_default_context()
    paths = ssl.get_default_verify_paths()
    system_bundle = Path("/etc/ssl/cert.pem")
    explicit_trust = any(os.environ.get(name) for name in ("SSL_CERT_FILE", "SSL_CERT_DIR"))
    if (sys.platform == "darwin" and not explicit_trust and not paths.cafile and not paths.capath
            and system_bundle.is_file()):
        context.load_verify_locations(cafile=str(system_bundle))
        return context, "macos_system_bundle"
    return context, "python_default"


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
                 transport: str = "python"):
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
        self.profile = profile
        if transport != "python" and (transport != "macos_curl" or sys.platform != "darwin"
                                      or not Path(_SYSTEM_CURL).is_file()):
            raise ValueError("unsupported model transport")
        self.transport = transport
        self.endpoint = endpoint
        self.model_id = model_id
        self._key = api_key
        self._secrets = [api_key]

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
        request = {"model": self.model_id,
                   "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}]}
        if self.profile == "completion_tokens":
            request["max_completion_tokens"] = max_output_tokens
        else:
            request.update(max_tokens=max_output_tokens, temperature=0)
        body = json.dumps(request).encode()
        t0 = time.monotonic()
        try:
            if timeout <= 0:
                raise TimeoutError("model call has no remaining time")
            if self.transport == "macos_curl":
                raw = _macos_post(self.endpoint, self._key, body, timeout)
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
            if isinstance(exc, urllib.error.HTTPError):
                exc.close()
            return ModelResponse(error=redact(f"{type(exc).__name__}: {exc}", self._secrets),
                                 error_kind=_request_error(exc),
                                 latency_ms=int((time.monotonic() - t0) * 1000),
                                 model_id=self.model_id,
                                 retryable=(exc.code in (429, 500, 502, 503, 504)
                                            if isinstance(exc, urllib.error.HTTPError)
                                            else isinstance(exc, (urllib.error.URLError, TimeoutError))))
        latency = int((time.monotonic() - t0) * 1000)
        try:
            if not isinstance(payload, dict):
                raise TypeError("provider payload must be an object")
            usage = payload.get("usage")
            if usage is None:
                usage = {}
            text = payload["choices"][0]["message"]["content"]
            finish = payload["choices"][0].get("finish_reason", "")
            if not isinstance(text, str) or not isinstance(finish, str) or not isinstance(usage, dict):
                raise TypeError("invalid provider field type")
            known = "prompt_tokens" in usage and "completion_tokens" in usage
            for k in ("prompt_tokens", "completion_tokens"):
                if k in usage and (type(usage[k]) is not int or usage[k] < 0):
                    raise ValueError("invalid provider token count")
        except (KeyError, IndexError, TypeError, ValueError):
            return ModelResponse(error="invalid_provider_response",
                                 error_kind="invalid_provider_response",
                                 latency_ms=latency, model_id=self.model_id)
        return ModelResponse(
            text=text, input_tokens=int(usage.get("prompt_tokens", 0)),
            output_tokens=int(usage.get("completion_tokens", 0)),
            usage_known=known, latency_ms=latency, finish_reason=finish,
            model_id=payload.get("model", self.model_id))
