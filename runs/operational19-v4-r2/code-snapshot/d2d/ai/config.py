"""Local model settings and a smoke probe that sends no project documents."""

import json
import os
import re
import stat
from pathlib import Path
from urllib.parse import urlsplit
from .usage import ENV_DB, ENV_PRICES, scope

from .client import (DEFAULT_ALLOWED_HOSTS, ENV_ALLOW_HOSTS, ENV_API_KEY, ENV_ENDPOINT,
                     ENV_MODEL_ID, ENV_PROFILE, ENV_TRANSPORT, EnvHttpClient, model_tls_context)


_REQUIRED = (ENV_ENDPOINT, ENV_MODEL_ID, ENV_API_KEY)
_KEYS = set(_REQUIRED) | {ENV_ALLOW_HOSTS, ENV_PROFILE, ENV_TRANSPORT, ENV_DB, ENV_PRICES}
_PLACEHOLDER = "REPLACE_ME"
_MAX_CONFIG_CHARS = 16000


def read_env_file(path):
    """Read literal assignments. Never evaluate shell syntax or expand variables."""
    path = Path(path)
    with path.open(encoding="utf-8") as stream:
        metadata = os.fstat(stream.fileno())
        if not stat.S_ISREG(metadata.st_mode) or metadata.st_mode & 0o077:
            raise ValueError("model config must be a private regular file; use chmod 600")
        content = stream.read(_MAX_CONFIG_CHARS + 1)
    if len(content) > _MAX_CONFIG_CHARS:
        raise ValueError("model config exceeds the supported size")
    values = {}
    for line_number, raw in enumerate(content.splitlines(), start=1):
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        name, sep, value = line.partition("=")
        name, value = name.strip(), value.strip()
        if not sep or name not in _KEYS or name in values:
            raise ValueError(f"unsupported or duplicate model setting on line {line_number}")
        if value.startswith(("'", '"')):
            if len(value) < 2 or value[-1] != value[0]:
                raise ValueError(f"unterminated quoted model setting on line {line_number}")
            value = value[1:-1]
        values[name] = value
    return values


def configure(path=None, environ=None):
    """Build a client and return a safe status report without performing I/O to providers."""
    env = os.environ if environ is None else environ
    try:
        values = read_env_file(path) if path is not None else {}
        values.update({key: env[key] for key in _KEYS if key in env})
        missing = [key for key in _REQUIRED if not values.get(key, "").strip()
                   or values[key].strip() == _PLACEHOLDER]
        if missing:
            return None, {"configuration": "incomplete", "missing": missing, "network_requests": 0}
        allowed = tuple(p.strip().lower() for p in values.get(ENV_ALLOW_HOSTS, "").split(",") if p.strip())
        if any(not re.fullmatch(r"[a-z0-9.-]+", host) for host in allowed):
            raise ValueError("additional model hosts must be literal DNS names")
        if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._:/-]{0,199}", values[ENV_MODEL_ID]):
            raise ValueError("invalid model identifier")
        if not re.fullmatch(r"[!-~]+", values[ENV_API_KEY]):
            raise ValueError("model credential contains unsupported whitespace or characters")
        if any(c.isspace() or ord(c) < 32 for c in values[ENV_ENDPOINT]):
            raise ValueError("model endpoint contains unsupported whitespace")
        client = EnvHttpClient(values[ENV_ENDPOINT], values[ENV_API_KEY], values[ENV_MODEL_ID],
                               DEFAULT_ALLOWED_HOSTS + allowed, profile=values.get(ENV_PROFILE, "chat"),
                               transport=values.get(ENV_TRANSPORT, "python"),
                               usage_db=values.get(ENV_DB), prices=values.get(ENV_PRICES))
        if client.transport == "macos_curl":
            trust_store, ca_count = "macos_native", None
        else:
            context, trust_store = model_tls_context()
            ca_count = context.cert_store_stats()["x509_ca"]
    except (OSError, UnicodeError, ValueError):
        return None, {"configuration": "invalid", "network_requests": 0,
                      "detail": "check file access, private permissions, literal CA_EVIDENCE_MODEL settings and endpoint format"}
    return client, {"configuration": "ready", "endpoint_host": urlsplit(client.endpoint).hostname,
                    "model_id": client.model_id, "request_profile": client.profile, "network_requests": 0,
                    "transport": client.transport, "tls_trust_store": trust_store, "tls_ca_count": ca_count}


def smoke_test(client):
    """Send one fixed, non-document prompt and report only non-sensitive diagnostics."""
    with scope(task="model-check", task_id="connectivity-probe"):
        response = client.complete(
            system="Reply with exactly one JSON object and no surrounding text.",
            user='Return {"ca_evidence_probe":"ok"}.',
            max_output_tokens=128,
            timeout=15,
        )
    received = None
    if response.ok and response.finish_reason != "length":
        try:
            received = json.loads(response.text)
        except (ValueError, TypeError):
            pass
    passed = received == {"ca_evidence_probe": "ok"}
    if passed:
        status = "passed"
    elif not response.ok:
        # Never include a provider error body or a possibly sensitive endpoint path.
        http = re.match(r"HTTPError: HTTP Error (\d{3})\b", response.error)
        status = response.error_kind or (f"http_{http[1]}" if http else "provider_or_transport_error")
    else:
        status = "unexpected_or_truncated_response"
    return {"status": status, "network_requests": int(not response.skipped and not response.cached), "latency_ms": response.latency_ms,
            "usage_event_id": response.usage_event_id,
            "input_tokens": response.input_tokens if response.usage_known else None,
            "output_tokens": response.output_tokens if response.usage_known else None}
