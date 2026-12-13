"""Standard-library local web UI for Affordable."""

from __future__ import annotations

from dataclasses import dataclass
import html
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import threading
from urllib.parse import urlsplit
import webbrowser

from views.controller import (
    ALLOWED_LOAN_TERMS,
    AffordableController,
    FormDefaults,
    FormInputs,
    ValidationError,
)
from views.markdown_renderer import render_markdown

APP_TITLE = "Affordable"
MAX_REQUEST_BODY_BYTES = 16_384


def _reject_json_constant(token: str) -> object:
    raise ValueError(f"Invalid JSON constant: {token}")


@dataclass(frozen=True)
class HttpResponse:
    """Serialized HTTP response produced by AffordableWebApp."""

    status: int
    content_type: str
    body: bytes
    should_shutdown: bool = False


class AffordableWebApp:
    """Routes UI pages and JSON actions against an AffordableController."""

    def __init__(self, controller: AffordableController | None = None) -> None:
        self.controller = controller or AffordableController()
        self._lock = threading.Lock()

    def handle_request(
        self, method: str, path: str, body: bytes = b""
    ) -> HttpResponse:
        route = urlsplit(path).path
        if route == "/":
            return self._handle_index(method)
        if route == "/api/state":
            return self._handle_state(method)
        if route == "/api/calculate":
            return self._handle_calculate(method, body)
        if route == "/api/reset":
            return self._handle_reset(method, body)
        if route == "/api/quit":
            return self._handle_quit(method)
        return self._json_response(HTTPStatus.NOT_FOUND, {"error": "Not found."})

    def _handle_index(self, method: str) -> HttpResponse:
        if method != "GET":
            return self._method_not_allowed()
        return HttpResponse(
            status=HTTPStatus.OK,
            content_type="text/html; charset=utf-8",
            body=self.render_page().encode("utf-8"),
        )

    def _handle_state(self, method: str) -> HttpResponse:
        if method != "GET":
            return self._method_not_allowed()
        with self._lock:
            payload = self.controller.current_state.to_dict()
        return self._json_response(HTTPStatus.OK, payload)

    def _handle_calculate(self, method: str, body: bytes) -> HttpResponse:
        if method != "POST":
            return self._method_not_allowed()
        raw, error_response = self._parse_json_object(body)
        if error_response is not None or raw is None:
            return error_response or self._json_response(
                HTTPStatus.BAD_REQUEST, {"error": "Request body must be a JSON object."}
            )
        try:
            inputs = FormInputs.from_mapping(raw)
            with self._lock:
                state = self.controller.calculate(inputs).to_dict()
        except ValidationError as exc:
            return self._json_response(HTTPStatus.BAD_REQUEST, {"error": str(exc)})
        return self._json_response(HTTPStatus.OK, state)

    def _handle_reset(self, method: str, body: bytes) -> HttpResponse:
        if method != "POST":
            return self._method_not_allowed()
        raw, error_response = self._parse_json_object(body)
        if error_response is not None or raw is None:
            return error_response or self._json_response(
                HTTPStatus.BAD_REQUEST, {"error": "Request body must be a JSON object."}
            )
        try:
            target_mode = (
                self.controller.parse_mode(raw["mode"]) if "mode" in raw else None
            )
            target_unit = (
                self.controller.parse_down_payment_unit(raw["down_payment_unit"])
                if "down_payment_unit" in raw
                else None
            )
            with self._lock:
                state = self.controller.reset(
                    mode=target_mode,
                    down_payment_unit=target_unit,
                ).to_dict()
        except ValidationError as exc:
            return self._json_response(HTTPStatus.BAD_REQUEST, {"error": str(exc)})
        return self._json_response(HTTPStatus.OK, state)

    def _handle_quit(self, method: str) -> HttpResponse:
        if method != "POST":
            return self._method_not_allowed()
        return self._json_response(
            HTTPStatus.OK,
            {"status": "closing"},
            should_shutdown=True,
        )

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
                json.loads(text, parse_constant=_reject_json_constant) if text else {}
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
        guide_html = render_markdown(self.controller.load_guide())
        defaults = self.controller.defaults
        term_options = "\n".join(
            f'<option value="{term}">{term}</option>' for term in ALLOWED_LOAN_TERMS
        )
        return _build_html_document(
            title=APP_TITLE,
            defaults=defaults,
            term_options=term_options,
            guide_html=guide_html,
        )

    @staticmethod
    def _json_response(
        status: int,
        payload: dict[str, object],
        should_shutdown: bool = False,
    ) -> HttpResponse:
        return HttpResponse(
            status=status,
            content_type="application/json; charset=utf-8",
            body=json.dumps(payload).encode("utf-8"),
            should_shutdown=should_shutdown,
        )

    @classmethod
    def _method_not_allowed(cls) -> HttpResponse:
        return cls._json_response(
            HTTPStatus.METHOD_NOT_ALLOWED,
            {"error": "Method not allowed."},
        )


def _make_handler(app: AffordableWebApp) -> type[BaseHTTPRequestHandler]:
    class RequestHandler(BaseHTTPRequestHandler):
        def do_GET(self) -> None:
            self._dispatch("GET")

        def do_POST(self) -> None:
            self._dispatch("POST")

        def _dispatch(self, method: str) -> None:
            raw_length = self.headers.get("Content-Length", "0")
            try:
                content_length = int(raw_length)
            except ValueError:
                content_length = -1

            if content_length < 0:
                response = AffordableWebApp._json_response(
                    HTTPStatus.BAD_REQUEST,
                    {"error": "Invalid Content-Length header."},
                )
            elif content_length > MAX_REQUEST_BODY_BYTES:
                response = AffordableWebApp._json_response(
                    HTTPStatus.REQUEST_ENTITY_TOO_LARGE,
                    {"error": "Request body is too large."},
                )
            elif content_length > 0:
                body = self.rfile.read(content_length)
                response = app.handle_request(method, self.path, body)
            else:
                response = app.handle_request(method, self.path)

            self.send_response(response.status)
            self.send_header("Content-Type", response.content_type)
            self.send_header("Content-Length", str(len(response.body)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.end_headers()
            self.wfile.write(response.body)

            if response.should_shutdown:
                threading.Thread(target=self.server.shutdown, daemon=True).start()

        def log_message(self, format: str, *args: object) -> None:
            del format, args

    return RequestHandler


def create_server(
    host: str = "127.0.0.1",
    port: int = 0,
    app: AffordableWebApp | None = None,
) -> ThreadingHTTPServer:
    """Create a loopback HTTP server bound to host and port."""
    web_app = app or AffordableWebApp()
    return ThreadingHTTPServer((host, port), _make_handler(web_app))


def run_app(
    host: str = "127.0.0.1",
    port: int = 0,
    open_browser: bool = True,
) -> None:
    """Start the local Affordable server and open it in the default browser."""
    server = create_server(host=host, port=port)
    bound_host, bound_port = server.server_address[:2]
    url = f"http://{bound_host}:{bound_port}/"
    print(f"{APP_TITLE} running at {url}")
    print("Press Ctrl+C or select Quit in the sidebar to stop.")

    if open_browser:
        threading.Timer(0.15, webbrowser.open, args=(url,)).start()

    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()


def _format_default(value: float, decimals: int | None = None) -> str:
    if decimals is not None:
        return f"{value:.{decimals}f}"
    if value.is_integer():
        return str(int(value))
    return str(value)


def _build_html_document(
    title: str,
    defaults: FormDefaults,
    term_options: str,
    guide_html: str,
) -> str:
    escaped_title = html.escape(title)
    monthly_placeholder = _format_default(defaults.monthly_payment)
    home_price_placeholder = _format_default(defaults.home_price)
    down_payment_placeholder = _format_default(defaults.down_payment)
    down_payment_percent_placeholder = _format_default(defaults.down_payment_percent)
    interest_placeholder = _format_default(defaults.interest_rate)
    hoa_placeholder = _format_default(defaults.hoa_monthly)
    tax_placeholder = _format_default(defaults.property_tax)
    pmi_placeholder = _format_default(defaults.pmi, decimals=2)
    insurance_placeholder = _format_default(defaults.house_insurance)
    default_term = str(defaults.loan_term)

    return f"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>{escaped_title}</title>
  <style>
    :root {{
      --sidebar-bg: #e6e6e0;
      --canvas-bg: #fafafa;
      --surface-bg: #ffffff;
      --border: #d8d8d0;
      --text: #1f2428;
      --muted: #5f666d;
      --accent: #b14138;
      --accent-dark: #92332c;
      --green: #1f7a3e;
      --blue: #1c71d8;
      --red: #d92d20;
    }}
    * {{ box-sizing: border-box; }}
    html, body {{
      margin: 0;
      padding: 0;
      height: 100%;
      background: var(--canvas-bg);
      color: var(--text);
      font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", "Noto Sans", sans-serif;
      font-size: 15px;
      line-height: 1.5;
    }}
    .shell {{
      display: grid;
      grid-template-columns: 184px 1fr;
      min-height: 100vh;
    }}
    .sidebar {{
      background: var(--sidebar-bg);
      border-right: 1px solid var(--border);
      display: flex;
      flex-direction: column;
      padding: 24px 16px;
      gap: 28px;
    }}
    .brand {{
      display: flex;
      flex-direction: column;
      align-items: center;
      gap: 8px;
      text-align: center;
    }}
    .brand-name {{
      font-size: 1.15rem;
      font-weight: 700;
      letter-spacing: 0.01em;
      color: var(--text);
    }}
    .nav {{
      display: flex;
      flex-direction: column;
      gap: 10px;
      flex: 1;
    }}
    .nav-button {{
      appearance: none;
      background: transparent;
      border: none;
      border-radius: 6px;
      padding: 10px 12px;
      font-size: 1rem;
      font-weight: 500;
      color: var(--text);
      cursor: pointer;
      text-align: center;
      transition: color 0.15s ease, background-color 0.15s ease;
    }}
    .nav-button:hover {{
      color: var(--accent);
      background: rgba(177, 65, 56, 0.08);
    }}
    .nav-button.active {{
      color: var(--accent);
      font-weight: 700;
      background: rgba(177, 65, 56, 0.12);
    }}
    .nav-button:focus-visible,
    .btn:focus-visible {{
      outline: 2px solid var(--accent);
      outline-offset: 2px;
    }}
    .main {{
      display: flex;
      flex-direction: column;
      min-width: 0;
    }}
    .summary-header {{
      background: var(--surface-bg);
      border-bottom: 1px solid var(--border);
      padding: 20px 32px;
    }}
    .summary-top {{
      display: flex;
      flex-wrap: wrap;
      align-items: baseline;
      justify-content: center;
      gap: 12px 32px;
      margin-bottom: 14px;
    }}
    .max-price-group {{
      display: flex;
      align-items: baseline;
      gap: 14px;
    }}
    .max-price-label {{
      font-weight: 600;
      font-size: 1.05rem;
    }}
    .max-price-value {{
      font-size: 1.6rem;
      font-weight: 700;
      color: var(--green);
      font-variant-numeric: tabular-nums;
    }}
    .down-payment-note {{
      font-style: italic;
      color: var(--muted);
      min-width: 150px;
      text-align: center;
      font-variant-numeric: tabular-nums;
    }}
    .monthly-breakdown {{
      text-align: center;
      font-size: 0.88rem;
      color: var(--muted);
      font-variant-numeric: tabular-nums;
      margin: -4px 0 14px;
    }}
    .summary-metrics {{
      display: grid;
      grid-template-columns: repeat(3, minmax(120px, 200px));
      justify-content: center;
      gap: 12px 24px;
      text-align: center;
    }}
    .metric-label {{
      font-size: 0.9rem;
      color: var(--muted);
      font-weight: 600;
    }}
    .metric-value {{
      font-size: 1.15rem;
      font-weight: 700;
      font-variant-numeric: tabular-nums;
      margin-top: 2px;
    }}
    .metric-cost {{ color: var(--blue); }}
    .metric-principal {{ color: var(--text); }}
    .metric-interest {{ color: var(--red); }}
    .content {{
      flex: 1;
      padding: 28px 32px 40px;
      overflow-y: auto;
    }}
    .panel {{
      max-width: 720px;
      margin: 0 auto;
    }}
    .hidden {{ display: none !important; }}
    .form-card {{
      background: var(--surface-bg);
      border: 1px solid var(--border);
      border-radius: 10px;
      padding: 28px 32px;
    }}
    .mode-toggle-wrap {{
      display: flex;
      justify-content: center;
      margin-bottom: 22px;
    }}
    .mode-toggle {{
      display: inline-flex;
      background: #f4f4ef;
      border: 1px solid var(--border);
      border-radius: 8px;
      padding: 3px;
      gap: 3px;
    }}
    .mode-tab {{
      appearance: none;
      border: none;
      border-radius: 6px;
      padding: 7px 16px;
      font-size: 0.92rem;
      font-weight: 600;
      color: var(--muted);
      background: transparent;
      cursor: pointer;
      transition: color 0.15s ease, background-color 0.15s ease;
    }}
    .mode-tab:hover {{
      color: var(--text);
    }}
    .mode-tab.active {{
      background: var(--accent);
      color: #ffffff;
    }}
    .mode-tab:focus-visible {{
      outline: 2px solid var(--accent);
      outline-offset: 2px;
    }}
    .form-grid {{
      display: grid;
      grid-template-columns: minmax(180px, 240px) 170px 68px;
      align-items: center;
      justify-content: center;
      gap: 16px 14px;
    }}
    .form-grid label {{
      text-align: right;
      font-weight: 500;
    }}
    .form-grid input,
    .form-grid select {{
      width: 100%;
      height: 36px;
      padding: 6px 10px;
      border: 1px solid #c5c5bc;
      border-radius: 6px;
      font-size: 0.95rem;
      text-align: right;
      background: #fff;
      color: var(--text);
      font-variant-numeric: tabular-nums;
    }}
    .form-grid input:focus,
    .form-grid select:focus {{
      outline: 2px solid rgba(177, 65, 56, 0.25);
      border-color: var(--accent);
    }}
    .unit {{
      color: var(--muted);
      font-size: 0.92rem;
    }}
    .unit-toggle {{
      display: inline-flex;
      align-items: stretch;
      width: 100%;
      height: 36px;
      background: #f4f4ef;
      border: 1px solid var(--border);
      border-radius: 6px;
      padding: 2px;
      gap: 2px;
    }}
    .unit-option {{
      appearance: none;
      flex: 1;
      min-width: 0;
      border: none;
      border-radius: 4px;
      padding: 0;
      font-size: 0.88rem;
      font-weight: 600;
      line-height: 1;
      color: var(--muted);
      background: transparent;
      cursor: pointer;
      transition: color 0.15s ease, background-color 0.15s ease;
    }}
    .unit-option:hover {{
      color: var(--text);
    }}
    .unit-option.active {{
      background: var(--accent);
      color: #ffffff;
    }}
    .unit-option:focus-visible {{
      outline: 2px solid var(--accent);
      outline-offset: 1px;
    }}
    .divider {{
      border: 0;
      border-top: 1px solid var(--border);
      margin: 24px 0 20px;
    }}
    .actions {{
      display: flex;
      justify-content: center;
      gap: 14px;
    }}
    .btn {{
      min-width: 112px;
      height: 38px;
      padding: 0 18px;
      border-radius: 6px;
      font-size: 0.95rem;
      font-weight: 600;
      cursor: pointer;
      border: 1px solid #c5c5bc;
      background: #f4f4ef;
      color: var(--text);
    }}
    .btn:hover {{ background: #eaeae2; }}
    .btn-primary {{
      background: var(--accent);
      border-color: var(--accent);
      color: #ffffff;
    }}
    .btn-primary:hover {{
      background: var(--accent-dark);
      border-color: var(--accent-dark);
    }}
    .error-banner {{
      margin-bottom: 18px;
      padding: 10px 14px;
      border-radius: 6px;
      background: #fef2f2;
      border: 1px solid #fecaca;
      color: #991b1b;
      font-size: 0.92rem;
    }}
    .guide-card {{
      background: var(--surface-bg);
      border: 1px solid var(--border);
      border-radius: 10px;
      padding: 28px 34px;
    }}
    .guide-card h1 {{ margin-top: 0; font-size: 1.65rem; }}
    .guide-card h2 {{
      margin-top: 26px;
      font-size: 1.25rem;
      border-bottom: 1px solid var(--border);
      padding-bottom: 6px;
    }}
    .guide-card h3 {{ margin-top: 20px; font-size: 1.05rem; }}
    .guide-card code {{
      background: #f1f1ec;
      padding: 1px 5px;
      border-radius: 4px;
      font-size: 0.9em;
    }}
    .guide-card a {{ color: var(--blue); }}
    dialog {{
      border: 1px solid var(--border);
      border-radius: 10px;
      padding: 22px 26px;
      max-width: 420px;
      box-shadow: 0 12px 32px rgba(0, 0, 0, 0.16);
    }}
    dialog::backdrop {{ background: rgba(0, 0, 0, 0.35); }}
    .dialog-title {{
      margin: 0 0 10px;
      font-size: 1.1rem;
      color: var(--accent);
    }}
    .dialog-actions {{
      margin-top: 18px;
      display: flex;
      justify-content: flex-end;
    }}
    .closed-screen {{
      max-width: 480px;
      margin: 80px auto;
      padding: 28px;
      text-align: center;
      background: var(--surface-bg);
      border: 1px solid var(--border);
      border-radius: 10px;
    }}
    @media (max-width: 720px) {{
      .shell {{ grid-template-columns: 1fr; }}
      .sidebar {{
        flex-direction: row;
        align-items: center;
        padding: 12px 16px;
        gap: 10px;
        border-right: none;
        border-bottom: 1px solid var(--border);
      }}
      .brand {{ flex-direction: row; gap: 8px; }}
      .brand-icon {{ width: 36px; height: 36px; }}
      .brand-name {{ font-size: 1rem; }}
      .nav {{ flex-direction: row; justify-content: center; gap: 6px; }}
      .nav-button {{ padding: 8px 10px; font-size: 0.92rem; }}
      .summary-header {{ padding: 16px; }}
      .summary-metrics {{
        grid-template-columns: repeat(3, minmax(0, 1fr));
        gap: 8px 12px;
      }}
      .content {{ padding: 18px 14px 28px; }}
      .form-card {{ padding: 20px 16px; }}
      .guide-card {{ padding: 20px 18px; }}
      .mode-toggle {{ width: 100%; max-width: 380px; }}
      .mode-tab {{ flex: 1; text-align: center; }}
      .form-grid {{ grid-template-columns: 1fr 124px 68px; gap: 12px 10px; }}
      .form-grid label {{ text-align: left; font-size: 0.92rem; }}
    }}
    @media (max-width: 440px) {{
      .mode-tab {{
        padding: 8px 10px;
        font-size: 0.84rem;
        white-space: normal;
      }}
      .form-grid {{ grid-template-columns: 1fr 104px 64px; }}
    }}
  </style>
</head>
<body>
  <div id="appShell" class="shell">
    <aside class="sidebar">
      <div class="brand">
        <svg class="brand-icon" width="64" height="64" viewBox="0 0 64 64" fill="none"
             aria-hidden="true">
          <rect width="64" height="64" rx="14" fill="#ffffff"/>
          <path d="M12 31L32 14L52 31" stroke="#b14138" stroke-width="4.5"
                stroke-linecap="round" stroke-linejoin="round"/>
          <path d="M19 29V49H45V29" stroke="#1f2428" stroke-width="3.5"
                stroke-linecap="round" stroke-linejoin="round"/>
          <path d="M26 39L30.5 43.5L39 34.5" stroke="#1f7a3e" stroke-width="3.5"
                stroke-linecap="round" stroke-linejoin="round"/>
        </svg>
        <div class="brand-name">{escaped_title}</div>
      </div>
      <nav class="nav" aria-label="Main navigation">
        <button id="calculatorNavButton" type="button" class="nav-button active"
                aria-current="page">Calculator</button>
        <button id="guideNavButton" type="button" class="nav-button">Guide</button>
      </nav>
      <button id="quitButton" type="button" class="nav-button">Quit</button>
    </aside>

    <div class="main">
      <header class="summary-header" aria-live="polite">
        <div class="summary-top">
          <div class="max-price-group">
            <span id="heroLabel" class="max-price-label">Your Max House Price:</span>
            <span id="heroValue" class="max-price-value">$0</span>
          </div>
          <div id="downPaymentHeader" class="down-payment-note">-</div>
        </div>
        <div id="monthlyBreakdown" class="monthly-breakdown hidden"></div>
        <div class="summary-metrics">
          <div>
            <div class="metric-label">Total Cost</div>
            <div id="totalCost" class="metric-value metric-cost">$0</div>
          </div>
          <div>
            <div class="metric-label">Principal</div>
            <div id="principal" class="metric-value metric-principal">$0</div>
          </div>
          <div>
            <div class="metric-label">Interest</div>
            <div id="interest" class="metric-value metric-interest">$0</div>
          </div>
        </div>
      </header>

      <main class="content">
        <section id="calculatorPage" class="panel">
          <form id="calculatorForm" class="form-card" novalidate>
            <div class="mode-toggle-wrap">
              <div id="modeSwitch" class="mode-toggle" role="tablist" aria-label="Calculator mode">
                <button id="affordabilityModeTab" type="button" role="tab"
                        class="mode-tab active" data-mode="affordability"
                        aria-selected="true" aria-controls="calculatorFormFields"
                        tabindex="0">Find Home Price</button>
                <button id="paymentModeTab" type="button" role="tab"
                        class="mode-tab" data-mode="payment"
                        aria-selected="false" aria-controls="calculatorFormFields"
                        tabindex="-1">Find Monthly Payment</button>
              </div>
            </div>
            <div id="errorBanner" class="error-banner hidden" role="alert"></div>
            <div id="calculatorFormFields" class="form-grid" role="tabpanel"
                 aria-labelledby="affordabilityModeTab">
              <label id="monthlyPaymentLabel" for="monthlyPayment">Desired Monthly Payment:</label>
              <input id="monthlyPayment" name="monthly_payment" type="text" inputmode="decimal"
                     placeholder="{monthly_placeholder}" autocomplete="off">
              <span id="monthlyPaymentUnit" class="unit">$/mo</span>

              <label id="homePriceLabel" for="homePrice" class="hidden">Home Price:</label>
              <input id="homePrice" name="home_price" type="text" inputmode="decimal"
                     placeholder="{home_price_placeholder}" autocomplete="off"
                     class="hidden" disabled>
              <span id="homePriceUnit" class="unit hidden">$</span>

              <label for="downPayment">Down Payment:</label>
              <input id="downPayment" name="down_payment" type="text" inputmode="decimal"
                     placeholder="{down_payment_placeholder}" autocomplete="off">
              <div id="downPaymentUnitSwitch" class="unit-toggle" role="radiogroup"
                   aria-label="Down payment unit">
                <button id="downPaymentDollarsBtn" type="button" role="radio"
                        class="unit-option active" data-unit="dollars"
                        aria-label="Dollars ($)" aria-checked="true" tabindex="0">$</button>
                <button id="downPaymentPercentBtn" type="button" role="radio"
                        class="unit-option" data-unit="percent"
                        aria-label="Percent (%)" aria-checked="false" tabindex="-1">%</button>
              </div>

              <label for="interestRate">Interest Rate:</label>
              <input id="interestRate" name="interest_rate" type="text" inputmode="decimal"
                     placeholder="{interest_placeholder}" autocomplete="off">
              <span class="unit">%</span>

              <label for="loanTerm">Loan Term:</label>
              <select id="loanTerm" name="loan_term">
                {term_options}
              </select>
              <span class="unit">yrs</span>

              <label for="hoaMonthly">Expected HOA:</label>
              <input id="hoaMonthly" name="hoa_monthly" type="text" inputmode="decimal"
                     maxlength="9" placeholder="{hoa_placeholder}" autocomplete="off">
              <span class="unit">$/mo</span>

              <label for="propertyTax">Property Tax Rate:</label>
              <input id="propertyTax" name="property_tax" type="text" inputmode="decimal"
                     maxlength="6" placeholder="{tax_placeholder}" autocomplete="off">
              <span class="unit">%/yr</span>

              <label for="pmi">Private Mortgage Insurance:</label>
              <input id="pmi" name="pmi" type="text" inputmode="decimal"
                     maxlength="6" placeholder="{pmi_placeholder}" autocomplete="off">
              <span class="unit">%</span>

              <label for="houseInsurance">Homeowner's Insurance:</label>
              <input id="houseInsurance" name="house_insurance" type="text" inputmode="decimal"
                     maxlength="6" placeholder="{insurance_placeholder}" autocomplete="off">
              <span class="unit">%/yr</span>
            </div>

            <hr class="divider">

            <div class="actions">
              <button id="resetButton" type="button" class="btn">Reset</button>
              <button id="calculateButton" type="submit" class="btn btn-primary">Calculate</button>
            </div>
          </form>
        </section>

        <section id="guidePage" class="panel hidden">
          <article class="guide-card">
            {guide_html}
          </article>
        </section>
      </main>
    </div>
  </div>

  <div id="closedScreen" class="closed-screen hidden">
    <h2>{escaped_title} stopped</h2>
    <p>The local Python server has shut down. You can close this browser tab.</p>
  </div>

  <dialog id="pmiDialog">
    <h3 class="dialog-title">PMI Notice</h3>
    <p id="pmiDialogMessage"></p>
    <div class="dialog-actions">
      <button id="pmiDialogClose" type="button" class="btn btn-primary">OK</button>
    </div>
  </dialog>

  <script>
    const form = document.getElementById("calculatorForm");
    const formFields = document.getElementById("calculatorFormFields");
    const errorBanner = document.getElementById("errorBanner");
    const calculatorPage = document.getElementById("calculatorPage");
    const guidePage = document.getElementById("guidePage");
    const calculatorNavButton = document.getElementById("calculatorNavButton");
    const guideNavButton = document.getElementById("guideNavButton");
    const quitButton = document.getElementById("quitButton");
    const resetButton = document.getElementById("resetButton");
    const pmiDialog = document.getElementById("pmiDialog");
    const pmiDialogMessage = document.getElementById("pmiDialogMessage");
    const pmiDialogClose = document.getElementById("pmiDialogClose");
    const heroLabel = document.getElementById("heroLabel");
    const heroValue = document.getElementById("heroValue");
    const monthlyBreakdown = document.getElementById("monthlyBreakdown");
    const modeSwitch = document.getElementById("modeSwitch");
    const modeTabs = Array.from(modeSwitch.querySelectorAll('[role="tab"]'));
    const monthlyPaymentInput = document.getElementById("monthlyPayment");
    const homePriceInput = document.getElementById("homePrice");
    const downPaymentInput = document.getElementById("downPayment");
    const downPaymentUnitSwitch = document.getElementById("downPaymentUnitSwitch");
    const downPaymentUnitRadios = Array.from(
      downPaymentUnitSwitch.querySelectorAll('[role="radio"]')
    );
    const loanTermSelect = document.getElementById("loanTerm");
    const affordabilityRow = [
      document.getElementById("monthlyPaymentLabel"),
      monthlyPaymentInput,
      document.getElementById("monthlyPaymentUnit"),
    ];
    const paymentRow = [
      document.getElementById("homePriceLabel"),
      homePriceInput,
      document.getElementById("homePriceUnit"),
    ];

    const numericInputs = Array.from(form.querySelectorAll('input[type="text"]'));
    const validPartialNumber = /^\\d*(\\.\\d*)?$/;
    const DEFAULT_LOAN_TERM = "{default_term}";
    const DOWN_PAYMENT_PLACEHOLDERS = {{
      dollars: "{down_payment_placeholder}",
      percent: "{down_payment_percent_placeholder}",
    }};
    let activeMode = "affordability";
    let activeDownPaymentUnit = "dollars";
    const downPaymentDrafts = {{ dollars: "", percent: "" }};

    function formatCurrency(value) {{
      return "$" + Number(value).toLocaleString("en-US");
    }}

    function formatHeroValue(mode, amount) {{
      return mode === "payment"
        ? formatCurrency(amount) + "/mo"
        : formatCurrency(amount);
    }}

    function showError(message) {{
      if (!message) {{
        errorBanner.textContent = "";
        errorBanner.classList.add("hidden");
        return;
      }}
      errorBanner.textContent = message;
      errorBanner.classList.remove("hidden");
    }}

    function formatBreakdown(breakdown) {{
      const items = [
        ["P&I", breakdown.principal_and_interest],
        ["Tax", breakdown.property_tax],
        ["Insurance", breakdown.house_insurance],
        ["HOA", breakdown.hoa],
        ["PMI", breakdown.pmi],
      ];
      return items
        .filter(([, amount]) => Number(amount) > 0)
        .map(([label, amount]) => `${{label}} ${{formatCurrency(amount)}}`)
        .join(" \\u00b7 ");
    }}

    function clearSummary() {{
      heroLabel.textContent =
        activeMode === "payment"
          ? "Estimated Monthly Payment:"
          : "Your Max House Price:";
      heroValue.textContent = formatHeroValue(activeMode, 0);
      document.getElementById("totalCost").textContent = "$0";
      document.getElementById("principal").textContent = "$0";
      document.getElementById("interest").textContent = "$0";
      document.getElementById("downPaymentHeader").textContent = "-";
      monthlyBreakdown.textContent = "";
      monthlyBreakdown.classList.add("hidden");
    }}

    function applyModeUi(mode) {{
      activeMode = mode === "payment" ? "payment" : "affordability";
      const isPayment = activeMode === "payment";
      modeTabs.forEach((tab) => {{
        const selected = tab.dataset.mode === activeMode;
        tab.classList.toggle("active", selected);
        tab.setAttribute("aria-selected", selected ? "true" : "false");
        tab.tabIndex = selected ? 0 : -1;
        if (selected) {{
          formFields.setAttribute("aria-labelledby", tab.id);
        }}
      }});
      affordabilityRow.forEach((el) => el.classList.toggle("hidden", isPayment));
      paymentRow.forEach((el) => el.classList.toggle("hidden", !isPayment));
      monthlyPaymentInput.disabled = isPayment;
      homePriceInput.disabled = !isPayment;
    }}

    function switchMode(mode, shouldFocus) {{
      if (mode !== "affordability" && mode !== "payment") {{
        return;
      }}
      if (mode === activeMode) {{
        return;
      }}
      applyModeUi(mode);
      showError("");
      clearSummary();
      if (shouldFocus) {{
        const targetTab = modeTabs.find((tab) => tab.dataset.mode === activeMode);
        if (targetTab) {{
          targetTab.focus();
        }}
      }}
    }}

    function applyDownPaymentUnitUi(unit) {{
      activeDownPaymentUnit = unit === "percent" ? "percent" : "dollars";
      downPaymentUnitRadios.forEach((radio) => {{
        const selected = radio.dataset.unit === activeDownPaymentUnit;
        radio.classList.toggle("active", selected);
        radio.setAttribute("aria-checked", selected ? "true" : "false");
        radio.tabIndex = selected ? 0 : -1;
      }});
      downPaymentInput.placeholder = DOWN_PAYMENT_PLACEHOLDERS[activeDownPaymentUnit];
    }}

    function switchDownPaymentUnit(unit, shouldFocus) {{
      if (unit !== "dollars" && unit !== "percent") {{
        return;
      }}
      if (unit === activeDownPaymentUnit) {{
        return;
      }}
      downPaymentDrafts[activeDownPaymentUnit] = downPaymentInput.value;
      applyDownPaymentUnitUi(unit);
      const restored = downPaymentDrafts[activeDownPaymentUnit] || "";
      downPaymentInput.value = restored;
      downPaymentInput.dataset.lastValid = restored;
      showError("");
      if (shouldFocus) {{
        const targetRadio = downPaymentUnitRadios.find(
          (radio) => radio.dataset.unit === activeDownPaymentUnit
        );
        if (targetRadio) {{
          targetRadio.focus();
        }}
      }}
    }}

    function renderState(state) {{
      const mode = state.mode === "payment" ? "payment" : "affordability";
      if (mode !== activeMode) {{
        applyModeUi(mode);
      }}
      if (
        (state.down_payment_unit === "dollars" || state.down_payment_unit === "percent") &&
        state.down_payment_unit !== activeDownPaymentUnit
      ) {{
        applyDownPaymentUnitUi(state.down_payment_unit);
      }}
      heroLabel.textContent =
        mode === "payment"
          ? "Estimated Monthly Payment:"
          : "Your Max House Price:";
      const primaryAmount =
        mode === "payment" ? state.monthly_payment : state.home_price;
      heroValue.textContent = formatHeroValue(mode, primaryAmount);
      document.getElementById("totalCost").textContent = formatCurrency(state.total_loan_cost);
      document.getElementById("principal").textContent = formatCurrency(state.total_principal);
      document.getElementById("interest").textContent = formatCurrency(state.total_interest);
      document.getElementById("downPaymentHeader").textContent = state.down_payment_label;

      const breakdownText =
        Number(state.monthly_payment) > 0 && state.monthly_breakdown
          ? formatBreakdown(state.monthly_breakdown)
          : "";
      if (breakdownText) {{
        monthlyBreakdown.textContent = breakdownText;
        monthlyBreakdown.classList.remove("hidden");
      }} else {{
        monthlyBreakdown.textContent = "";
        monthlyBreakdown.classList.add("hidden");
      }}

      if (state.pmi_warning) {{
        pmiDialogMessage.textContent = state.pmi_warning;
        if (typeof pmiDialog.showModal === "function") {{
          pmiDialog.showModal();
        }}
      }}
    }}

    modeTabs.forEach((tab) => {{
      tab.addEventListener("click", () => switchMode(tab.dataset.mode, false));
    }});

    modeSwitch.addEventListener("keydown", (event) => {{
      const currentIndex = modeTabs.findIndex((tab) => tab.dataset.mode === activeMode);
      let nextIndex = -1;
      if (event.key === "ArrowRight") {{
        nextIndex = (currentIndex + 1) % modeTabs.length;
      }} else if (event.key === "ArrowLeft") {{
        nextIndex = (currentIndex - 1 + modeTabs.length) % modeTabs.length;
      }} else if (event.key === "Home") {{
        nextIndex = 0;
      }} else if (event.key === "End") {{
        nextIndex = modeTabs.length - 1;
      }}
      if (nextIndex !== -1) {{
        event.preventDefault();
        switchMode(modeTabs[nextIndex].dataset.mode, true);
      }}
    }});

    downPaymentUnitRadios.forEach((radio) => {{
      radio.addEventListener("click", () => switchDownPaymentUnit(radio.dataset.unit, false));
    }});

    downPaymentUnitSwitch.addEventListener("keydown", (event) => {{
      const currentIndex = downPaymentUnitRadios.findIndex(
        (radio) => radio.dataset.unit === activeDownPaymentUnit
      );
      let nextIndex = -1;
      if (event.key === "ArrowRight" || event.key === "ArrowDown") {{
        nextIndex = (currentIndex + 1) % downPaymentUnitRadios.length;
      }} else if (event.key === "ArrowLeft" || event.key === "ArrowUp") {{
        nextIndex =
          (currentIndex - 1 + downPaymentUnitRadios.length) %
          downPaymentUnitRadios.length;
      }} else if (event.key === "Home") {{
        nextIndex = 0;
      }} else if (event.key === "End") {{
        nextIndex = downPaymentUnitRadios.length - 1;
      }}
      if (nextIndex !== -1) {{
        event.preventDefault();
        switchDownPaymentUnit(downPaymentUnitRadios[nextIndex].dataset.unit, true);
      }}
    }});

    numericInputs.forEach((input) => {{
      input.dataset.lastValid = "";
      input.addEventListener("input", () => {{
        if (validPartialNumber.test(input.value)) {{
          input.dataset.lastValid = input.value;
        }} else {{
          input.value = input.dataset.lastValid || "";
        }}
      }});
    }});

    calculatorNavButton.addEventListener("click", () => {{
      calculatorPage.classList.remove("hidden");
      guidePage.classList.add("hidden");
      calculatorNavButton.classList.add("active");
      calculatorNavButton.setAttribute("aria-current", "page");
      guideNavButton.classList.remove("active");
      guideNavButton.removeAttribute("aria-current");
    }});

    guideNavButton.addEventListener("click", () => {{
      calculatorPage.classList.add("hidden");
      guidePage.classList.remove("hidden");
      guideNavButton.classList.add("active");
      guideNavButton.setAttribute("aria-current", "page");
      calculatorNavButton.classList.remove("active");
      calculatorNavButton.removeAttribute("aria-current");
    }});

    pmiDialogClose.addEventListener("click", () => pmiDialog.close());

    form.addEventListener("submit", async (event) => {{
      event.preventDefault();
      showError("");
      const payload = Object.fromEntries(new FormData(form).entries());
      payload.mode = activeMode;
      payload.down_payment_unit = activeDownPaymentUnit;
      try {{
        const response = await fetch("/api/calculate", {{
          method: "POST",
          headers: {{ "Content-Type": "application/json" }},
          body: JSON.stringify(payload),
        }});
        const data = await response.json();
        if (!response.ok) {{
          showError(data.error || "Unable to calculate mortgage estimate.");
          return;
        }}
        renderState(data);
      }} catch (_err) {{
        showError("Unable to reach the local Affordable server.");
      }}
    }});

    resetButton.addEventListener("click", async () => {{
      showError("");
      form.reset();
      loanTermSelect.value = DEFAULT_LOAN_TERM;
      downPaymentDrafts.dollars = "";
      downPaymentDrafts.percent = "";
      numericInputs.forEach((input) => {{
        input.value = "";
        input.dataset.lastValid = "";
      }});
      applyModeUi(activeMode);
      applyDownPaymentUnitUi(activeDownPaymentUnit);
      try {{
        const response = await fetch("/api/reset", {{
          method: "POST",
          headers: {{ "Content-Type": "application/json" }},
          body: JSON.stringify({{
            mode: activeMode,
            down_payment_unit: activeDownPaymentUnit,
          }}),
        }});
        if (response.ok) {{
          renderState(await response.json());
          return;
        }}
        clearSummary();
      }} catch (_err) {{
        clearSummary();
      }}
    }});

    quitButton.addEventListener("click", async () => {{
      try {{
        await fetch("/api/quit", {{ method: "POST" }});
      }} finally {{
        document.getElementById("appShell").classList.add("hidden");
        document.getElementById("closedScreen").classList.remove("hidden");
      }}
    }});
  </script>
</body>
</html>
"""
