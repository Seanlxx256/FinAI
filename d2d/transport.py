"""Verified TLS for model requests and public disclosure collection."""
import os
from http.client import HTTPSConnection
import ipaddress
from pathlib import Path
import socket
import ssl
import sys
import time
from urllib.request import build_opener, getproxies, HTTPRedirectHandler, HTTPSHandler, ProxyHandler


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


class PublicAddressUnavailable(OSError):
    """A dynamic destination has no allowed public DNS address."""


def _connect_public(address, timeout=None, source_address=None):
    host, port = address
    deadline = time.monotonic() + timeout if isinstance(timeout,(int,float)) else None
    failure = None
    for _, _, _, _, endpoint in socket.getaddrinfo(host, port, type=socket.SOCK_STREAM):
        ip = ipaddress.ip_address(endpoint[0])
        if ip.is_global and not ip.is_multicast:
            # Connect to the checked address. HTTPSConnection still uses the
            # original host for TLS SNI and certificate validation.
            remaining = deadline-time.monotonic() if deadline is not None else timeout
            if deadline is not None and remaining <= 0:
                raise TimeoutError('issuer-linked destination connection budget expired')
            try:
                return socket.create_connection((str(ip), port), remaining, source_address)
            except OSError as exc:
                failure = exc
    if failure:
        raise failure
    raise PublicAddressUnavailable('no public address for issuer-linked destination')


class _PublicHTTPSConnection(HTTPSConnection):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self._create_connection = _connect_public


class _PublicHTTPSHandler(HTTPSHandler):
    def __init__(self, *, context, allow_proxy=False):
        super().__init__(context=context)
        self.allow_proxy = allow_proxy

    def https_open(self, req):
        if self.allow_proxy and req._tunnel_host:
            # ProxyHandler set up a CONNECT through an operator-configured
            # proxy. The tunnel keeps the destination's TLS identity.
            return super().https_open(req)
        return self.do_open(_PublicHTTPSConnection, req, context=self._context)


def source_opener(*, restrict_redirects, public_only=False, allow_configured_proxy=False):
    context, _ = verified_tls_context()
    handlers = [HTTPSHandler(context=context)]
    if public_only:
        proxy = getproxies().get('https') if allow_configured_proxy else None
        handlers = [ProxyHandler({'https': proxy} if proxy else {}),
                    _PublicHTTPSHandler(context=context,allow_proxy=bool(proxy))]
    if restrict_redirects or public_only:
        handlers.append(NoSourceRedirect())
    return build_opener(*handlers).open
