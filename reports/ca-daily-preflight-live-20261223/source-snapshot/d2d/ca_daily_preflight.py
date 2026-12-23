"""Daily-only preflight: no main-flow state and no implicit network/model calls.

The preflight reads the daily configuration, checks the local parser and native
transport requirements, inspects the model configuration without printing
credentials, and optionally probes the configured official sources and model.
It never imports or changes the standalone announcement defaults.
"""
from __future__ import annotations

import hashlib
import importlib.util
import json
import os
import platform
import re
import shutil
import ssl
import sys
import tempfile
import time
import urllib.error
import urllib.request
import zlib
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlsplit

DAILY_FILES = [
    "tools/run_ca_workflow.py",
    "tools/run_ca_daily_small.py",
    "tools/evaluate_ca_daily_small.py",
    "d2d/ca_search_core.py",
    "d2d/ca_daily_runtime.py",
    "d2d/ca_workflow.py",
    "d2d/ca_official_policy.py",
    "d2d/ca_official_discovery.py",
    "d2d/ca_blind_router.py",
    "d2d/ca_profiles.py",
    "d2d/research_agent.py",
    "d2d/research_tools.py",
    "d2d/ca_runtime_reextract.py",
    "d2d/ca_workflow_extract.py",
    "d2d/ca_workflow_evaluation.py",
    "d2d/ca_validation_v4.py",
    "tools/run_ca_blind_agent.py",
    "config/ca-daily-small-v1/policy.json",
    "config/ca-daily-small-v1/runtime-jobs.json",
    "config/ca-daily-small-v1/runtime-settings.json",
]
MODEL_KEYS = {
    "CA_EVIDENCE_MODEL_ENDPOINT", "CA_EVIDENCE_MODEL_ID", "CA_EVIDENCE_MODEL_API_KEY",
    "CA_EVIDENCE_MODEL_PROFILE", "CA_EVIDENCE_MODEL_ALLOWED_HOSTS",
    "CA_EVIDENCE_MODEL_TRANSPORT", "CA_EVIDENCE_MODEL_USAGE_DB", "CA_EVIDENCE_MODEL_PRICES",
}
MODEL_REQUIRED = ("CA_EVIDENCE_MODEL_ENDPOINT", "CA_EVIDENCE_MODEL_ID", "CA_EVIDENCE_MODEL_API_KEY")
DEFAULT_BASELINE = "reports/ca-daily-status-20261223/source-audit.json"
HTML_PROBE = b"<html><body><h1>Daily probe</h1><p>daily preflight html text</p></body></html>"


def _read_json(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))


def _write(path, value):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def _status(name, status, detail, **extra):
    return {"name": name, "status": status, "detail": detail, **extra}


def _minimal_pdf(text: str) -> bytes:
    """A small valid PDF so the parser probe does not depend on a fixture file."""
    objs = [b"<< /Type /Catalog /Pages 2 0 R >>", b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>"]
    objs.append(b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Resources << /Font << /F1 5 0 R >> >> /Contents 4 0 R >>")
    content = ("BT /F1 12 Tf 72 720 Td (" + text.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)") + ") Tj ET").encode()
    compressed = zlib.compress(content)
    objs.append(b"<< /Length " + str(len(compressed)).encode() + b" /Filter /FlateDecode >>\nstream\n" + compressed + b"\nendstream")
    objs.append(b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica /Encoding /WinAnsiEncoding >>")
    out = bytearray(b"%PDF-1.4\n")
    offsets = []
    for index, obj in enumerate(objs, 1):
        offsets.append(len(out))
        out += f"{index} 0 obj\n".encode() + obj + b"\nendobj\n"
    xref = len(out)
    out += f"xref\n0 {len(objs) + 1}\n0000000000 65535 f \n".encode()
    for offset in offsets:
        out += f"{offset:010d} 00000 n \n".encode()
    out += f"trailer\n<< /Size {len(objs) + 1} /Root 1 0 R >>\nstartxref\n{xref}\n%%EOF\n".encode()
    return bytes(out)


def check_parsers():
    checks = []
    from .content.parse import parse_document
    from .content.pdf import ocr_availability
    try:
        parsed = parse_document(HTML_PROBE, content_type="text/html", http_status=200)
        text = parsed.get("text", "")
        checks.append(_status("html_parser", "PASS" if "daily preflight" in text and parsed.get("quality_status") == "ok" else "FAIL",
                              f"quality={parsed.get('quality_status')} text_chars={len(text)}"))
    except Exception as exc:
        checks.append(_status("html_parser", "FAIL", f"{type(exc).__name__}: {exc}"))
    pypdf = importlib.util.find_spec("pypdf") is not None
    checks.append(_status("pypdf", "PASS" if pypdf else "WARN",
                          "optional dependency installed" if pypdf else "not installed; dependency-free PDF fallback will be used"))
    try:
        pdf = _minimal_pdf("daily preflight pdf text")
        parsed = parse_document(pdf, content_type="application/pdf", http_status=200)
        text = parsed.get("text", "")
        checks.append(_status("pdf_parser", "PASS" if "daily preflight pdf" in text and parsed.get("quality_status") == "ok" else "FAIL",
                              f"quality={parsed.get('quality_status')} text_chars={len(text)} adapter={'pypdf' if pypdf else 'builtin'}"))
    except Exception as exc:
        checks.append(_status("pdf_parser", "FAIL", f"{type(exc).__name__}: {exc}"))
    try:
        caps = ocr_availability()
        checks.append(_status("ocr_render", "INFO",
                              f"ocr={caps.get('ocr')} render={caps.get('render')} reasons={' | '.join(caps.get('reasons', []))}"))
    except Exception as exc:
        checks.append(_status("ocr_render", "WARN", f"{type(exc).__name__}: {exc}"))
    return checks


def read_model_environment(path):
    """Read only literal CA_EVIDENCE_MODEL assignments; never return or print keys."""
    values = {}
    errors = []
    path = Path(path)
    if not path.is_file():
        return values, [f"file not found: {path}"]
    try:
        lines = path.read_text(encoding="utf-8").splitlines()
    except (OSError, UnicodeError) as exc:
        return values, [f"{type(exc).__name__}: cannot read model environment file"]
    for number, raw in enumerate(lines, 1):
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        name, sep, value = line.partition("=")
        name, value = name.strip(), value.strip()
        if not sep or name not in MODEL_KEYS:
            continue
        if name in values:
            errors.append(f"duplicate setting on line {number}")
            continue
        if len(value) >= 2 and value[0] == value[-1] and value[0] in ("'", '"'):
            value = value[1:-1]
        values[name] = value
    return values, errors


def check_model_configuration(root, settings, model_env=None, *, probe=False, out_dir=None):
    """Return safe configuration status; a probe is an explicit one-request check."""
    root = Path(root)
    candidates = [Path(model_env)] if model_env else [
        root.parent / "combined-ca-1215" / ".env.ca-evidence",
        root / ".env.ca-evidence",
    ]
    path = next((p for p in candidates if p.is_file()), candidates[0])
    values, errors = read_model_environment(path)
    for key in MODEL_REQUIRED:
        if not str(values.get(key, "")).strip() or str(values.get(key, "")).strip() == "REPLACE_ME":
            errors.append(f"missing required setting: {key}")
    merged = {key: os.environ[key] for key in MODEL_KEYS if key in os.environ}
    merged.update(values)
    if settings.get("model_id"):
        merged.setdefault("CA_EVIDENCE_MODEL_ID", settings["model_id"])
    if settings.get("model_transport"):
        merged["CA_EVIDENCE_MODEL_TRANSPORT"] = settings["model_transport"]
    # Keep probes away from the shared model usage ledger.
    temp_usage = None
    if probe:
        temp_usage = tempfile.TemporaryDirectory(prefix="ca-daily-preflight-")
        merged["CA_EVIDENCE_MODEL_USAGE_DB"] = str(Path(temp_usage.name) / "usage.sqlite")
    outcome = {"name": "model_configuration", "status": "PASS" if not errors else "FAIL",
               "detail": "configuration checked" if not errors else "; ".join(errors),
               "credentials_file": str(path), "settings": {key: ("<present>" if key == "CA_EVIDENCE_MODEL_API_KEY" and values.get(key) else values.get(key))
                                                           for key in MODEL_KEYS if key in values},
               "errors": errors, "probe": "not_requested"}
    try:
        from .ai.config import configure
        client, config = configure(path=None, environ=merged)
        outcome["configuration"] = config
        if client is None:
            outcome["status"] = "FAIL"
            outcome["errors"].append("model configuration is not ready")
        else:
            outcome["detail"] = f"ready: model={config.get('model_id')} transport={config.get('transport')} host={config.get('endpoint_host')}"
            if settings.get("model_id") and config.get("model_id") != settings.get("model_id"):
                outcome["status"] = "FAIL"
                outcome["errors"].append(f"model id mismatch: settings={settings.get('model_id')} configured={config.get('model_id')}")
            if settings.get("model_transport") and config.get("transport") != settings.get("model_transport"):
                outcome["status"] = "FAIL"
                outcome["errors"].append(f"model transport mismatch: settings={settings.get('model_transport')} configured={config.get('transport')}")
            if probe:
                outcome["probe"] = _model_probe(client)
                if outcome["probe"].get("status") != "passed":
                    outcome["status"] = "FAIL"
    except Exception as exc:
        outcome["status"] = "FAIL"
        outcome["errors"].append(f"{type(exc).__name__}: {exc}")
        outcome["detail"] = "; ".join(outcome["errors"])
    finally:
        if temp_usage is not None:
            temp_usage.cleanup()
    if outcome["status"] == "FAIL":
        outcome["detail"] = "; ".join(outcome["errors"])
    return outcome


def _model_probe(client):
    """One small request with enough room for reasoning-token models."""
    from .ai.usage import scope
    with scope(task="daily-preflight", task_id="connectivity-probe"):
        response = client.complete(
            system="Return exactly one JSON object and nothing else. Do not add markdown.",
            user='Return {"ok":true}',
            max_output_tokens=1024,
            timeout=30,
        )
    received = None
    if response.ok and response.finish_reason != "length":
        try:
            received = json.loads(response.text)
        except (ValueError, TypeError):
            pass
    passed = received == {"ok": True}
    if passed:
        status = "passed"
    elif not response.ok:
        http = re.match(r"HTTPError: HTTP Error (\d{3})\b", response.error or "")
        status = response.error_kind or (f"http_{http[1]}" if http else "provider_or_transport_error")
    else:
        status = "unexpected_or_truncated_response"
    return {
        "status": status,
        "network_requests": int(not response.skipped and not response.cached),
        "latency_ms": response.latency_ms,
        "usage_event_id": response.usage_event_id,
        "input_tokens": response.input_tokens if response.usage_known else None,
        "output_tokens": response.output_tokens if response.usage_known else None,
        "finish_reason": getattr(response, "finish_reason", None),
    }


def check_configuration(root, policy, settings, jobs):
    checks = []
    required_policy = ("version", "required_sources", "issuers", "daily")
    for key in required_policy:
        if key not in policy:
            checks.append(_status("policy_key", "FAIL", f"missing policy.{key}"))
    budgets = settings.get("budgets_per_check") or {}
    for key in ("model_calls", "model_tokens", "research_actions", "research_plans", "research_seconds", "requests"):
        value = budgets.get(key)
        if not isinstance(value, (int, float)) or value <= 0:
            checks.append(_status("budget", "FAIL", f"invalid budgets_per_check.{key}={value!r}"))
    if not isinstance(jobs, list) or not jobs:
        checks.append(_status("runtime_jobs", "FAIL", "runtime-jobs.json has no jobs"))
    for job in jobs or []:
        ticker = str(job.get("ticker", "")).upper()
        if ticker not in policy.get("issuers", {}):
            checks.append(_status("job_issuer", "FAIL", f"{ticker or '<missing>'} absent from policy issuers"))
        try:
            from datetime import date
            if date.fromisoformat(job["start"]) > date.fromisoformat(job["end"]):
                checks.append(_status("job_dates", "FAIL", f"{ticker}: start after end"))
        except (KeyError, ValueError, TypeError):
            checks.append(_status("job_dates", "FAIL", f"{ticker}: invalid start/end"))
    model_transport = settings.get("model_transport")
    source_transport = settings.get("source_transport") or policy.get("daily", {}).get("source_transport")
    policy_source_transport = policy.get("daily", {}).get("source_transport")
    if source_transport != policy_source_transport:
        checks.append(_status("source_transport", "WARN",
                              f"settings={settings.get('source_transport')} policy={policy_source_transport}"))
    if "windows_curl" in {model_transport, source_transport, policy_source_transport}:
        curl = Path("C:/Windows/System32/curl.exe")
        checks.append(_status("native_curl", "PASS" if curl.is_file() else "FAIL",
                              f"{curl} {'available' if curl.is_file() else 'missing for windows_curl transport'}"))
    checks.append(_status("python_tls", "PASS", getattr(ssl, "OPENSSL_VERSION", "unknown")))
    missing_hosts = []
    for ticker, issuer in sorted((policy.get("issuers") or {}).items()):
        if not (issuer.get("approved_hosts") or []):
            missing_hosts.append(ticker)
    if missing_hosts:
        checks.append(_status("issuer_origins", "WARN",
                              "no approved official hosts configured: " + ", ".join(missing_hosts)))
    checks.append(_status("runtime_config", "PASS", f"{len(jobs or [])} job(s), {len(policy.get('required_sources', []) or [])} required source(s)"))
    return checks


def _hash(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def fingerprint_sources(root, files=None):
    root = Path(root)
    files = list(DAILY_FILES if files is None else files)
    return {rel: _hash(root / rel) for rel in files if (root / rel).is_file()}


def check_baseline(root, baseline=None):
    root = Path(root)
    path = Path(baseline) if baseline else root / DEFAULT_BASELINE
    if not path.is_file():
        return _status("source_baseline", "SKIP", f"baseline not found: {path}")
    try:
        expected = _read_json(path).get("sources_sha256") or {}
    except (OSError, ValueError, TypeError) as exc:
        return _status("source_baseline", "FAIL", f"invalid baseline: {type(exc).__name__}: {exc}")
    current = fingerprint_sources(root, expected.keys())
    changed = sorted(rel for rel, digest in expected.items()
                     if current.get(rel) != digest)
    return _status("source_baseline", "PASS" if not changed else "WARN",
                   "all listed files match" if not changed else "changed/missing: " + ", ".join(changed),
                   baseline=str(path))


def _probe_url(url, transport, timeout, user_agent, cache_dir):
    started = time.monotonic()
    result = {"url": url, "ok": False, "http_status": None, "bytes": 0, "error": None}
    try:
        request = urllib.request.Request(url, headers={"User-Agent": user_agent})
        if transport == "windows_curl":
            from .ca_daily_runtime import NativeHTTPSReader
            from urllib.parse import urlsplit
            reader = NativeHTTPSReader(cache_dir, {urlsplit(url).hostname})
            with reader(request, timeout=timeout) as response:
                result["http_status"] = getattr(response, "status", None)
                result["bytes"] = len(response.read(65536))
                result["ok"] = 200 <= (result["http_status"] or 0) < 300
        else:
            with urllib.request.urlopen(request, timeout=timeout) as response:
                result["http_status"] = getattr(response, "status", None)
                result["bytes"] = len(response.read(65536))
                result["ok"] = 200 <= (result["http_status"] or 0) < 300
    except urllib.error.HTTPError as exc:
        result["http_status"] = exc.code
        result["error"] = f"http_{exc.code}"
    except Exception as exc:
        result["error"] = type(exc).__name__
    result["elapsed_ms"] = round((time.monotonic() - started) * 1000, 1)
    return result


def probe_sources(root, policy, settings, jobs, *, cache_dir, timeout=20, user_agent=None):
    transport = policy.get("daily", {}).get("source_transport") or settings.get("source_transport") or "python"
    if transport not in ("python", "windows_curl"):
        return {"status": "FAIL", "transport": transport, "items": [], "error": "unsupported source transport"}
    from .net import USER_AGENT
    ua = user_agent or USER_AGENT
    items = []
    urls = [
        ("sec_robots_data", "https://data.sec.gov/robots.txt"),
        ("sec_robots_www", "https://www.sec.gov/robots.txt"),
    ]
    for ticker, issuer in sorted((policy.get("issuers") or {}).items()):
        cik = str(issuer.get("cik") or "").zfill(10)
        if cik.isdigit() and int(cik):
            urls.append((f"{ticker}:sec_submissions", f"https://data.sec.gov/submissions/CIK{cik}.json"))
        for host in issuer.get("approved_hosts") or []:
            urls.append((f"{ticker}:issuer_robots", f"https://{host}/robots.txt"))
    for label, url in urls:
        probe = _probe_url(url, transport, timeout, ua, Path(cache_dir))
        if not probe.get("ok") and probe.get("http_status") is None:
            probe = _probe_url(url, transport, timeout, ua, Path(cache_dir))
        if "robots" in label and probe.get("http_status") in (404, 410):
            probe["ok"] = True
            probe["note"] = "robots.txt not present; robots policy treats it as no restrictions"
        items.append({"label": label, "url": url, **probe})
    return {"status": "PASS" if all(i.get("ok") for i in items) else "WARN",
            "transport": transport, "items": items,
            "note": "Connectivity probe only; runtime robots and source policies still apply."}


def snapshot_sources(root, out_dir):
    root = Path(root)
    target = Path(out_dir) / "source-snapshot"
    files = list(DAILY_FILES) + ["d2d/ca_daily_preflight.py", "tools/preflight_ca_daily.py"]
    copied = {}
    for rel in files:
        source = root / rel
        if not source.is_file():
            continue
        dest = target / rel
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(source, dest)
        copied[rel] = {"sha256": _hash(dest), "bytes": dest.stat().st_size}
    manifest = {"schema_version": "ca-daily-source-snapshot-v1",
                "created_at": datetime.now(timezone.utc).isoformat(),
                "files": copied}
    _write(target / "manifest.json", manifest)
    return manifest


def _markdown(report):
    lines = ["# Daily 环境预检", "", f"- 时间：{report['checked_at']}",
             f"- 总体：{'PASS' if report['ok'] else 'FAIL'}",
             f"- 失败：{len(report['failures'])}；警告：{len(report['warnings'])}", ""]
    for section, checks in report["checks"].items():
        lines.append(f"## {section}")
        if isinstance(checks, dict):
            lines.append(f"- {checks.get('status')}: {checks.get('detail') or checks.get('configuration') or ''}")
            continue
        for check in checks:
            lines.append(f"- {check.get('status')}: {check.get('name')} - {check.get('detail', '')}")
        lines.append("")
    return "\n".join(lines) + "\n"


def run_preflight(root, out_dir, *, policy_path=None, settings_path=None, jobs_path=None,
                  model_env=None, network=False, model_probe=False, snapshot=False,
                  baseline=None, timeout=20, user_agent=None):
    root = Path(root)
    out_dir = Path(out_dir)
    config_dir = root / "config/ca-daily-small-v1"
    policy = _read_json(policy_path or config_dir / "policy.json")
    settings = _read_json(settings_path or config_dir / "runtime-settings.json")
    jobs = _read_json(jobs_path or config_dir / "runtime-jobs.json")
    checks = {
        "parsers": check_parsers(),
        "configuration": check_configuration(root, policy, settings, jobs),
        "model": [check_model_configuration(root, settings, model_env, probe=model_probe, out_dir=out_dir)],
        "sources": {"status": "SKIP", "detail": "network probe not requested",
                    "items": []} if not network else probe_sources(
                        root, policy, settings, jobs, cache_dir=out_dir / "probe-cache",
                        timeout=timeout, user_agent=user_agent),
        "baseline": [check_baseline(root, baseline)],
    }
    flat = [c for group in checks.values() if isinstance(group, list) for c in group]
    failures = [f"{c.get('name')}: {c.get('detail', '')}" for c in flat if c.get("status") == "FAIL"]
    if isinstance(checks["sources"], dict) and checks["sources"].get("status") == "FAIL":
        failures.append("sources: " + str(checks["sources"].get("error", "")))
    warnings = [f"{c.get('name')}: {c.get('detail', '')}" for c in flat if c.get("status") == "WARN"]
    if isinstance(checks["sources"], dict) and checks["sources"].get("status") == "WARN":
        warnings.append("sources: connectivity warnings")
    report = {"kind": "DAILY_PREFLIGHT", "checked_at": datetime.now(timezone.utc).isoformat(),
              "ok": not failures, "failures": failures, "warnings": warnings, "checks": checks,
              "code_sha256": fingerprint_sources(root),
              "network_probe": bool(network), "model_probe": bool(model_probe),
              "scope": "Daily-only. No main-flow writes, GT reads, network/model calls unless explicitly requested."}
    if snapshot:
        report["source_snapshot"] = snapshot_sources(root, out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    _write(out_dir / "preflight.json", report)
    (out_dir / "preflight.md").write_text(_markdown(report), encoding="utf-8")
    return report
