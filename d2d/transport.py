"""Verified TLS for model requests and public disclosure collection."""
import os
from pathlib import Path
import ssl
import sys
from urllib.request import build_opener, HTTPRedirectHandler, HTTPSHandler


def verified_tls_context():
    context = ssl.create_default_context()
    paths = ssl.get_default_verify_paths()
    system_bundle = Path("/etc/ssl/cert.pem")
    explicit_trust = any(os.environ.get(name) for name in ("SSL_CERT_FILE", "SSL_CERT_DIR"))
    if (sys.platform == "darwin" and not explicit_trust and not paths.cafile and not paths.capath
            and system_bundle.is_file()):
        context.load_verify_locations(cafile=str(system_bundle))
        return context, "macos_system_bundle"
    return context, "python_default"


class NoSourceRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def source_opener(*, restrict_redirects):
    context, _ = verified_tls_context()
    handlers = [HTTPSHandler(context=context)]
    if restrict_redirects:
        handlers.append(NoSourceRedirect())
    return build_opener(*handlers).open
