"""`--direct`: the merger reaches its `--url` through no outbound web proxy. For a program on
this machine (plain http to the loopback) the request carries the token in a header, and urllib
does not skip `http_proxy` or the system's proxy for a loopback address on its own. Without the
option the proxy settings apply to every address, as they did before the option existed."""
from __future__ import annotations

import http.server
import threading
import urllib.request

import forges  # factory/forges.py, the transport merger/factory-merger.py is built from


class _Server(http.server.BaseHTTPRequestHandler):
    def do_GET(self) -> None:
        self.server.seen.append((self.path, self.headers.get("PRIVATE-TOKEN")))
        body = b'{"ok": true}'
        self.send_response(200)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *args: object) -> None:
        pass


def _serve() -> http.server.ThreadingHTTPServer:
    srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), _Server)
    srv.seen = []
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv


def test_the_option_reaches_the_transport_only_when_it_is_given():
    made = forges.make_forge("gitlab", "http://127.0.0.1:9", "team/app", "glpat-test-0001", direct=True)
    assert made.http.transport.direct is True
    assert forges.make_forge("gitlab", "http://127.0.0.1:9", "team/app", "glpat-test-0001").http.transport.direct is False
    assert forges.Transport().direct is False


def test_with_the_option_a_loopback_forge_is_not_sent_through_an_outbound_proxy(monkeypatch):
    forge, outbound = _serve(), _serve()
    try:
        # The machine has an outbound web proxy, as the merger's opener saw it when it was built.
        monkeypatch.setattr(urllib.request, "getproxies",
                            lambda: {"http": f"http://127.0.0.1:{outbound.server_address[1]}"})
        monkeypatch.setattr(urllib.request, "proxy_bypass", lambda host: False)
        monkeypatch.setattr(forges, "OPENER", urllib.request.build_opener(forges._NoRedirect))
        url = f"http://127.0.0.1:{forge.server_address[1]}/api/v4/version"
        status, body = forges.Transport(direct=True)("GET", url, {"PRIVATE-TOKEN": "glpat-test-0001"}, None)
        assert (status, body) == (200, b'{"ok": true}')
        assert forge.seen == [("/api/v4/version", "glpat-test-0001")]
        assert outbound.seen == []
        # Without the option: through the machine's proxy, as before the option existed.
        status, body = forges.Transport()("GET", url, {"PRIVATE-TOKEN": "glpat-test-0001"}, None)
        assert (status, body) == (200, b'{"ok": true}')
        assert outbound.seen == [(url, "glpat-test-0001")]
        assert len(forge.seen) == 1
    finally:
        for srv in (forge, outbound):
            srv.shutdown()
            srv.server_close()


def test_an_upload_is_read_through_the_real_transport_with_its_own_timeout(monkeypatch):
    # #456, review of !480: `open_image` keeps the forge's `--direct` and uses SCREENSHOT_TIMEOUT.
    seen = []
    real = forges.Transport.__call__

    def spy(self, method, url, headers, body):
        seen.append((self.direct, self.timeout, url))
        return real(self, method, url, headers, body)
    monkeypatch.setattr(forges.Transport, "__call__", spy)
    srv = _serve()
    try:
        forge = forges.make_forge("gitlab", f"http://127.0.0.1:{srv.server_address[1]}", "team/app",
                                  "glpat-test-0001", direct=True)
        assert forges.open_image(forge.http, f"{forge.http.api}/projects/team%2Fapp/uploads/{'a' * 32}/x.png") is False
        assert seen[-1][:2] == (True, forges.SCREENSHOT_TIMEOUT) and forges.SCREENSHOT_TIMEOUT < 30
        assert srv.seen[-1] == (f"/api/v4/projects/team%2Fapp/uploads/{'a' * 32}/x.png", "glpat-test-0001")
    finally:
        srv.shutdown()
