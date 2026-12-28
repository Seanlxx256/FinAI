import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from d2d.ca_daily_preflight import (
    check_baseline,
    check_configuration,
    check_model_configuration,
    check_parsers,
    probe_sources,
    run_preflight,
)


def config():
    return {
        "version": "daily-test-v1",
        "required_sources": ["sec", "issuer_official"],
        "daily": {"source_transport": "python"},
        "issuers": {"TEST": {"cik": "0000000001", "approved_hosts": []}},
    }


def settings():
    return {
        "model_id": "test-model",
        "model_transport": "python",
        "source_transport": "python",
        "budgets_per_check": {
            "model_calls": 8, "model_tokens": 20000, "research_actions": 4,
            "research_plans": 2, "research_seconds": 30, "requests": 80,
        },
    }


def model_env(path):
    path.write_text("\n".join([
        "CA_EVIDENCE_MODEL_ENDPOINT=https://example.invalid/v1/chat/completions",
        "CA_EVIDENCE_MODEL_ID=test-model",
        "CA_EVIDENCE_MODEL_API_KEY=SECRET-DO-NOT-PRINT",
        "CA_EVIDENCE_MODEL_PROFILE=chat",
        "CA_EVIDENCE_MODEL_TRANSPORT=python",
        "CA_EVIDENCE_MODEL_ALLOWED_HOSTS=example.invalid",
    ]) + "\n", encoding="utf-8")


class DailyPreflightTests(unittest.TestCase):
    def test_parsers_prove_real_text_without_pypdf(self):
        checks = {item["name"]: item for item in check_parsers()}
        self.assertEqual(checks["html_parser"]["status"], "PASS")
        self.assertEqual(checks["pdf_parser"]["status"], "PASS")
        self.assertIn(checks["pypdf"]["status"], {"PASS", "WARN"})

    def test_model_check_redacts_api_key(self):
        with tempfile.TemporaryDirectory() as directory:
            env = Path(directory) / ".env.ca-evidence"
            model_env(env)
            outcome = check_model_configuration(directory, settings(), env)
        self.assertEqual(outcome["status"], "PASS")
        self.assertNotIn("SECRET-DO-NOT-PRINT", json.dumps(outcome, ensure_ascii=False))
        self.assertEqual(outcome["settings"]["CA_EVIDENCE_MODEL_API_KEY"], "<present>")

    def test_model_check_reports_mismatch_and_missing_key(self):
        with tempfile.TemporaryDirectory() as directory:
            env = Path(directory) / ".env.ca-evidence"
            model_env(env)
            bad = settings()
            bad["model_id"] = "different-model"
            outcome = check_model_configuration(directory, bad, env)
            self.assertEqual(outcome["status"], "FAIL")
            self.assertTrue(any("model id mismatch" in item for item in outcome["errors"]))
            env.write_text("CA_EVIDENCE_MODEL_ID=test-model\n", encoding="utf-8")
            outcome = check_model_configuration(directory, settings(), env)
            self.assertEqual(outcome["status"], "FAIL")

    def test_configuration_warns_when_issuer_origin_is_not_registered(self):
        checks = {item["name"]: item for item in check_configuration(".", config(), settings(), [
            {"ticker": "TEST", "start": "2025-09-01", "end": "2025-09-02"}
        ])}
        self.assertEqual(checks["issuer_origins"]["status"], "WARN")
        self.assertIn("TEST", checks["issuer_origins"]["detail"])

    def test_baseline_reports_source_drift_without_touching_files(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "source.txt").write_text("current", encoding="utf-8")
            baseline = root / "audit.json"
            baseline.write_text(json.dumps({"sources_sha256": {"source.txt": "0" * 64}}), encoding="utf-8")
            result = check_baseline(root, baseline)
        self.assertEqual(result["status"], "WARN")
        self.assertIn("source.txt", result["detail"])

    def test_network_probe_is_opt_in_and_never_calls_main_flow(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            out = root / "out"
            config_dir = root / "config/ca-daily-small-v1"
            config_dir.mkdir(parents=True)
            (config_dir / "policy.json").write_text(json.dumps(config()), encoding="utf-8")
            (config_dir / "runtime-settings.json").write_text(json.dumps(settings()), encoding="utf-8")
            (config_dir / "runtime-jobs.json").write_text(json.dumps([
                {"ticker": "TEST", "start": "2025-09-01", "end": "2025-09-02"}
            ]), encoding="utf-8")
            env = root / ".env.ca-evidence"
            model_env(env)
            report = run_preflight(root, out, model_env=env)
            self.assertTrue(report["network_probe"] is False)
            self.assertEqual(report["checks"]["sources"]["status"], "SKIP")
            self.assertTrue((out / "preflight.json").is_file())
            self.assertTrue((out / "preflight.md").is_file())
            self.assertFalse((root / "runs").exists())

    def test_probe_sources_uses_submission_endpoints_and_reports_connectivity(self):
        with patch("d2d.ca_daily_preflight._probe_url", return_value={
            "ok": True, "http_status": 200, "bytes": 10, "elapsed_ms": 1.0, "error": None,
        }) as probe:
            result = probe_sources(".", config(), settings(), [
                {"ticker": "TEST", "start": "2025-09-01", "end": "2025-09-02"}
            ], cache_dir=tempfile.mkdtemp(), timeout=1)
        urls = [item["url"] for item in result["items"]]
        self.assertTrue(any("CIK0000000001.json" in url for url in urls))
        self.assertTrue(any("robots.txt" in url for url in urls))
        self.assertGreaterEqual(probe.call_count, 3)


if __name__ == "__main__":
    unittest.main()
