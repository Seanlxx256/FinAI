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
import time
import urllib.error
import urllib.request
import http.client
from dataclasses import dataclass, field

ENV_ENDPOINT = "QIS_MODEL_ENDPOINT"
ENV_API_KEY = "QIS_MODEL_API_KEY"
ENV_MODEL_ID = "QIS_MODEL_ID"
ENV_ALLOW_HOSTS = "QIS_MODEL_ALLOWED_HOSTS"

DEFAULT_ALLOWED_HOSTS = ("api.openai.com", "api.anthropic.com",
                         "generativelanguage.googleapis.com")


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
    def __init__(self, deadline):
        super().__init__()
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
    retryable: bool = False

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
                 allowed_hosts: tuple[str, ...] = DEFAULT_ALLOWED_HOSTS):
        from urllib.parse import urlsplit
        parts = urlsplit(endpoint)
        if parts.scheme != "https":
            raise ValueError("model endpoint must be https")
        if parts.hostname not in allowed_hosts:
            raise ValueError(f"model host {parts.hostname!r} is not on the allowlist")
        if parts.username or parts.password or parts.fragment or parts.port not in (None, 443):
            raise ValueError("model endpoint must use port 443 without userinfo or fragment")
        if not api_key:
            raise ValueError("model credential is empty")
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
            return cls(endpoint, key, model, DEFAULT_ALLOWED_HOSTS + extra)
        except ValueError as exc:
            return UnavailableClient(f"configuration_rejected: {exc}")

    def complete(self, *, system: str, user: str, max_output_tokens: int,
                 timeout: float) -> ModelResponse:
        body = json.dumps({"model": self.model_id,
                           "messages": [{"role": "system", "content": system},
                                        {"role": "user", "content": user}],
                           "max_tokens": max_output_tokens, "temperature": 0}).encode()
        req = urllib.request.Request(self.endpoint, data=body, headers={
            "Content-Type": "application/json",
            "Authorization": "Bearer " + self._key,
        })
        t0 = time.monotonic()
        try:
            if timeout <= 0:
                raise TimeoutError("model call has no remaining time")
            opener = urllib.request.build_opener(NoRedirect(), DeadlineHTTPSHandler(t0 + timeout))
            with opener.open(req, timeout=timeout) as resp:
                raw = resp.read(2_000_001)
                if len(raw) > 2_000_000:
                    raise ValueError("model response exceeds size limit")
                payload = json.loads(raw.decode("utf-8"))
            if time.monotonic() - t0 > timeout:
                raise TimeoutError("model response deadline exceeded")
        except (urllib.error.URLError, TimeoutError, OSError, ValueError) as exc:
            if isinstance(exc, urllib.error.HTTPError):
                exc.close()
            return ModelResponse(error=redact(f"{type(exc).__name__}: {exc}", self._secrets),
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
                                 latency_ms=latency, model_id=self.model_id)
        return ModelResponse(
            text=text, input_tokens=int(usage.get("prompt_tokens", 0)),
            output_tokens=int(usage.get("completion_tokens", 0)),
            usage_known=known, latency_ms=latency, finish_reason=finish,
            model_id=payload.get("model", self.model_id))
