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
from dataclasses import dataclass, field

ENV_ENDPOINT = "QIS_MODEL_ENDPOINT"
ENV_API_KEY = "QIS_MODEL_API_KEY"
ENV_MODEL_ID = "QIS_MODEL_ID"
ENV_ALLOW_HOSTS = "QIS_MODEL_ALLOWED_HOSTS"

DEFAULT_ALLOWED_HOSTS = ("api.openai.com", "api.anthropic.com",
                         "generativelanguage.googleapis.com")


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
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                payload = json.loads(resp.read().decode("utf-8", "replace"))
        except (urllib.error.URLError, TimeoutError, OSError, json.JSONDecodeError) as exc:
            return ModelResponse(error=redact(f"{type(exc).__name__}: {exc}", self._secrets),
                                 latency_ms=int((time.monotonic() - t0) * 1000),
                                 model_id=self.model_id)
        latency = int((time.monotonic() - t0) * 1000)
        usage = payload.get("usage") or {}
        try:
            text = payload["choices"][0]["message"]["content"] or ""
            finish = payload["choices"][0].get("finish_reason", "")
        except (KeyError, IndexError, TypeError):
            return ModelResponse(error="provider response missing choices",
                                 latency_ms=latency, model_id=self.model_id)
        known = "prompt_tokens" in usage and "completion_tokens" in usage
        return ModelResponse(
            text=text, input_tokens=int(usage.get("prompt_tokens", 0)),
            output_tokens=int(usage.get("completion_tokens", 0)),
            usage_known=known, latency_ms=latency, finish_reason=finish,
            model_id=payload.get("model", self.model_id))