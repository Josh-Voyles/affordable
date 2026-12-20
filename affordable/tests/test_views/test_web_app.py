"""HTTP routing, static asset allowlist, CSP, wire framing, and CLI tests."""

from __future__ import annotations

from html.parser import HTMLParser
from http import HTTPStatus
import io
import json
import posixpath
import re
from typing import Any, cast
import unittest

from main import parse_args
from views.page import STATIC_ASSETS
from views.web_app import (
    AffordableWebApp,
    CONTENT_SECURITY_POLICY,
    DEFAULT_HOST,
    DEFAULT_PORT,
    MAX_REQUEST_BODY_BYTES,
    make_handler,
)

_JS_RELATIVE_IMPORT_RE = re.compile(
    r"""import\s+(?:[^'"]+\s+from\s+)?['"](\./[^'"]+)['"]"""
)


class _MemorySocket:
    def __init__(self, raw_request: bytes) -> None:
        self._input = io.BytesIO(raw_request)
        self.output = io.BytesIO()

    def makefile(self, mode: str, *_args: object, **_kwargs: object) -> io.BytesIO:
        return self._input if "r" in mode else self.output

    def sendall(self, data: bytes) -> None:
        self.output.write(data)

    def close(self) -> None:
        pass


class _AssetLinkExtractor(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.css_hrefs: list[str] = []
        self.js_srcs: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        attr_map = dict(attrs)
        if tag == "link" and attr_map.get("rel") == "stylesheet":
            href = attr_map.get("href")
            if href:
                self.css_hrefs.append(href)
        elif tag == "script":
            src = attr_map.get("src")
            if src:
                self.js_srcs.append(src)


class TestAffordableWebApp(unittest.TestCase):
    def setUp(self) -> None:
        self.app = AffordableWebApp()

    def _send_raw_http(self, raw_request: bytes) -> bytes:
        handler_cls = make_handler(self.app)
        sock = _MemorySocket(raw_request)
        handler_cls(cast(Any, sock), ("127.0.0.1", 0), cast(Any, None))
        return sock.output.getvalue()

    def test_cli_defaults_and_overrides(self) -> None:
        defaults = parse_args([])
        self.assertEqual(defaults.host, DEFAULT_HOST)
        self.assertEqual(defaults.port, DEFAULT_PORT)

        custom = parse_args(["--host", "0.0.0.0", "--port", "9090"])
        self.assertEqual(custom.host, "0.0.0.0")
        self.assertEqual(custom.port, 9090)

    def test_unknown_removed_routes_and_wrong_methods(self) -> None:
        for method, route in (
            ("GET", "/unknown"),
            ("GET", "/api/state"),
            ("POST", "/api/reset"),
            ("POST", "/api/quit"),
            ("GET", "/static/../main.py"),
            ("GET", "/static/..%2fmain.py"),
            ("GET", "/static/js/../styles.css"),
            ("GET", "/static/templates/index.html"),
            ("GET", "/static/missing.js"),
            ("POST", "/static/missing.js"),
        ):
            response = self.app.handle_request(method, route)
            self.assertEqual(response.status, HTTPStatus.NOT_FOUND, msg=f"{method} {route}")

        for method, route in (
            ("GET", "/api/calculate"),
            ("POST", "/"),
            ("POST", "/static/styles.css"),
            ("POST", "/static/js/app.js"),
        ):
            response = self.app.handle_request(method, route)
            self.assertEqual(
                response.status, HTTPStatus.METHOD_NOT_ALLOWED, msg=f"{method} {route}"
            )

    def test_index_emits_strict_csp_header_on_get_and_head(self) -> None:
        for method in ("GET", "HEAD"):
            response = self.app.handle_request(method, "/")
            self.assertEqual(response.status, HTTPStatus.OK)
            self.assertEqual(response.content_type, "text/html; charset=utf-8")
            self.assertIn(("Content-Security-Policy", CONTENT_SECURITY_POLICY), response.headers)

    def test_http_handler_serves_headers_csp_calculate_and_rejects_bad_requests(self) -> None:
        index_raw = self._send_raw_http(
            b"GET / HTTP/1.1\r\nHost: localhost\r\n\r\n"
        ).decode("utf-8")
        self.assertTrue(index_raw.startswith("HTTP/1.0 200 "))
        self.assertIn("Cache-Control: no-store", index_raw)
        self.assertIn("X-Content-Type-Options: nosniff", index_raw)
        self.assertIn(f"Content-Security-Policy: {CONTENT_SECURITY_POLICY}", index_raw)
        self.assertIn("<title>Affordable</title>", index_raw)

        calc_body = json.dumps({"mode": "payment", "home_price": "425000"}).encode("utf-8")
        calc_raw = self._send_raw_http(
            (
                f"POST /api/calculate HTTP/1.1\r\n"
                f"Host: localhost\r\n"
                f"Content-Type: application/json\r\n"
                f"Content-Length: {len(calc_body)}\r\n\r\n"
            ).encode("utf-8")
            + calc_body
        ).decode("utf-8")
        self.assertTrue(calc_raw.startswith("HTTP/1.0 200 "))
        _, _, response_json = calc_raw.partition("\r\n\r\n")
        self.assertEqual(json.loads(response_json)["monthly_payment"], 3457)

        quit_raw = self._send_raw_http(
            b"POST /api/quit HTTP/1.1\r\nHost: localhost\r\nContent-Length: 0\r\n\r\n"
        ).decode("utf-8")
        self.assertTrue(quit_raw.startswith("HTTP/1.0 404 "))

        bad_len_raw = self._send_raw_http(
            b"POST /api/calculate HTTP/1.1\r\nHost: localhost\r\nContent-Length: abc\r\n\r\n"
        ).decode("utf-8")
        self.assertTrue(bad_len_raw.startswith("HTTP/1.0 400 "))

        huge_len_raw = self._send_raw_http(
            (
                f"POST /api/calculate HTTP/1.1\r\n"
                f"Host: localhost\r\n"
                f"Content-Length: {MAX_REQUEST_BODY_BYTES + 1}\r\n\r\n"
            ).encode("utf-8")
        ).decode("utf-8")
        self.assertTrue(huge_len_raw.startswith("HTTP/1.0 413 "))

    def test_head_framing_sends_exact_content_length_and_zero_body_bytes(self) -> None:
        for route in ("/", "/static/styles.css", "/static/js/app.js"):
            with self.subTest(route=route):
                get_resp = self.app.handle_request("GET", route)
                raw = self._send_raw_http(
                    f"HEAD {route} HTTP/1.1\r\nHost: localhost\r\n\r\n".encode("utf-8")
                )
                header_bytes, sep, body_bytes = raw.partition(b"\r\n\r\n")
                self.assertEqual(sep, b"\r\n\r\n")
                self.assertEqual(body_bytes, b"")
                headers_text = header_bytes.decode("utf-8")
                self.assertTrue(headers_text.startswith("HTTP/1.0 200 "))
                self.assertIn(f"Content-Length: {len(get_resp.body)}", headers_text)
                self.assertIn("Cache-Control: no-store", headers_text)
                self.assertIn("X-Content-Type-Options: nosniff", headers_text)

    def test_static_assets_and_es_module_import_graph_integrity(self) -> None:
        index_resp = self.app.handle_request("GET", "/")
        self.assertEqual(index_resp.status, HTTPStatus.OK)
        extractor = _AssetLinkExtractor()
        extractor.feed(index_resp.body.decode("utf-8"))

        self.assertEqual(extractor.css_hrefs, ["/static/styles.css"])
        self.assertEqual(extractor.js_srcs, ["/static/js/app.js"])

        visited_assets: set[str] = set()
        for css_route in extractor.css_hrefs:
            self.assertIn(css_route, STATIC_ASSETS)
            css_resp = self.app.handle_request("GET", css_route)
            self.assertEqual(css_resp.status, HTTPStatus.OK)
            self.assertEqual(css_resp.content_type, "text/css; charset=utf-8")
            css_text = css_resp.body.decode("utf-8")
            self.assertIn("scrollbar-gutter: stable;", css_text)
            self.assertIn("--accent: #0F6B63;", css_text)
            self.assertIn(".swatch-balance", css_text)
            self.assertIn(".swatch-accelerated", css_text)
            self.assertNotIn("#b14138", css_text)
            visited_assets.add(css_route)

        js_queue = list(extractor.js_srcs)
        while js_queue:
            route = js_queue.pop(0)
            if route in visited_assets:
                continue
            self.assertIn(route, STATIC_ASSETS)
            js_resp = self.app.handle_request("GET", route)
            self.assertEqual(js_resp.status, HTTPStatus.OK)
            self.assertEqual(js_resp.content_type, "text/javascript; charset=utf-8")
            visited_assets.add(route)
            js_text = js_resp.body.decode("utf-8")
            base_dir = posixpath.dirname(route)
            for rel_import in _JS_RELATIVE_IMPORT_RE.findall(js_text):
                target_route = posixpath.normpath(posixpath.join(base_dir, rel_import))
                self.assertIn(target_route, STATIC_ASSETS, msg=f"{route} -> {rel_import}")
                js_queue.append(target_route)

        self.assertEqual(visited_assets, set(STATIC_ASSETS.keys()))


if __name__ == "__main__":
    unittest.main()
