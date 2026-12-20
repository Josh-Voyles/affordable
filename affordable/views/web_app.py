"""Standard-library HTTP server and request dispatch for Affordable."""

from __future__ import annotations

from dataclasses import dataclass
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
from typing import ClassVar
from urllib.parse import urlsplit

from views.api import (
    CalculationPayload,
    FormDefaults,
    PMI_WARNING_MESSAGE,
    ValidationError,
    calculate_payload,
    reject_json_constant,
)
from views.page import (
    APP_TITLE,
    DEFAULT_GUIDE_PATH,
    MISSING_GUIDE_MESSAGE,
    STATIC_ASSETS,
    load_guide,
    render_page,
    serialize_inline_json,
)

DEFAULT_HOST = "127.0.0.1"
DEFAULT_PORT = 8000
MAX_REQUEST_BODY_BYTES = 16_384
CONTENT_SECURITY_POLICY = (
    "default-src 'self'; "
    "script-src 'self'; "
    "style-src 'self'; "
    "img-src 'self' data:; "
    "object-src 'none'; "
    "base-uri 'none'; "
    "frame-ancestors 'none'"
)


@dataclass(frozen=True)
class HttpResponse:
    """Serialized HTTP response produced by AffordableWebApp."""

    status: int
    content_type: str
    body: bytes
    headers: tuple[tuple[str, str], ...] = ()


class AffordableWebApp:
    """Stateless HTTP routes for the Affordable web application."""

    def __init__(
        self,
        guide_path: Path = DEFAULT_GUIDE_PATH,
        defaults: FormDefaults | None = None,
    ) -> None:
        self.guide_path = guide_path
        self.defaults = defaults or FormDefaults()

    def handle_request(
        self, method: str, path: str, body: bytes = b""
    ) -> HttpResponse:
        route = urlsplit(path).path
        if route == "/":
            return self._handle_index(method)
        if route == "/api/calculate":
            return self._handle_calculate(method, body)
        if route in STATIC_ASSETS:
            return self._handle_static(method, route)
        return self._json_response(HTTPStatus.NOT_FOUND, {"error": "Not found."})

    def _handle_index(self, method: str) -> HttpResponse:
        if method not in ("GET", "HEAD"):
            return self._method_not_allowed()
        return HttpResponse(
            status=HTTPStatus.OK,
            content_type="text/html; charset=utf-8",
            body=self.render_page().encode("utf-8"),
            headers=(("Content-Security-Policy", CONTENT_SECURITY_POLICY),),
        )

    def _handle_static(self, method: str, route: str) -> HttpResponse:
        if method not in ("GET", "HEAD"):
            return self._method_not_allowed()
        asset_path, content_type = STATIC_ASSETS[route]
        return HttpResponse(
            status=HTTPStatus.OK,
            content_type=content_type,
            body=asset_path.read_bytes(),
        )

    def _handle_calculate(self, method: str, body: bytes) -> HttpResponse:
        if method != "POST":
            return self._method_not_allowed()
        raw, error_response = self._parse_json_object(body)
        if error_response is not None or raw is None:
            return error_response or self._json_response(
                HTTPStatus.BAD_REQUEST, {"error": "Request body must be a JSON object."}
            )
        try:
            payload = calculate_payload(raw, self.defaults).to_dict()
        except ValidationError as exc:
            return self._json_response(HTTPStatus.BAD_REQUEST, {"error": str(exc)})
        return self._json_response(HTTPStatus.OK, payload)

    def _parse_json_object(
        self, body: bytes
    ) -> tuple[dict[str, object] | None, HttpResponse | None]:
        if len(body) > MAX_REQUEST_BODY_BYTES:
            return None, self._json_response(
                HTTPStatus.REQUEST_ENTITY_TOO_LARGE,
                {"error": "Request body is too large."},
            )
        try:
            text = body.decode("utf-8").strip()
            raw = (
                json.loads(text, parse_constant=reject_json_constant) if text else {}
            )
        except (UnicodeDecodeError, json.JSONDecodeError, ValueError):
            return None, self._json_response(
                HTTPStatus.BAD_REQUEST,
                {"error": "Request body must be valid JSON."},
            )
        if not isinstance(raw, dict):
            return None, self._json_response(
                HTTPStatus.BAD_REQUEST,
                {"error": "Request body must be a JSON object."},
            )
        return raw, None

    def render_page(self) -> str:
        return render_page(guide_path=self.guide_path, defaults=self.defaults)

    @staticmethod
    def _json_response(
        status: int,
        payload: object,
    ) -> HttpResponse:
        return HttpResponse(
            status=status,
            content_type="application/json; charset=utf-8",
            body=json.dumps(payload).encode("utf-8"),
        )

    @classmethod
    def _method_not_allowed(cls) -> HttpResponse:
        return cls._json_response(
            HTTPStatus.METHOD_NOT_ALLOWED,
            {"error": "Method not allowed."},
        )


class AffordableRequestHandler(BaseHTTPRequestHandler):
    """HTTP request handler bound to an AffordableWebApp instance."""

    web_app: ClassVar[AffordableWebApp]

    def do_GET(self) -> None:
        self._dispatch("GET")

    def do_HEAD(self) -> None:
        self._dispatch("HEAD", include_body=False)

    def do_POST(self) -> None:
        self._dispatch("POST")

    def _read_request_body(self) -> tuple[bytes | None, HttpResponse | None]:
        raw_length = self.headers.get("Content-Length", "0")
        try:
            content_length = int(raw_length)
        except ValueError:
            return None, AffordableWebApp._json_response(
                HTTPStatus.BAD_REQUEST,
                {"error": "Invalid Content-Length header."},
            )
        if content_length < 0:
            return None, AffordableWebApp._json_response(
                HTTPStatus.BAD_REQUEST,
                {"error": "Invalid Content-Length header."},
            )
        if content_length > MAX_REQUEST_BODY_BYTES:
            return None, AffordableWebApp._json_response(
                HTTPStatus.REQUEST_ENTITY_TOO_LARGE,
                {"error": "Request body is too large."},
            )
        if content_length == 0:
            return b"", None
        return self.rfile.read(content_length), None

    def _write_response(
        self, response: HttpResponse, *, include_body: bool = True
    ) -> None:
        self.send_response(response.status)
        self.send_header("Content-Type", response.content_type)
        self.send_header("Content-Length", str(len(response.body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        for header_name, header_value in response.headers:
            self.send_header(header_name, header_value)
        self.end_headers()
        if include_body:
            self.wfile.write(response.body)

    def _dispatch(self, method: str, *, include_body: bool = True) -> None:
        body, error_response = self._read_request_body()
        if error_response is not None or body is None:
            response = error_response or AffordableWebApp._json_response(
                HTTPStatus.BAD_REQUEST,
                {"error": "Invalid Content-Length header."},
            )
        else:
            response = self.web_app.handle_request(method, self.path, body)
        self._write_response(response, include_body=include_body)

    def log_message(self, format: str, *args: object) -> None:
        del format, args


def make_handler(app: AffordableWebApp) -> type[AffordableRequestHandler]:
    """Bind an AffordableWebApp instance to a request handler subclass."""
    return type(
        "BoundAffordableRequestHandler",
        (AffordableRequestHandler,),
        {"web_app": app},
    )


def create_server(
    host: str = DEFAULT_HOST,
    port: int = DEFAULT_PORT,
    app: AffordableWebApp | None = None,
) -> ThreadingHTTPServer:
    """Create an HTTP server bound to host and port."""
    web_app = app or AffordableWebApp()
    return ThreadingHTTPServer((host, port), make_handler(web_app))


def run_app(
    host: str = DEFAULT_HOST,
    port: int = DEFAULT_PORT,
) -> None:
    """Start the Affordable web server."""
    server = create_server(host=host, port=port)
    bound_host, bound_port = server.server_address[:2]
    print(f"{APP_TITLE} running at http://{bound_host}:{bound_port}/", flush=True)
    print("Press Ctrl+C to stop.", flush=True)

    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()


_make_handler = make_handler
_serialize_inline_json = serialize_inline_json

__all__ = [
    "APP_TITLE",
    "AffordableRequestHandler",
    "AffordableWebApp",
    "CONTENT_SECURITY_POLICY",
    "CalculationPayload",
    "DEFAULT_GUIDE_PATH",
    "DEFAULT_HOST",
    "DEFAULT_PORT",
    "FormDefaults",
    "HttpResponse",
    "MAX_REQUEST_BODY_BYTES",
    "MISSING_GUIDE_MESSAGE",
    "PMI_WARNING_MESSAGE",
    "ValidationError",
    "_make_handler",
    "_serialize_inline_json",
    "calculate_payload",
    "create_server",
    "load_guide",
    "make_handler",
    "run_app",
]
