import json
import ssl
import tempfile
import unittest
import urllib.error
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

from d2d.ai.client import (ENV_API_KEY, ENV_ENDPOINT, ENV_MODEL_ID, ENV_PROFILE, ENV_TRANSPORT,
                           EnvHttpClient, ModelResponse, model_tls_context)
from d2d.ai.config import configure, smoke_test


_DUMMY = "example-dummy-key"
_SETTINGS = {ENV_ENDPOINT: "https://api.openai.com/v1/chat/completions",
             ENV_MODEL_ID: "example-model", ENV_API_KEY: _DUMMY}


class ModelConfigurationTest(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        env = patch.dict("os.environ", {"CA_EVIDENCE_MODEL_USAGE_DB": str(Path(directory.name) / "usage.db")})
        env.start()
        self.addCleanup(env.stop)

    def test_private_file_loads_with_environment_override_and_no_secret_in_status(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / ".env.ca-evidence"
            path.write_text("".join(f"{key}={value}\n" for key, value in _SETTINGS.items()))
            path.chmod(0o600)
            client, status = configure(path, {ENV_MODEL_ID: "env-model"})
            self.assertEqual(client.model_id, "env-model")
            self.assertEqual(status["network_requests"], 0)
            self.assertNotIn(_DUMMY, json.dumps(status))
            path.chmod(0o644)
            client, status = configure(path, {})
            self.assertIsNone(client)
            self.assertEqual(status["configuration"], "invalid")

    def test_placeholders_and_endpoint_query_are_not_ready(self):
        env = {**_SETTINGS, ENV_API_KEY: "REPLACE_ME"}
        client, status = configure(environ=env)
        self.assertIsNone(client)
        self.assertEqual(status["missing"], [ENV_API_KEY])
        env = {**_SETTINGS, ENV_ENDPOINT: _SETTINGS[ENV_ENDPOINT] + "?token=" + _DUMMY}
        client, status = configure(environ=env)
        self.assertIsNone(client)
        self.assertNotIn(_DUMMY, json.dumps(status))

    def test_completion_tokens_request_profile(self):
        env = {**_SETTINGS, ENV_PROFILE: "completion_tokens"}
        client, _ = configure(environ=env)
        mock = MagicMock()
        mock.open.return_value.__enter__.return_value.read.return_value = json.dumps({
            "choices": [{"message": {"content": '{"ca_evidence_probe":"ok"}'}, "finish_reason": "stop"}],
            "usage": {"prompt_tokens": 20, "completion_tokens": 8},
        }).encode()
        with patch("d2d.ai.client.urllib.request.build_opener", return_value=mock):
            result = smoke_test(client)
        payload = json.loads(mock.open.call_args.args[0].data)
        self.assertEqual(payload["max_completion_tokens"], 128)
        self.assertNotIn("max_tokens", payload)
        self.assertNotIn("temperature", payload)
        self.assertEqual(result["status"], "passed")
        self.assertEqual(result["output_tokens"], 8)
        self.assertEqual(mock.open.call_count, 1)

    def test_live_smoke_does_not_echo_provider_error_or_response(self):
        client = MagicMock(spec=EnvHttpClient)
        client.complete.return_value = ModelResponse(error=f"HTTPError: HTTP Error 401: {_DUMMY}")
        report = smoke_test(client)
        self.assertEqual(report["status"], "http_401")
        self.assertNotIn(_DUMMY, json.dumps(report))
        self.assertIn("ca_evidence_probe", client.complete.call_args.kwargs["user"])

    def test_macos_fallback_certificates_keep_default_verification_context(self):
        context = MagicMock()
        with patch('d2d.ai.client.sys.platform', 'darwin'), \
                patch('d2d.ai.client.ssl.create_default_context', return_value=context), \
                patch('d2d.ai.client.ssl.get_default_verify_paths', return_value=SimpleNamespace(cafile=None, capath=None)), \
                patch('d2d.ai.client.Path.is_file', return_value=True), patch.dict('os.environ', {}, clear=True):
            result, source = model_tls_context()
        self.assertIs(result, context)
        self.assertEqual(source, 'macos_system_bundle')
        context.load_verify_locations.assert_called_once_with(cafile='/etc/ssl/cert.pem')

    def test_smoke_identifies_tls_failure_without_echoing_transport_details(self):
        client, _ = configure(environ=_SETTINGS)
        mock = MagicMock()
        mock.open.side_effect = urllib.error.URLError(ssl.SSLCertVerificationError('private-cert-detail'))
        with patch('d2d.ai.client.urllib.request.build_opener', return_value=mock):
            report = smoke_test(client)
        self.assertEqual(report['status'], 'tls_certificate_verification_failed')
        self.assertNotIn('private-cert-detail', json.dumps(report))

    def test_native_transport_passes_secret_only_through_process_stdin(self):
        env = {**_SETTINGS, ENV_TRANSPORT: 'macos_curl'}
        body = b'{"choices":[{"message":{"content":"{\\"ca_evidence_probe\\":\\"ok\\"}"},"finish_reason":"stop"}]}\n200'
        with patch('d2d.ai.client.sys.platform', 'darwin'), \
                patch('d2d.ai.client.Path.is_file', return_value=True), \
                patch.dict('os.environ', {ENV_API_KEY: _DUMMY, 'OPENAI_API_KEY': _DUMMY}), \
                patch('d2d.ai.client.subprocess.run', return_value=SimpleNamespace(returncode=0, stdout=body)) as run:
            client, config = configure(environ=env)
            self.assertEqual(config['tls_trust_store'], 'macos_native')
            result = smoke_test(client)
        argv, = run.call_args.args
        self.assertNotIn(_DUMMY, ' '.join(argv))
        self.assertNotIn(_DUMMY, json.dumps(run.call_args.kwargs['env']))
        self.assertIn(_DUMMY.encode(), run.call_args.kwargs['input'])
        self.assertEqual(argv[1], '--disable')
        self.assertNotIn('--insecure', argv)
        self.assertNotIn('--location', argv)
        self.assertEqual(result['status'], 'passed')
