"""Every `gingugu ui` response says it may not be framed or sniffed.

The Explorer shows the whole brain on a loopback port with no auth of its own.
A page on another site cannot read it, but without these headers it could put
it in an invisible frame and steer the user's clicks onto it.
"""

from __future__ import annotations

import http.client
import threading

import pytest

from gingugu import webui
from tests.proxy_fixtures import free_port


@pytest.fixture
def server(tmp_path, monkeypatch):
    monkeypatch.setenv("MEMORY_DB_PATH", str(tmp_path / "memories.db"))
    monkeypatch.setenv("MEMORY_REMOTE_URL", "off")
    dist = tmp_path / "dist"
    dist.mkdir()
    (dist / "index.html").write_text("<!doctype html>spa")
    port = free_port()
    httpd = webui._build_server("127.0.0.1", port, serve_static=True, dist=dist)
    thread = threading.Thread(target=httpd.serve_forever, daemon=True)
    thread.start()
    yield port
    httpd.shutdown()
    httpd.server_close()


def _headers(port: int, path: str, host: str | None = None, method: str = "GET"):
    conn = http.client.HTTPConnection("127.0.0.1", port, timeout=10)
    try:
        conn.request(method, path, headers={"Host": host} if host else {})
        response = conn.getresponse()
        response.read()
        return response.status, {k.lower(): v for k, v in response.getheaders()}
    finally:
        conn.close()


@pytest.mark.parametrize(
    ("path", "host", "method", "status"),
    [
        ("/", None, "GET", 200),  # the page itself
        ("/api/info", None, "GET", None),  # the API, whatever it answers
        ("/api/nope", None, "GET", 404),
        ("/", "evil.example", "GET", 403),  # a refused rebind
        ("/", None, "OPTIONS", 204),
    ],
)
def test_every_response_forbids_framing_and_sniffing(server, path, host, method, status):
    got, headers = _headers(server, path, host, method)
    if status is not None:
        assert got == status
    assert headers["x-frame-options"] == "DENY"
    assert headers["content-security-policy"] == "frame-ancestors 'none'"
    assert headers["x-content-type-options"] == "nosniff"
    assert headers["referrer-policy"] == "no-referrer"
    assert headers["cross-origin-resource-policy"] == "same-origin"
