"""Standard-library web application for Affordable."""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
import html
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import math
from pathlib import Path
import re
from typing import Mapping, TypeVar
from urllib.parse import urlsplit

from models.affordability_calculator import (
    CalculatorMode,
    DownPaymentUnit,
    LoanAssumptions,
    LoanType,
    MortgageResult,
    RoundedMonthlyBreakdown,
    calculate_affordability,
    calculate_monthly_payment,
)
from views.markdown_renderer import render_markdown

APP_TITLE = "Affordable"
DEFAULT_HOST = "127.0.0.1"
DEFAULT_PORT = 8000
MAX_REQUEST_BODY_BYTES = 16_384
NUMERIC_INPUT_PATTERN = re.compile(r"^(?:\d+(?:\.\d*)?|\.\d+)$")
ALLOWED_LOAN_TERMS: tuple[int, ...] = (30, 15)
RECOMMENDED_DOWN_PAYMENT_PERCENT = 20
PMI_WARNING_MESSAGE = (
    "Private Mortgage Insurance is typically required for conventional loans "
    "with down payments less than 20%."
)
MISSING_GUIDE_MESSAGE = (
    "File Not Found: Please open an issue -> https://github.com/Josh-Voyles/affordable/issues"
)
DEFAULT_GUIDE_PATH = Path(__file__).resolve().parent.parent / "docs" / "user_guide.md"

_E = TypeVar("_E", bound=Enum)


class ValidationError(ValueError):
    """Raised when a client supplies invalid calculator input."""


@dataclass(frozen=True)
class FormDefaults:
    """Placeholder default values applied when an input field is left blank."""

    monthly_payment: float = 3000.0
    down_payment: float = 85000.0
    interest_rate: float = 6.125
    loan_term: int = 30
    hoa_monthly: float = 350.0
    property_tax: float = 0.74
    pmi: float = 0.0
    house_insurance: float = 0.74
    home_price: float = 425000.0
    down_payment_percent: float = 20.0


@dataclass(frozen=True)
class CalculationPayload:
    """Serialized calculation response returned by POST /api/calculate."""

    mode: CalculatorMode
    home_price: int
    monthly_payment: int
    monthly_breakdown: RoundedMonthlyBreakdown
    total_loan_cost: int
    total_principal: int
    total_interest: int
    down_payment_percent: int | float | None
    pmi_warning: str | None
    down_payment_unit: DownPaymentUnit
    down_payment_amount: int
    loan_type: LoanType

    @property
    def down_payment_label(self) -> str:
        if self.down_payment_percent is None:
            return "-"
        if self.down_payment_unit is DownPaymentUnit.PERCENT:
            return f"Down Payment: ${self.down_payment_amount:,}"
        return f"Down Payment: {self.down_payment_percent}%"

    def to_dict(self) -> dict[str, object]:
        return {
            "mode": self.mode.value,
            "home_price": self.home_price,
            "monthly_payment": self.monthly_payment,
            "monthly_breakdown": self.monthly_breakdown.to_dict(),
            "total_loan_cost": self.total_loan_cost,
            "total_principal": self.total_principal,
            "total_interest": self.total_interest,
            "down_payment_percent": self.down_payment_percent,
            "down_payment_label": self.down_payment_label,
            "pmi_warning": self.pmi_warning,
            "down_payment_unit": self.down_payment_unit.value,
            "down_payment_amount": self.down_payment_amount,
            "loan_type": self.loan_type.value,
        }


@dataclass(frozen=True)
class HttpResponse:
    """Serialized HTTP response produced by AffordableWebApp."""

    status: int
    content_type: str
    body: bytes


def _reject_json_constant(token: str) -> object:
    raise ValueError(f"Invalid JSON constant: {token}")


def _parse_enum(
    raw: object,
    enum_cls: type[_E],
    default: _E,
    error_message: str,
) -> _E:
    if raw is None:
        return default
    if isinstance(raw, enum_cls):
        return raw
    if isinstance(raw, str):
        try:
            return enum_cls(raw.strip())
        except ValueError:
            pass
    raise ValidationError(error_message)


def _validate_numeric_value(raw: int | float, label: str) -> float:
    try:
        value = float(raw)
    except OverflowError as exc:
        raise ValidationError(f"{label} must be a finite non-negative number.") from exc
    if not math.isfinite(value) or value < 0.0:
        raise ValidationError(f"{label} must be a finite non-negative number.")
    return 0.0 if value == 0.0 else value


def _parse_number_text(raw: str, default: float, label: str) -> float:
    text = raw.strip()
    if not text:
        return default
    if not NUMERIC_INPUT_PATTERN.match(text):
        raise ValidationError(f"{label} must be a non-negative number.")
    value = float(text)
    if not math.isfinite(value):
        raise ValidationError(f"{label} must be a finite non-negative number.")
    return 0.0 if value == 0.0 else value


def _parse_number(raw: object, default: float, label: str) -> float:
    if raw is None:
        return default
    if isinstance(raw, bool):
        raise ValidationError(f"{label} must be a non-negative number.")
    if isinstance(raw, (int, float)):
        return _validate_numeric_value(raw, label)
    if isinstance(raw, str):
        return _parse_number_text(raw, default, label)
    raise ValidationError(f"{label} must be a non-negative number.")


def _parse_loan_term(raw: object) -> int:
    if raw is None:
        return ALLOWED_LOAN_TERMS[0]
    if isinstance(raw, bool):
        term: int | None = None
    elif isinstance(raw, int):
        term = raw
    elif isinstance(raw, str):
        text = raw.strip()
        if not text:
            return ALLOWED_LOAN_TERMS[0]
        term = int(text) if text.isdigit() else None
    else:
        term = None

    if term in ALLOWED_LOAN_TERMS:
        return term
    allowed = ", ".join(str(option) for option in ALLOWED_LOAN_TERMS)
    raise ValidationError(f"Loan Term must be one of: {allowed}.")


def _parse_assumptions(
    data: Mapping[str, object],
    defaults: FormDefaults,
) -> LoanAssumptions:
    down_payment_unit = _parse_enum(
        data.get("down_payment_unit"),
        DownPaymentUnit,
        DownPaymentUnit.DOLLARS,
        "Down payment unit must be 'dollars' or 'percent'.",
    )
    loan_type = _parse_enum(
        data.get("loan_type"),
        LoanType,
        LoanType.CONVENTIONAL,
        "Loan type must be 'conventional' or 'va'.",
    )
    down_payment_default = (
        defaults.down_payment_percent
        if down_payment_unit is DownPaymentUnit.PERCENT
        else defaults.down_payment
    )
    pmi = (
        _parse_number(data.get("pmi"), defaults.pmi, "Private Mortgage Insurance")
        if loan_type.allows_pmi
        else 0.0
    )
    return LoanAssumptions(
        down_payment=_parse_number(
            data.get("down_payment"), down_payment_default, "Down Payment"
        ),
        interest_rate=_parse_number(
            data.get("interest_rate"), defaults.interest_rate, "Interest Rate"
        ),
        loan_term=float(_parse_loan_term(data.get("loan_term"))),
        hoa_monthly=_parse_number(
            data.get("hoa_monthly"), defaults.hoa_monthly, "Expected HOA"
        ),
        property_tax=_parse_number(
            data.get("property_tax"), defaults.property_tax, "Property Tax Rate"
        ),
        house_insurance=_parse_number(
            data.get("house_insurance"),
            defaults.house_insurance,
            "Homeowner's Insurance",
        ),
        pmi=pmi,
        down_payment_unit=down_payment_unit,
        loan_type=loan_type,
    )


def _run_calculation(
    mode: CalculatorMode,
    data: Mapping[str, object],
    assumptions: LoanAssumptions,
    defaults: FormDefaults,
) -> MortgageResult:
    try:
        if mode is CalculatorMode.PAYMENT:
            home_price = _parse_number(
                data.get("home_price"), defaults.home_price, "Home Price"
            )
            return calculate_monthly_payment(home_price, assumptions)

        monthly_payment = _parse_number(
            data.get("monthly_payment"),
            defaults.monthly_payment,
            "Desired Monthly Payment",
        )
        return calculate_affordability(monthly_payment, assumptions)
    except ValidationError:
        raise
    except ValueError as exc:
        raise ValidationError(str(exc)) from exc


def _compute_down_payment_percent(
    assumptions: LoanAssumptions,
    home_price: int,
) -> int | float | None:
    if home_price == 0:
        return None
    if assumptions.down_payment_unit is DownPaymentUnit.PERCENT:
        pct = assumptions.down_payment
        return int(pct) if pct.is_integer() else pct
    if assumptions.down_payment >= home_price:
        return 100
    return min(100, round(assumptions.down_payment / home_price * 100))


def _evaluate_pmi_warning(
    loan_type: LoanType,
    down_payment_percent: int | float | None,
    pmi: float,
    result: MortgageResult,
) -> str | None:
    if (
        not loan_type.allows_pmi
        or result.home_price <= 0
        or result.total_loan_principal <= 0
        or down_payment_percent is None
        or down_payment_percent >= RECOMMENDED_DOWN_PAYMENT_PERCENT
        or pmi > 0
    ):
        return None
    return PMI_WARNING_MESSAGE


def calculate_payload(
    data: Mapping[str, object],
    defaults: FormDefaults = FormDefaults(),
) -> CalculationPayload:
    """Validate untrusted calculation inputs and return a serialized result."""
    mode = _parse_enum(
        data.get("mode"),
        CalculatorMode,
        CalculatorMode.AFFORDABILITY,
        "Mode must be 'affordability' or 'payment'.",
    )
    assumptions = _parse_assumptions(data, defaults)
    result = _run_calculation(mode, data, assumptions, defaults)
    down_payment_percent = _compute_down_payment_percent(assumptions, result.home_price)
    pmi_warning = _evaluate_pmi_warning(
        loan_type=assumptions.loan_type,
        down_payment_percent=down_payment_percent,
        pmi=assumptions.pmi,
        result=result,
    )
    return CalculationPayload(
        mode=mode,
        home_price=result.home_price,
        monthly_payment=result.monthly_payment,
        monthly_breakdown=result.monthly_breakdown,
        total_loan_cost=result.total_loan_cost,
        total_principal=result.total_loan_principal,
        total_interest=result.total_loan_interest,
        down_payment_percent=down_payment_percent,
        pmi_warning=pmi_warning,
        down_payment_unit=assumptions.down_payment_unit,
        down_payment_amount=result.down_payment_amount,
        loan_type=assumptions.loan_type,
    )


def load_guide(guide_path: Path = DEFAULT_GUIDE_PATH) -> str:
    """Load the Markdown user guide, returning a fallback notice if missing."""
    try:
        return guide_path.read_text(encoding="utf-8")
    except FileNotFoundError:
        return MISSING_GUIDE_MESSAGE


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
        return self._json_response(HTTPStatus.NOT_FOUND, {"error": "Not found."})

    def _handle_index(self, method: str) -> HttpResponse:
        if method != "GET":
            return self._method_not_allowed()
        return HttpResponse(
            status=HTTPStatus.OK,
            content_type="text/html; charset=utf-8",
            body=self.render_page().encode("utf-8"),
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
        guide_html = render_markdown(load_guide(self.guide_path))
        term_options = "\n".join(
            f'<option value="{term}">{term}</option>' for term in ALLOWED_LOAN_TERMS
        )
        return _build_html_document(
            title=APP_TITLE,
            defaults=self.defaults,
            term_options=term_options,
            guide_html=guide_html,
        )

    @staticmethod
    def _json_response(
        status: int,
        payload: dict[str, object],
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

        def log_message(self, format: str, *args: object) -> None:
            del format, args

    return RequestHandler


def create_server(
    host: str = DEFAULT_HOST,
    port: int = DEFAULT_PORT,
    app: AffordableWebApp | None = None,
) -> ThreadingHTTPServer:
    """Create an HTTP server bound to host and port."""
    web_app = app or AffordableWebApp()
    return ThreadingHTTPServer((host, port), _make_handler(web_app))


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
      flex-direction: column;
      align-items: center;
      gap: 4px;
      margin-bottom: 12px;
      text-align: center;
    }}
    .max-price-group {{
      display: flex;
      flex-wrap: wrap;
      align-items: baseline;
      justify-content: center;
      gap: 6px 12px;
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
      font-size: 0.92rem;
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
      display: grid;
      grid-template-columns: repeat(2, minmax(0, 1fr));
      width: 100%;
      max-width: 440px;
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
      padding: 7px 14px;
      font-size: 0.92rem;
      font-weight: 600;
      text-align: center;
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
      grid-template-columns: minmax(150px, 212px) minmax(176px, 208px) 68px;
      align-items: center;
      justify-content: center;
      gap: 14px;
    }}
    .form-grid label,
    .form-grid .form-label {{
      grid-column: 1;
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
    .form-grid select {{
      text-align-last: right;
    }}
    .form-grid input:focus,
    .form-grid select:focus {{
      outline: 2px solid rgba(177, 65, 56, 0.25);
      border-color: var(--accent);
    }}
    .form-grid input:disabled {{
      background: #f4f4ef;
      color: var(--muted);
      cursor: not-allowed;
    }}
    .field-disabled {{
      color: var(--muted);
    }}
    .unit {{
      color: var(--muted);
      font-size: 0.92rem;
    }}
    #pmiUnit {{
      white-space: nowrap;
    }}
    .unit-toggle {{
      display: grid;
      grid-template-columns: repeat(2, minmax(0, 1fr));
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
    .loan-type-option {{
      padding: 0 8px;
      font-size: 0.86rem;
      white-space: nowrap;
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
      max-width: 516px;
      margin: 24px auto 20px;
    }}
    .actions {{
      display: grid;
      grid-template-columns: repeat(2, 136px);
      justify-content: center;
      gap: 14px;
    }}
    .btn {{
      width: 100%;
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
      max-width: 516px;
      margin: 0 auto 18px;
      padding: 10px 14px;
      border-radius: 6px;
      background: #fef2f2;
      border: 1px solid #fecaca;
      color: #991b1b;
      font-size: 0.92rem;
    }}
    .notice-banner {{
      display: flex;
      align-items: center;
      justify-content: space-between;
      gap: 10px 14px;
      flex-wrap: wrap;
      max-width: 516px;
      margin: 0 auto 18px;
      padding: 10px 12px 10px 14px;
      border-radius: 6px;
      background: #fffbeb;
      border: 1px solid #f5d08a;
      border-left: 3px solid #b45309;
      color: #78350f;
      font-size: 0.9rem;
    }}
    .notice-body {{
      flex: 1 1 240px;
      min-width: 0;
    }}
    .notice-title {{
      color: #92400e;
    }}
    .notice-actions {{
      display: flex;
      align-items: center;
      gap: 8px;
      flex-shrink: 0;
    }}
    .notice-action {{
      padding: 5px 10px;
      border-radius: 5px;
      border: 1px solid #d97706;
      background: #ffffff;
      color: #92400e;
      font-size: 0.84rem;
      font-weight: 600;
      cursor: pointer;
      white-space: nowrap;
    }}
    .notice-action:hover {{
      background: #fef3c7;
    }}
    .notice-dismiss {{
      min-width: 28px;
      height: 28px;
      padding: 0;
      border: none;
      border-radius: 4px;
      background: transparent;
      color: #78350f;
      font-size: 1.1rem;
      line-height: 1;
      cursor: pointer;
    }}
    .notice-dismiss:hover {{
      background: rgba(180, 83, 9, 0.12);
    }}
    .notice-action:focus-visible,
    .notice-dismiss:focus-visible {{
      outline: 2px solid var(--accent);
      outline-offset: 2px;
    }}
    .sr-only {{
      position: absolute;
      width: 1px;
      height: 1px;
      padding: 0;
      margin: -1px;
      overflow: hidden;
      clip: rect(0, 0, 0, 0);
      white-space: nowrap;
      border: 0;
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
      .mode-toggle {{ max-width: 380px; }}
      .form-grid {{ grid-template-columns: 1fr 124px 68px; gap: 12px 10px; }}
      .loan-type-toggle {{ grid-column: 2 / -1; }}
      .form-grid label,
      .form-grid .form-label {{ text-align: left; font-size: 0.92rem; }}
      .actions {{ grid-template-columns: repeat(2, minmax(0, 136px)); }}
    }}
    @media (max-width: 440px) {{
      .mode-tab {{
        padding: 8px 10px;
        font-size: 0.84rem;
        white-space: normal;
      }}
      .loan-type-toggle {{
        display: inline-flex;
      }}
      .loan-type-option {{
        flex: 1 0 auto;
        padding: 0 8px;
        font-size: 0.84rem;
      }}
      .form-grid {{ grid-template-columns: 1fr 104px 64px; }}
    }}
  </style>
</head>
<body>
  <div class="shell">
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
            <div id="pmiNotice" class="notice-banner hidden" role="region"
                 aria-label="PMI notice">
              <div class="notice-body">
                <strong class="notice-title">PMI Notice:</strong>
                <span id="pmiNoticeMessage"></span>
              </div>
              <div class="notice-actions">
                <button id="pmiNoticeUseVaBtn" type="button"
                        class="notice-action">Use VA Loan</button>
                <button id="pmiNoticeDismissBtn" type="button" class="notice-dismiss"
                        aria-label="Dismiss PMI notice">&times;</button>
              </div>
            </div>
            <div id="pmiNoticeAnnouncer" class="sr-only" role="status"
                 aria-live="polite" aria-atomic="true"></div>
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

              <span id="loanTypeLabel" class="form-label">Loan Type:</span>
              <div id="loanTypeSwitch" class="unit-toggle loan-type-toggle" role="radiogroup"
                   aria-labelledby="loanTypeLabel">
                <button id="loanTypeConventionalBtn" type="button" role="radio"
                        class="unit-option loan-type-option active" data-loan-type="conventional"
                        aria-checked="true" tabindex="0">Conventional</button>
                <button id="loanTypeVaBtn" type="button" role="radio"
                        class="unit-option loan-type-option" data-loan-type="va"
                        aria-checked="false" tabindex="-1">VA</button>
              </div>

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

              <label id="pmiLabel" for="pmi">Private Mortgage Insurance:</label>
              <input id="pmi" name="pmi" type="text" inputmode="decimal"
                     maxlength="6" placeholder="{pmi_placeholder}" autocomplete="off">
              <span id="pmiUnit" class="unit">%</span>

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

  <script>
    const form = document.getElementById("calculatorForm");
    const formFields = document.getElementById("calculatorFormFields");
    const errorBanner = document.getElementById("errorBanner");
    const pmiNotice = document.getElementById("pmiNotice");
    const pmiNoticeMessage = document.getElementById("pmiNoticeMessage");
    const pmiNoticeAnnouncer = document.getElementById("pmiNoticeAnnouncer");
    const pmiNoticeUseVaBtn = document.getElementById("pmiNoticeUseVaBtn");
    const pmiNoticeDismissBtn = document.getElementById("pmiNoticeDismissBtn");
    const calculatorPage = document.getElementById("calculatorPage");
    const guidePage = document.getElementById("guidePage");
    const calculatorNavButton = document.getElementById("calculatorNavButton");
    const guideNavButton = document.getElementById("guideNavButton");
    const resetButton = document.getElementById("resetButton");
    const heroLabel = document.getElementById("heroLabel");
    const heroValue = document.getElementById("heroValue");
    const monthlyBreakdown = document.getElementById("monthlyBreakdown");
    const modeSwitch = document.getElementById("modeSwitch");
    const modeTabs = Array.from(modeSwitch.querySelectorAll('[role="tab"]'));
    const monthlyPaymentInput = document.getElementById("monthlyPayment");
    const homePriceInput = document.getElementById("homePrice");
    const loanTypeSwitch = document.getElementById("loanTypeSwitch");
    const loanTypeRadios = Array.from(loanTypeSwitch.querySelectorAll('[role="radio"]'));
    const downPaymentInput = document.getElementById("downPayment");
    const downPaymentUnitSwitch = document.getElementById("downPaymentUnitSwitch");
    const downPaymentUnitRadios = Array.from(
      downPaymentUnitSwitch.querySelectorAll('[role="radio"]')
    );
    const loanTermSelect = document.getElementById("loanTerm");
    const pmiLabel = document.getElementById("pmiLabel");
    const pmiInput = document.getElementById("pmi");
    const pmiUnit = document.getElementById("pmiUnit");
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
    const DEFAULT_PMI_PLACEHOLDER = "{pmi_placeholder}";
    const DOWN_PAYMENT_PLACEHOLDERS = {{
      dollars: "{down_payment_placeholder}",
      percent: "{down_payment_percent_placeholder}",
    }};
    let activeMode = "affordability";
    let activeDownPaymentUnit = "dollars";
    let activeLoanType = "conventional";
    const downPaymentDrafts = {{ dollars: "", percent: "" }};
    let conventionalPmiDraft = "";
    let pmiNoticeDismissed = false;

    function formatCurrency(value) {{
      return "$" + Number(value).toLocaleString("en-US");
    }}

    function formatHeroValue(mode, amount) {{
      return mode === "payment"
        ? formatCurrency(amount) + "/mo"
        : formatCurrency(amount);
    }}

    function showPmiNotice(message) {{
      if (!message) {{
        pmiNoticeMessage.textContent = "";
        pmiNoticeAnnouncer.textContent = "";
        pmiNotice.classList.add("hidden");
        return;
      }}
      if (
        !pmiNotice.classList.contains("hidden") &&
        pmiNoticeMessage.textContent === message
      ) {{
        return;
      }}
      pmiNoticeMessage.textContent = message;
      pmiNotice.classList.remove("hidden");
      pmiNoticeAnnouncer.textContent = message;
    }}

    function showError(message) {{
      if (!message) {{
        errorBanner.textContent = "";
        errorBanner.classList.add("hidden");
        return;
      }}
      showPmiNotice("");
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
      showPmiNotice("");
      pmiNoticeDismissed = false;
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

    function applyLoanTypeUi(loanType) {{
      activeLoanType = loanType === "va" ? "va" : "conventional";
      const isVa = activeLoanType === "va";
      loanTypeRadios.forEach((radio) => {{
        const selected = radio.dataset.loanType === activeLoanType;
        radio.classList.toggle("active", selected);
        radio.setAttribute("aria-checked", selected ? "true" : "false");
        radio.tabIndex = selected ? 0 : -1;
      }});
      pmiInput.disabled = isVa;
      pmiInput.placeholder = isVa ? "N/A" : DEFAULT_PMI_PLACEHOLDER;
      pmiUnit.textContent = isVa ? "No PMI" : "%";
      pmiLabel.classList.toggle("field-disabled", isVa);
      pmiUnit.classList.toggle("field-disabled", isVa);
    }}

    function syncLoanTypeUi(loanType) {{
      const normalized = loanType === "va" ? "va" : "conventional";
      if (normalized === activeLoanType) {{
        return;
      }}
      if (normalized === "va") {{
        conventionalPmiDraft = pmiInput.value;
        pmiInput.value = "";
        pmiInput.dataset.lastValid = "";
        applyLoanTypeUi("va");
      }} else {{
        applyLoanTypeUi("conventional");
        pmiInput.value = conventionalPmiDraft;
        pmiInput.dataset.lastValid = conventionalPmiDraft;
      }}
    }}

    function switchLoanType(loanType, shouldFocus) {{
      if (loanType !== "conventional" && loanType !== "va") {{
        return;
      }}
      if (loanType === activeLoanType) {{
        return;
      }}
      syncLoanTypeUi(loanType);
      showError("");
      showPmiNotice("");
      pmiNoticeDismissed = false;
      if (shouldFocus) {{
        const targetRadio = loanTypeRadios.find(
          (radio) => radio.dataset.loanType === activeLoanType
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
      if (
        (state.loan_type === "conventional" || state.loan_type === "va") &&
        state.loan_type !== activeLoanType
      ) {{
        syncLoanTypeUi(state.loan_type);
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
        if (!pmiNoticeDismissed) {{
          showPmiNotice(state.pmi_warning);
        }}
      }} else {{
        pmiNoticeDismissed = false;
        showPmiNotice("");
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

    loanTypeRadios.forEach((radio) => {{
      radio.addEventListener("click", () => switchLoanType(radio.dataset.loanType, false));
    }});

    loanTypeSwitch.addEventListener("keydown", (event) => {{
      const currentIndex = loanTypeRadios.findIndex(
        (radio) => radio.dataset.loanType === activeLoanType
      );
      let nextIndex = -1;
      if (event.key === "ArrowRight" || event.key === "ArrowDown") {{
        nextIndex = (currentIndex + 1) % loanTypeRadios.length;
      }} else if (event.key === "ArrowLeft" || event.key === "ArrowUp") {{
        nextIndex =
          (currentIndex - 1 + loanTypeRadios.length) % loanTypeRadios.length;
      }} else if (event.key === "Home") {{
        nextIndex = 0;
      }} else if (event.key === "End") {{
        nextIndex = loanTypeRadios.length - 1;
      }}
      if (nextIndex !== -1) {{
        event.preventDefault();
        switchLoanType(loanTypeRadios[nextIndex].dataset.loanType, true);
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

    pmiNoticeUseVaBtn.addEventListener("click", () => {{
      switchLoanType("va", true);
    }});

    pmiNoticeDismissBtn.addEventListener("click", () => {{
      const hadFocus = pmiNotice.contains(document.activeElement);
      pmiNoticeDismissed = true;
      showPmiNotice("");
      if (hadFocus) {{
        const targetInput =
          activeMode === "payment" ? homePriceInput : monthlyPaymentInput;
        targetInput.focus();
      }}
    }});

    form.addEventListener("submit", async (event) => {{
      event.preventDefault();
      showError("");
      const payload = Object.fromEntries(new FormData(form).entries());
      payload.mode = activeMode;
      payload.down_payment_unit = activeDownPaymentUnit;
      payload.loan_type = activeLoanType;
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
        showError("Unable to reach the Affordable server.");
      }}
    }});

    resetButton.addEventListener("click", () => {{
      showError("");
      showPmiNotice("");
      pmiNoticeDismissed = false;
      form.reset();
      loanTermSelect.value = DEFAULT_LOAN_TERM;
      downPaymentDrafts.dollars = "";
      downPaymentDrafts.percent = "";
      conventionalPmiDraft = "";
      numericInputs.forEach((input) => {{
        input.value = "";
        input.dataset.lastValid = "";
      }});
      applyModeUi(activeMode);
      applyDownPaymentUnitUi(activeDownPaymentUnit);
      applyLoanTypeUi(activeLoanType);
      clearSummary();
    }});
  </script>
</body>
</html>
"""
