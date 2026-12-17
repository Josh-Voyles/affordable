"""Standard-library web application for Affordable."""

from __future__ import annotations

from dataclasses import dataclass, field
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
    AmortizationSchedule,
    CalculatorMode,
    DownPaymentUnit,
    LoanAssumptions,
    LoanType,
    MonthlyBreakdownShares,
    MortgageResult,
    RoundedMonthlyBreakdown,
    calculate_affordability,
    calculate_amortization_schedule,
    calculate_monthly_breakdown_shares,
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
    down_payment: float = 0.0
    interest_rate: float = 6.125
    loan_term: int = 30
    hoa_monthly: float = 350.0
    property_tax: float = 0.74
    pmi: float = 0.0
    house_insurance: float = 0.74
    home_price: float = 425000.0
    down_payment_percent: float = 0.0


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
    monthly_breakdown_shares: MonthlyBreakdownShares = field(
        default_factory=MonthlyBreakdownShares
    )
    amortization: AmortizationSchedule | None = None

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
            "monthly_breakdown_shares": self.monthly_breakdown_shares.to_dict(),
            "total_loan_cost": self.total_loan_cost,
            "total_principal": self.total_principal,
            "total_interest": self.total_interest,
            "down_payment_percent": self.down_payment_percent,
            "down_payment_label": self.down_payment_label,
            "pmi_warning": self.pmi_warning,
            "down_payment_unit": self.down_payment_unit.value,
            "down_payment_amount": self.down_payment_amount,
            "loan_type": self.loan_type.value,
            "amortization": self.amortization.to_dict() if self.amortization else None,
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
    extra_monthly_principal = _parse_number(
        data.get("extra_monthly_principal"),
        0.0,
        "Extra Monthly Principal",
    )
    result = _run_calculation(mode, data, assumptions, defaults)
    try:
        amortization = calculate_amortization_schedule(
            result,
            assumptions,
            extra_monthly_principal=extra_monthly_principal,
        )
    except ValueError as exc:
        raise ValidationError(str(exc)) from exc
    monthly_breakdown_shares = calculate_monthly_breakdown_shares(
        result.monthly_breakdown
    )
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
        monthly_breakdown_shares=monthly_breakdown_shares,
        total_loan_cost=result.total_loan_cost,
        total_principal=result.total_loan_principal,
        total_interest=result.total_loan_interest,
        down_payment_percent=down_payment_percent,
        pmi_warning=pmi_warning,
        down_payment_unit=assumptions.down_payment_unit,
        down_payment_amount=result.down_payment_amount,
        loan_type=assumptions.loan_type,
        amortization=amortization,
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
      --teal: #0f766e;
      --amber: #b45309;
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
      max-width: 540px;
      margin: 0 auto 14px;
      text-align: center;
      font-variant-numeric: tabular-nums;
    }}
    .breakdown-context {{
      font-size: 0.84rem;
      color: var(--muted);
      margin-bottom: 6px;
    }}
    .stacked-bar {{
      display: flex;
      gap: 2px;
      width: 100%;
      height: 10px;
      border-radius: 999px;
      overflow: hidden;
      background: #ecece6;
    }}
    .stacked-bar-slim {{
      max-width: 440px;
      height: 6px;
      margin: 0 auto 6px;
    }}
    .stacked-segment {{
      min-width: 3px;
      height: 100%;
    }}
    .breakdown-legend {{
      list-style: none;
      display: flex;
      flex-wrap: wrap;
      justify-content: center;
      gap: 6px 14px;
      margin: 8px 0 0;
      padding: 0;
      font-size: 0.84rem;
      color: var(--text);
    }}
    .breakdown-legend li {{
      display: inline-flex;
      align-items: center;
      gap: 5px;
      white-space: nowrap;
    }}
    .swatch {{
      display: inline-block;
      width: 9px;
      height: 9px;
      border-radius: 2px;
      flex-shrink: 0;
    }}
    .swatch-line {{
      display: inline-block;
      width: 16px;
      height: 0;
      border-top: 2.5px solid var(--text);
      flex-shrink: 0;
    }}
    .swatch-dashed {{
      border-top-style: dashed;
      border-top-color: var(--blue);
    }}
    .summary-metrics {{
      display: grid;
      grid-template-columns: repeat(3, minmax(120px, 200px));
      justify-content: center;
      gap: 12px 24px;
      text-align: center;
    }}
    .loan-split {{
      max-width: 440px;
      margin: 12px auto 0;
      text-align: center;
    }}
    .loan-split-caption {{
      font-size: 0.82rem;
      color: var(--muted);
      font-variant-numeric: tabular-nums;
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
    .results-card {{
      background: var(--surface-bg);
      border: 1px solid var(--border);
      border-radius: 10px;
      padding: 24px 28px;
      margin-top: 20px;
    }}
    .results-header {{
      display: flex;
      flex-direction: column;
      gap: 4px;
      margin-bottom: 14px;
    }}
    .results-title {{
      margin: 0;
      font-size: 1.1rem;
      font-weight: 700;
      color: var(--text);
    }}
    .results-subtitle {{
      font-size: 0.88rem;
      color: var(--muted);
      font-variant-numeric: tabular-nums;
    }}
    .milestone-banner {{
      margin-bottom: 14px;
      padding: 9px 12px;
      border-radius: 6px;
      background: #f8f7f3;
      border: 1px solid var(--border);
      border-left: 3px solid var(--accent);
      font-size: 0.86rem;
      color: var(--text);
      font-variant-numeric: tabular-nums;
    }}
    .chart-legend {{
      display: flex;
      flex-wrap: wrap;
      gap: 6px 16px;
      margin-bottom: 8px;
      font-size: 0.82rem;
      color: var(--muted);
    }}
    .chart-legend-item {{
      display: inline-flex;
      align-items: center;
      gap: 6px;
    }}
    .chart-readout {{
      padding: 7px 11px;
      margin-bottom: 8px;
      border-radius: 6px;
      background: #f8f7f3;
      border: 1px solid #e6e5de;
      font-size: 0.85rem;
      color: var(--text);
      font-variant-numeric: tabular-nums;
    }}
    .chart-wrap {{
      width: 100%;
      margin-bottom: 16px;
    }}
    .amort-svg {{
      display: block;
      width: 100%;
      height: auto;
      cursor: crosshair;
      border-radius: 6px;
      touch-action: pan-y;
    }}
    .amort-svg:focus-visible {{
      outline: 2px solid var(--accent);
      outline-offset: 2px;
    }}
    .extra-payment-section {{
      border-top: 1px solid var(--border);
      padding-top: 16px;
      margin-top: 4px;
    }}
    .extra-payment-bar {{
      display: flex;
      flex-wrap: wrap;
      align-items: center;
      gap: 10px;
    }}
    .extra-payment-bar label {{
      font-weight: 500;
      font-size: 0.92rem;
    }}
    .extra-input-group {{
      display: inline-flex;
      align-items: center;
      gap: 6px;
    }}
    .extra-payment-bar input {{
      width: 120px;
      height: 34px;
      padding: 5px 10px;
      border: 1px solid #c5c5bc;
      border-radius: 6px;
      font-size: 0.92rem;
      text-align: right;
      background: #fff;
      color: var(--text);
      font-variant-numeric: tabular-nums;
    }}
    .extra-payment-bar input:focus {{
      outline: 2px solid rgba(177, 65, 56, 0.25);
      border-color: var(--accent);
    }}
    .btn-compact {{
      width: auto;
      height: 34px;
      padding: 0 14px;
      font-size: 0.88rem;
    }}
    .extra-error {{
      margin: 10px 0 0;
      max-width: none;
    }}
    .savings-grid {{
      display: grid;
      grid-template-columns: repeat(3, minmax(0, 1fr));
      gap: 10px;
      margin-top: 14px;
      padding: 12px 14px;
      border-radius: 8px;
      background: #f8f7f3;
      border: 1px solid #e6e5de;
      text-align: center;
    }}
    .savings-label {{
      font-size: 0.8rem;
      font-weight: 600;
      color: var(--muted);
    }}
    .savings-value {{
      font-size: 1.05rem;
      font-weight: 700;
      font-variant-numeric: tabular-nums;
      margin-top: 2px;
    }}
    .savings-sub {{
      font-size: 0.78rem;
      color: var(--muted);
      font-variant-numeric: tabular-nums;
      margin-top: 1px;
    }}
    .savings-green {{ color: var(--green); }}
    .savings-blue {{ color: var(--blue); }}
    .schedule-details {{
      border-top: 1px solid var(--border);
      margin-top: 16px;
      padding-top: 14px;
    }}
    .schedule-summary {{
      display: flex;
      align-items: center;
      justify-content: space-between;
      gap: 10px;
      cursor: pointer;
      font-weight: 600;
      font-size: 0.94rem;
      color: var(--text);
      list-style: none;
      padding: 2px 0;
    }}
    .schedule-summary::-webkit-details-marker {{
      display: none;
    }}
    .schedule-summary::before {{
      content: "\\25B8";
      display: inline-block;
      margin-right: 6px;
      color: var(--accent);
      transition: transform 0.15s ease;
    }}
    .schedule-details[open] .schedule-summary::before {{
      transform: rotate(90deg);
    }}
    .schedule-summary:focus-visible {{
      outline: 2px solid var(--accent);
      outline-offset: 3px;
      border-radius: 4px;
    }}
    .schedule-summary-left {{
      display: inline-flex;
      align-items: center;
    }}
    .schedule-meta {{
      font-weight: 400;
      font-size: 0.84rem;
      color: var(--muted);
      font-variant-numeric: tabular-nums;
    }}
    .schedule-body {{
      margin-top: 12px;
    }}
    .schedule-controls {{
      display: flex;
      flex-wrap: wrap;
      align-items: center;
      justify-content: space-between;
      gap: 10px;
      margin-bottom: 10px;
    }}
    .schedule-toggle {{
      width: 176px;
      height: 32px;
    }}
    .schedule-table-wrap {{
      max-height: 340px;
      overflow: auto;
      border: 1px solid var(--border);
      border-radius: 6px;
    }}
    .schedule-table {{
      width: 100%;
      border-collapse: collapse;
      font-size: 0.86rem;
      font-variant-numeric: tabular-nums;
    }}
    .schedule-table thead th {{
      position: sticky;
      top: 0;
      background: #f4f4ef;
      color: var(--text);
      font-weight: 600;
      text-align: right;
      padding: 8px 10px;
      border-bottom: 1px solid var(--border);
      white-space: nowrap;
    }}
    .schedule-table thead th:first-child,
    .schedule-table tbody td:first-child {{
      text-align: left;
    }}
    .schedule-table tbody td {{
      text-align: right;
      padding: 7px 10px;
      border-bottom: 1px solid #efefe9;
      white-space: nowrap;
    }}
    .schedule-table tbody tr:nth-child(even) {{
      background: #fafaf7;
    }}
    .schedule-table tbody tr:last-child td {{
      border-bottom: none;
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
      .results-card {{ padding: 18px 16px; }}
      .guide-card {{ padding: 20px 18px; }}
      .savings-grid {{ grid-template-columns: 1fr; text-align: left; gap: 8px; }}
      .schedule-summary {{ flex-direction: column; align-items: flex-start; gap: 2px; }}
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
      .breakdown-legend {{ gap: 4px 10px; font-size: 0.8rem; }}
      .schedule-table {{ font-size: 0.79rem; }}
      .schedule-table thead th,
      .schedule-table tbody td {{ padding: 6px 7px; }}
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
        <div id="monthlyBreakdown" class="monthly-breakdown hidden">
          <div id="monthlyBreakdownContext" class="breakdown-context"></div>
          <div id="monthlyBreakdownBar" class="stacked-bar" aria-hidden="true"></div>
          <ul id="monthlyBreakdownLegend" class="breakdown-legend"></ul>
        </div>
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
        <div id="loanSplitWrap" class="loan-split hidden">
          <div id="loanSplitBar" class="stacked-bar stacked-bar-slim" aria-hidden="true"></div>
          <div id="loanSplitCaption" class="loan-split-caption"></div>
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

          <section id="amortizationCard" class="results-card hidden"
                   aria-labelledby="amortizationHeading">
            <div class="results-header">
              <h2 id="amortizationHeading" class="results-title">Loan Amortization</h2>
              <div id="amortizationSubtitle" class="results-subtitle"></div>
            </div>
            <div id="pmiDropoffBanner" class="milestone-banner hidden"></div>
            <div class="chart-legend" aria-hidden="true">
              <span class="chart-legend-item">
                <span class="swatch-line" style="border-top-color: #1f2428;"></span>Remaining Balance
              </span>
              <span class="chart-legend-item">
                <span class="swatch-line" style="border-top-color: #1f7a3e;"></span>Cumulative Principal
              </span>
              <span class="chart-legend-item">
                <span class="swatch-line" style="border-top-color: #d92d20;"></span>Cumulative Interest
              </span>
              <span id="accelLegendItem" class="chart-legend-item hidden">
                <span class="swatch-line swatch-dashed"></span>With Extra Principal
              </span>
            </div>
            <div id="amortReadout" class="chart-readout"></div>
            <div class="chart-wrap">
              <svg id="amortizationChart" class="amort-svg" viewBox="0 0 640 230"
                   role="img" tabindex="0"
                   aria-labelledby="amortChartTitle amortChartDesc">
                <title id="amortChartTitle">Loan amortization over time</title>
                <desc id="amortChartDesc"></desc>
                <g id="amortChartBody"></g>
              </svg>
            </div>

            <div class="extra-payment-section">
              <form id="extraPaymentForm" class="extra-payment-bar" novalidate>
                <label for="extraMonthlyPrincipal">Extra Monthly Principal:</label>
                <div class="extra-input-group">
                  <input id="extraMonthlyPrincipal" name="extra_monthly_principal"
                         type="text" inputmode="decimal" placeholder="0" autocomplete="off">
                  <span class="unit">$/mo</span>
                </div>
                <button id="applyExtraButton" type="submit"
                        class="btn btn-compact btn-primary">Apply</button>
                <button id="clearExtraButton" type="button"
                        class="btn btn-compact hidden">Clear</button>
              </form>
              <div id="extraPaymentError" class="error-banner extra-error hidden" role="alert"></div>
              <div id="extraSavingsSummary" class="savings-grid hidden">
                <div>
                  <div class="savings-label">Interest Saved</div>
                  <div id="extraInterestSaved" class="savings-value savings-green">$0</div>
                  <div id="extraTotalInterestNote" class="savings-sub"></div>
                </div>
                <div>
                  <div class="savings-label">Time Saved</div>
                  <div id="extraTimeSaved" class="savings-value savings-blue">-</div>
                  <div id="extraPayoffNote" class="savings-sub"></div>
                </div>
                <div>
                  <div class="savings-label">Monthly Outflow</div>
                  <div id="extraMonthlyOutflow" class="savings-value">$0/mo</div>
                  <div id="extraOutflowNote" class="savings-sub"></div>
                </div>
              </div>
              <div id="amortStatusAnnouncer" class="sr-only" role="status"
                   aria-live="polite" aria-atomic="true"></div>
            </div>

            <details id="scheduleDetails" class="schedule-details">
              <summary class="schedule-summary">
                <span class="schedule-summary-left">Amortization Schedule</span>
                <span id="scheduleMeta" class="schedule-meta"></span>
              </summary>
              <div class="schedule-body">
                <div class="schedule-controls">
                  <div id="scheduleGranularitySwitch" class="unit-toggle schedule-toggle"
                       role="radiogroup" aria-label="Schedule interval">
                    <button type="button" role="radio" class="unit-option active"
                            data-granularity="yearly" aria-checked="true" tabindex="0">Yearly</button>
                    <button type="button" role="radio" class="unit-option"
                            data-granularity="monthly" aria-checked="false" tabindex="-1">Monthly</button>
                  </div>
                  <div id="scheduleSeriesSwitch" class="unit-toggle schedule-toggle hidden"
                       role="radiogroup" aria-label="Schedule series">
                    <button type="button" role="radio" class="unit-option active"
                            data-series="accelerated" aria-checked="true" tabindex="0">With Extra</button>
                    <button type="button" role="radio" class="unit-option"
                            data-series="baseline" aria-checked="false" tabindex="-1">Baseline</button>
                  </div>
                </div>
                <div class="schedule-table-wrap">
                  <table class="schedule-table">
                    <caption id="scheduleCaption" class="sr-only">Yearly amortization schedule</caption>
                    <thead>
                      <tr>
                        <th id="schedulePeriodHeader" scope="col">Year</th>
                        <th scope="col">Principal</th>
                        <th scope="col">Interest</th>
                        <th scope="col">Ending Balance</th>
                        <th scope="col">Equity</th>
                      </tr>
                    </thead>
                    <tbody id="scheduleTableBody"></tbody>
                  </table>
                </div>
              </div>
            </details>
          </section>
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
    const monthlyBreakdownContext = document.getElementById("monthlyBreakdownContext");
    const monthlyBreakdownBar = document.getElementById("monthlyBreakdownBar");
    const monthlyBreakdownLegend = document.getElementById("monthlyBreakdownLegend");
    const loanSplitWrap = document.getElementById("loanSplitWrap");
    const loanSplitBar = document.getElementById("loanSplitBar");
    const loanSplitCaption = document.getElementById("loanSplitCaption");
    const amortizationCard = document.getElementById("amortizationCard");
    const amortizationSubtitle = document.getElementById("amortizationSubtitle");
    const pmiDropoffBanner = document.getElementById("pmiDropoffBanner");
    const accelLegendItem = document.getElementById("accelLegendItem");
    const amortReadout = document.getElementById("amortReadout");
    const amortizationChart = document.getElementById("amortizationChart");
    const amortChartDesc = document.getElementById("amortChartDesc");
    const amortChartBody = document.getElementById("amortChartBody");
    const extraPaymentForm = document.getElementById("extraPaymentForm");
    const extraMonthlyPrincipalInput = document.getElementById("extraMonthlyPrincipal");
    const clearExtraButton = document.getElementById("clearExtraButton");
    const extraPaymentError = document.getElementById("extraPaymentError");
    const extraSavingsSummary = document.getElementById("extraSavingsSummary");
    const extraInterestSaved = document.getElementById("extraInterestSaved");
    const extraTotalInterestNote = document.getElementById("extraTotalInterestNote");
    const extraTimeSaved = document.getElementById("extraTimeSaved");
    const extraPayoffNote = document.getElementById("extraPayoffNote");
    const extraMonthlyOutflow = document.getElementById("extraMonthlyOutflow");
    const extraOutflowNote = document.getElementById("extraOutflowNote");
    const amortStatusAnnouncer = document.getElementById("amortStatusAnnouncer");
    const scheduleDetails = document.getElementById("scheduleDetails");
    const scheduleMeta = document.getElementById("scheduleMeta");
    const scheduleGranularitySwitch = document.getElementById("scheduleGranularitySwitch");
    const scheduleGranularityRadios = Array.from(
      scheduleGranularitySwitch.querySelectorAll('[role="radio"]')
    );
    const scheduleSeriesSwitch = document.getElementById("scheduleSeriesSwitch");
    const scheduleSeriesRadios = Array.from(
      scheduleSeriesSwitch.querySelectorAll('[role="radio"]')
    );
    const scheduleCaption = document.getElementById("scheduleCaption");
    const schedulePeriodHeader = document.getElementById("schedulePeriodHeader");
    const scheduleTableBody = document.getElementById("scheduleTableBody");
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

    const numericInputs = [
      ...Array.from(form.querySelectorAll('input[type="text"]')),
      extraMonthlyPrincipalInput,
    ];
    const validPartialNumber = /^\\d*(\\.\\d*)?$/;
    const SVG_NS = "http://www.w3.org/2000/svg";
    const CHART_BOX = {{ width: 640, height: 230, left: 62, right: 18, top: 16, bottom: 32 }};
    const BREAKDOWN_PARTS = [
      ["principal_and_interest", "P&I", "#1c71d8"],
      ["property_tax", "Tax", "#1f7a3e"],
      ["house_insurance", "Insurance", "#0f766e"],
      ["hoa", "HOA", "#b45309"],
      ["pmi", "PMI", "#b14138"],
    ];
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
    let lastCalculatedPayload = null;
    let latestState = null;
    let activeScheduleGranularity = "yearly";
    let activeScheduleSeries = "accelerated";
    let activeChartYear = null;
    let activeChartLayout = null;

    function formatCurrency(value) {{
      return "$" + Number(value).toLocaleString("en-US");
    }}

    function formatCompactCurrency(value) {{
      const num = Number(value);
      if (num === 0) {{
        return "$0";
      }}
      const scales = [
        [1e12, "T"],
        [1e9, "B"],
        [1e6, "M"],
        [1e3, "k"],
      ];
      for (const [threshold, suffix] of scales) {{
        if (Math.abs(num) >= threshold) {{
          const scaled = (num / threshold).toFixed(1).replace(/\\.0$/, "");
          return `$${{scaled}}${{suffix}}`;
        }}
      }}
      return "$" + Math.round(num).toLocaleString("en-US");
    }}

    function formatDuration(totalMonths) {{
      const months = Math.max(0, Math.round(Number(totalMonths)));
      if (months === 0) {{
        return "0 mos";
      }}
      const yrs = Math.floor(months / 12);
      const rem = months % 12;
      const parts = [];
      if (yrs > 0) {{
        parts.push(yrs === 1 ? "1 yr" : `${{yrs}} yrs`);
      }}
      if (rem > 0) {{
        parts.push(rem === 1 ? "1 mo" : `${{rem}} mos`);
      }}
      return parts.join(" ");
    }}

    function formatMilestoneMonth(month) {{
      return `${{formatDuration(month)}} (Mo ${{month}})`;
    }}

    function formatHeroValue(mode, amount) {{
      return mode === "payment"
        ? formatCurrency(amount) + "/mo"
        : formatCurrency(amount);
    }}

    function showExtraError(message) {{
      if (!message) {{
        extraPaymentError.textContent = "";
        extraPaymentError.classList.add("hidden");
        return;
      }}
      extraPaymentError.textContent = message;
      extraPaymentError.classList.remove("hidden");
    }}

    function createSvgEl(tag, attrs) {{
      const el = document.createElementNS(SVG_NS, tag);
      for (const [key, value] of Object.entries(attrs)) {{
        el.setAttribute(key, String(value));
      }}
      return el;
    }}

    function computeNiceMax(rawMax) {{
      if (rawMax <= 0) {{
        return 100;
      }}
      const rawStep = rawMax / 4;
      const magnitude = Math.pow(10, Math.floor(Math.log10(rawStep)));
      const normalized = rawStep / magnitude;
      let niceNorm = 10;
      if (normalized <= 1) {{
        niceNorm = 1;
      }} else if (normalized <= 1.25) {{
        niceNorm = 1.25;
      }} else if (normalized <= 1.5) {{
        niceNorm = 1.5;
      }} else if (normalized <= 2) {{
        niceNorm = 2;
      }} else if (normalized <= 2.5) {{
        niceNorm = 2.5;
      }} else if (normalized <= 5) {{
        niceNorm = 5;
      }}
      return niceNorm * magnitude * 4;
    }}

    function renderMonthlyBreakdown(state) {{
      monthlyBreakdownBar.replaceChildren();
      monthlyBreakdownLegend.replaceChildren();
      const total = Number(state.monthly_payment);
      const breakdown = state.monthly_breakdown;
      const shares = state.monthly_breakdown_shares || {{}};
      if (!breakdown || total <= 0) {{
        monthlyBreakdownContext.textContent = "";
        monthlyBreakdown.classList.add("hidden");
        return;
      }}

      monthlyBreakdownContext.textContent =
        state.mode === "payment"
          ? `Monthly Breakdown (on ${{formatCurrency(state.home_price)}} home)`
          : `Monthly Breakdown (${{formatCurrency(total)}}/mo)`;

      let rendered = 0;
      for (const [key, label, color] of BREAKDOWN_PARTS) {{
        const amount = Number(breakdown[key] || 0);
        if (amount <= 0) {{
          continue;
        }}
        rendered += 1;
        const segment = document.createElement("span");
        segment.className = "stacked-segment";
        segment.style.flexGrow = String(amount);
        segment.style.background = color;
        monthlyBreakdownBar.appendChild(segment);

        const share = Number(shares[key] ?? Math.round((amount / total) * 100));
        const item = document.createElement("li");
        const swatch = document.createElement("span");
        swatch.className = "swatch";
        swatch.style.background = color;
        swatch.setAttribute("aria-hidden", "true");
        item.appendChild(swatch);
        item.appendChild(
          document.createTextNode(`${{label}} ${{formatCurrency(amount)}} (${{share}}%)`)
        );
        monthlyBreakdownLegend.appendChild(item);
      }}

      monthlyBreakdown.classList.toggle("hidden", rendered === 0);
    }}

    function renderLoanSplit(state) {{
      loanSplitBar.replaceChildren();
      const totalCost = Number(state.total_loan_cost || 0);
      const principal = Number(state.total_principal || 0);
      const interest = Number(state.total_interest || 0);
      if (totalCost <= 0 || principal <= 0) {{
        loanSplitCaption.textContent = "";
        loanSplitWrap.classList.add("hidden");
        return;
      }}

      const principalPct = Math.round((principal / totalCost) * 100);
      const interestPct = 100 - principalPct;
      if (principal > 0) {{
        const pSeg = document.createElement("span");
        pSeg.className = "stacked-segment";
        pSeg.style.flexGrow = String(principal);
        pSeg.style.background = "#1f2428";
        loanSplitBar.appendChild(pSeg);
      }}
      if (interest > 0) {{
        const iSeg = document.createElement("span");
        iSeg.className = "stacked-segment";
        iSeg.style.flexGrow = String(interest);
        iSeg.style.background = "#d92d20";
        loanSplitBar.appendChild(iSeg);
      }}
      loanSplitCaption.textContent =
        `Principal ${{principalPct}}% \\u00b7 Interest ${{interestPct}}%`;
      loanSplitWrap.classList.remove("hidden");
    }}

    function buildChartSeries(state) {{
      const amort = state.amortization;
      const accel = amort.accelerated;
      const points = [
        {{
          year: 0,
          balance: Number(state.total_principal),
          cumPrincipal: 0,
          cumInterest: 0,
          equity: Number(state.down_payment_amount),
          equityPct:
            state.home_price > 0
              ? Number(((state.down_payment_amount / state.home_price) * 100).toFixed(1))
              : 0,
          accelBalance: accel ? Number(state.total_principal) : null,
        }},
      ];
      amort.yearly.forEach((row, idx) => {{
        points.push({{
          year: row.period,
          balance: row.ending_balance,
          cumPrincipal: row.cumulative_principal,
          cumInterest: row.cumulative_interest,
          equity: row.equity,
          equityPct: row.equity_percent,
          accelBalance: accel ? accel.yearly_balances[idx] : null,
        }});
      }});
      return points;
    }}

    function updateChartCursor(yearIndex) {{
      if (!activeChartLayout) {{
        return;
      }}
      const {{ points, xForYear, yForValue, cursorGroup }} = activeChartLayout;
      const clamped = Math.max(0, Math.min(points.length - 1, yearIndex));
      activeChartYear = clamped;
      const pt = points[clamped];
      const x = xForYear(pt.year);

      cursorGroup.replaceChildren();
      cursorGroup.appendChild(
        createSvgEl("line", {{
          x1: x.toFixed(1),
          x2: x.toFixed(1),
          y1: CHART_BOX.top,
          y2: CHART_BOX.height - CHART_BOX.bottom,
          stroke: "#8b9299",
          "stroke-width": 1,
          "stroke-dasharray": "3 3",
        }})
      );
      const markers = [
        [pt.balance, "#1f2428"],
        [pt.cumPrincipal, "#1f7a3e"],
        [pt.cumInterest, "#d92d20"],
      ];
      if (pt.accelBalance !== null) {{
        markers.push([pt.accelBalance, "#1c71d8"]);
      }}
      for (const [val, color] of markers) {{
        cursorGroup.appendChild(
          createSvgEl("circle", {{
            cx: x.toFixed(1),
            cy: yForValue(val).toFixed(1),
            r: 4,
            fill: color,
            stroke: "#ffffff",
            "stroke-width": 1.5,
          }})
        );
      }}

      const parts = [
        `Year ${{pt.year}} of ${{points.length - 1}}`,
        `Balance ${{formatCurrency(pt.balance)}}`,
        `Equity ${{formatCurrency(pt.equity)}} (${{pt.equityPct}}%)`,
        `Cum. Interest ${{formatCurrency(pt.cumInterest)}}`,
      ];
      if (pt.accelBalance !== null) {{
        parts.push(`With Extra Balance ${{formatCurrency(pt.accelBalance)}}`);
      }}
      amortReadout.textContent = parts.join(" \\u00b7 ");
    }}

    function renderAmortizationChart(state) {{
      const amort = state.amortization;
      const accel = amort.accelerated;
      const points = buildChartSeries(state);
      const totalYears = amort.loan_term_years;
      const plotW = CHART_BOX.width - CHART_BOX.left - CHART_BOX.right;
      const plotH = CHART_BOX.height - CHART_BOX.top - CHART_BOX.bottom;
      const rawMax = Math.max(
        Number(state.total_principal || 0),
        Number(state.total_interest || 0),
        1
      );
      const maxY = computeNiceMax(rawMax);
      const xForYear = (yr) =>
        CHART_BOX.left + (totalYears > 0 ? (yr / totalYears) * plotW : 0);
      const yForValue = (val) =>
        CHART_BOX.top + plotH - (maxY > 0 ? (val / maxY) * plotH : 0);

      amortChartBody.replaceChildren();

      for (let i = 0; i <= 4; i += 1) {{
        const tickVal = (maxY / 4) * i;
        const y = yForValue(tickVal);
        amortChartBody.appendChild(
          createSvgEl("line", {{
            x1: CHART_BOX.left,
            x2: CHART_BOX.width - CHART_BOX.right,
            y1: y.toFixed(1),
            y2: y.toFixed(1),
            stroke: i === 0 ? "#c9c9c0" : "#ecece6",
            "stroke-width": 1,
          }})
        );
        const label = createSvgEl("text", {{
          x: CHART_BOX.left - 8,
          y: (y + 4).toFixed(1),
          "text-anchor": "end",
          "font-size": 11,
          fill: "#5f666d",
        }});
        label.textContent = formatCompactCurrency(tickVal);
        amortChartBody.appendChild(label);
      }}

      const xStep = totalYears <= 15 ? 3 : 5;
      const xTicks = [];
      for (let yr = 0; yr <= totalYears; yr += xStep) {{
        xTicks.push(yr);
      }}
      if (xTicks[xTicks.length - 1] !== totalYears) {{
        xTicks.push(totalYears);
      }}
      for (const yr of xTicks) {{
        const x = xForYear(yr);
        const label = createSvgEl("text", {{
          x: x.toFixed(1),
          y: CHART_BOX.height - 10,
          "text-anchor": yr === 0 ? "start" : yr === totalYears ? "end" : "middle",
          "font-size": 11,
          fill: "#5f666d",
        }});
        label.textContent = `Yr ${{yr}}`;
        amortChartBody.appendChild(label);
      }}

      const pmiDropoff = amort.pmi_dropoff;
      if (pmiDropoff && pmiDropoff.request_80_month > 0) {{
        const markerYear = pmiDropoff.request_80_month / 12;
        if (markerYear > 0 && markerYear <= totalYears) {{
          const mx = xForYear(markerYear);
          amortChartBody.appendChild(
            createSvgEl("line", {{
              x1: mx.toFixed(1),
              x2: mx.toFixed(1),
              y1: CHART_BOX.top,
              y2: CHART_BOX.height - CHART_BOX.bottom,
              stroke: "#b14138",
              "stroke-width": 1.25,
              "stroke-dasharray": "4 3",
              opacity: "0.75",
            }})
          );
          const tag = createSvgEl("text", {{
            x: Math.min(CHART_BOX.width - CHART_BOX.right - 2, mx + 4).toFixed(1),
            y: CHART_BOX.top + 11,
            "text-anchor": mx > CHART_BOX.width - 90 ? "end" : "start",
            "font-size": 10,
            "font-weight": 600,
            fill: "#b14138",
          }});
          tag.textContent = "80% LTV";
          amortChartBody.appendChild(tag);
        }}
      }}

      const pathFor = (getter) =>
        points
          .map(
            (pt, idx) =>
              `${{idx === 0 ? "M" : "L"}} ${{xForYear(pt.year).toFixed(1)}} ${{yForValue(getter(pt)).toFixed(1)}}`
          )
          .join(" ");

      const seriesDefs = [
        [pathFor((pt) => pt.cumInterest), "#d92d20", 2, ""],
        [pathFor((pt) => pt.cumPrincipal), "#1f7a3e", 2, ""],
        [pathFor((pt) => pt.balance), "#1f2428", 2.5, ""],
      ];
      if (accel) {{
        seriesDefs.push([pathFor((pt) => pt.accelBalance), "#1c71d8", 2.5, "6 4"]);
      }}
      for (const [d, stroke, width, dash] of seriesDefs) {{
        const attrs = {{
          d,
          fill: "none",
          stroke,
          "stroke-width": width,
          "stroke-linecap": "round",
          "stroke-linejoin": "round",
        }};
        if (dash) {{
          attrs["stroke-dasharray"] = dash;
        }}
        amortChartBody.appendChild(createSvgEl("path", attrs));
      }}

      const cursorGroup = createSvgEl("g", {{}});
      amortChartBody.appendChild(cursorGroup);

      activeChartLayout = {{ points, xForYear, yForValue, cursorGroup, totalYears }};
      const defaultYear = Math.min(5, totalYears);
      updateChartCursor(
        activeChartYear !== null && activeChartYear <= totalYears
          ? activeChartYear
          : defaultYear
      );

      let desc =
        `Amortization over ${{totalYears}} years starting from ${{formatCurrency(state.total_principal)}} principal and reaching ${{formatCurrency(state.total_interest)}} total interest.`;
      if (accel) {{
        desc += ` Adding ${{formatCurrency(accel.extra_monthly_principal)}} per month saves ${{formatCurrency(accel.interest_saved)}} in interest and ${{formatDuration(accel.months_saved)}}.`;
      }}
      amortChartDesc.textContent = desc;
    }}

    function renderPmiDropoff(amort) {{
      const basePmi = amort.pmi_dropoff;
      if (!basePmi) {{
        pmiDropoffBanner.textContent = "";
        pmiDropoffBanner.classList.add("hidden");
        return;
      }}
      if (basePmi.request_80_month === 0) {{
        pmiDropoffBanner.textContent =
          `PMI Drop-Off: Initial LTV is ${{basePmi.initial_ltv_percent}}% (already at or below 80% LTV; conventional PMI is typically not required).`;
        pmiDropoffBanner.classList.remove("hidden");
        return;
      }}
      const segments = [
        `PMI Drop-Off: Request removal at 80% LTV in ${{formatMilestoneMonth(basePmi.request_80_month)}}`,
      ];
      if (basePmi.auto_78_month) {{
        segments[0] += ` (auto-ends at 78% LTV in ${{formatMilestoneMonth(basePmi.auto_78_month)}})`;
      }}
      segments.push(`Est. PMI to 80% LTV: ${{formatCurrency(basePmi.estimated_total_pmi)}}`);
      segments.push(`Payment after PMI: ${{formatCurrency(basePmi.post_pmi_monthly_payment)}}/mo`);

      const accelPmi = amort.accelerated ? amort.accelerated.pmi_dropoff : null;
      if (
        accelPmi &&
        accelPmi.request_80_month !== null &&
        basePmi.request_80_month !== null &&
        accelPmi.request_80_month < basePmi.request_80_month
      ) {{
        const pmiMonthsSaved = basePmi.request_80_month - accelPmi.request_80_month;
        const pmiDollarsSaved = Math.max(
          0,
          basePmi.estimated_total_pmi - accelPmi.estimated_total_pmi
        );
        segments.push(
          `With extra principal: ${{formatDuration(pmiMonthsSaved)}} sooner (${{formatCurrency(pmiDollarsSaved)}} less PMI)`
        );
      }}
      pmiDropoffBanner.textContent = segments.join(" \\u00b7 ");
      pmiDropoffBanner.classList.remove("hidden");
    }}

    function applyScheduleToggleUi() {{
      scheduleGranularityRadios.forEach((radio) => {{
        const selected = radio.dataset.granularity === activeScheduleGranularity;
        radio.classList.toggle("active", selected);
        radio.setAttribute("aria-checked", selected ? "true" : "false");
        radio.tabIndex = selected ? 0 : -1;
      }});
      scheduleSeriesRadios.forEach((radio) => {{
        const selected = radio.dataset.series === activeScheduleSeries;
        radio.classList.toggle("active", selected);
        radio.setAttribute("aria-checked", selected ? "true" : "false");
        radio.tabIndex = selected ? 0 : -1;
      }});
    }}

    function renderScheduleTable(amort) {{
      const hasAccel = Boolean(amort.accelerated);
      scheduleSeriesSwitch.classList.toggle("hidden", !hasAccel);
      const useAccel = hasAccel && activeScheduleSeries === "accelerated";
      const source = useAccel ? amort.accelerated : amort;
      const isMonthly = activeScheduleGranularity === "monthly";
      const rows = isMonthly ? source.monthly : source.yearly;
      const seriesLabel = useAccel ? "accelerated " : "";

      scheduleMeta.textContent =
        `${{source.yearly.length}} yearly \\u00b7 ${{source.monthly.length}} monthly rows`;
      schedulePeriodHeader.textContent = isMonthly ? "Month" : "Year";
      scheduleCaption.textContent =
        `${{isMonthly ? "Monthly" : "Yearly"}} ${{seriesLabel}}amortization schedule`;

      const fragment = document.createDocumentFragment();
      for (const row of rows) {{
        const tr = document.createElement("tr");
        const cells = [
          String(row.period),
          formatCurrency(row.principal),
          formatCurrency(row.interest),
          formatCurrency(row.ending_balance),
          `${{formatCurrency(row.equity)}} (${{row.equity_percent}}%)`,
        ];
        for (const text of cells) {{
          const td = document.createElement("td");
          td.textContent = text;
          tr.appendChild(td);
        }}
        fragment.appendChild(tr);
      }}
      scheduleTableBody.replaceChildren(fragment);
    }}

    function renderAmortization(state) {{
      const amort = state.amortization;
      if (!amort) {{
        clearAmortization();
        return;
      }}

      const subtitleParts = [`${{amort.loan_term_years}}-year loan`];
      if (amort.principal_exceeds_interest_month === 1) {{
        subtitleParts.push("Majority principal from Month 1");
      }} else if (amort.principal_exceeds_interest_month) {{
        subtitleParts.push(
          `Principal exceeds interest at ${{formatMilestoneMonth(amort.principal_exceeds_interest_month)}}`
        );
      }}
      amortizationSubtitle.textContent = subtitleParts.join(" \\u00b7 ");

      renderPmiDropoff(amort);

      const accel = amort.accelerated;
      accelLegendItem.classList.toggle("hidden", !accel);
      clearExtraButton.classList.toggle("hidden", !accel);
      if (accel) {{
        extraInterestSaved.textContent = formatCurrency(accel.interest_saved);
        extraTotalInterestNote.textContent =
          `New total interest: ${{formatCurrency(accel.total_interest)}}`;
        extraTimeSaved.textContent =
          accel.months_saved > 0 ? formatDuration(accel.months_saved) : "0 mos";
        extraPayoffNote.textContent = `Payoff in ${{formatDuration(accel.payoff_months)}}`;
        extraMonthlyOutflow.textContent = `${{formatCurrency(accel.total_monthly_outflow)}}/mo`;
        extraOutflowNote.textContent =
          `Base + ${{formatCurrency(accel.extra_monthly_principal)}} extra`;
        extraSavingsSummary.classList.remove("hidden");
      }} else {{
        extraSavingsSummary.classList.add("hidden");
      }}

      renderAmortizationChart(state);
      applyScheduleToggleUi();
      renderScheduleTable(amort);
      amortizationCard.classList.remove("hidden");
    }}

    function clearAmortization() {{
      activeChartLayout = null;
      activeChartYear = null;
      amortChartBody.replaceChildren();
      amortChartDesc.textContent = "";
      amortReadout.textContent = "";
      amortizationSubtitle.textContent = "";
      pmiDropoffBanner.textContent = "";
      pmiDropoffBanner.classList.add("hidden");
      accelLegendItem.classList.add("hidden");
      clearExtraButton.classList.add("hidden");
      extraSavingsSummary.classList.add("hidden");
      showExtraError("");
      scheduleTableBody.replaceChildren();
      scheduleMeta.textContent = "";
      scheduleDetails.open = false;
      amortizationCard.classList.add("hidden");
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
      monthlyBreakdownContext.textContent = "";
      monthlyBreakdownBar.replaceChildren();
      monthlyBreakdownLegend.replaceChildren();
      monthlyBreakdown.classList.add("hidden");
      loanSplitBar.replaceChildren();
      loanSplitCaption.textContent = "";
      loanSplitWrap.classList.add("hidden");
      lastCalculatedPayload = null;
      latestState = null;
      extraMonthlyPrincipalInput.value = "";
      extraMonthlyPrincipalInput.dataset.lastValid = "";
      activeScheduleGranularity = "yearly";
      activeScheduleSeries = "accelerated";
      clearAmortization();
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

      latestState = state;
      renderMonthlyBreakdown(state);
      renderLoanSplit(state);
      renderAmortization(state);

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

    function bindRadioGroup(container, radios, getCurrent, getValue, onSelect) {{
      radios.forEach((radio) => {{
        radio.addEventListener("click", () => onSelect(getValue(radio), false));
      }});
      container.addEventListener("keydown", (event) => {{
        const currentIndex = radios.findIndex((radio) => getValue(radio) === getCurrent());
        let nextIndex = -1;
        if (event.key === "ArrowRight" || event.key === "ArrowDown") {{
          nextIndex = (currentIndex + 1) % radios.length;
        }} else if (event.key === "ArrowLeft" || event.key === "ArrowUp") {{
          nextIndex = (currentIndex - 1 + radios.length) % radios.length;
        }} else if (event.key === "Home") {{
          nextIndex = 0;
        }} else if (event.key === "End") {{
          nextIndex = radios.length - 1;
        }}
        if (nextIndex !== -1) {{
          event.preventDefault();
          onSelect(getValue(radios[nextIndex]), true);
        }}
      }});
    }}

    bindRadioGroup(
      scheduleGranularitySwitch,
      scheduleGranularityRadios,
      () => activeScheduleGranularity,
      (radio) => radio.dataset.granularity,
      (value, shouldFocus) => {{
        if (value !== "yearly" && value !== "monthly") {{
          return;
        }}
        activeScheduleGranularity = value;
        applyScheduleToggleUi();
        if (latestState && latestState.amortization) {{
          renderScheduleTable(latestState.amortization);
        }}
        if (shouldFocus) {{
          const target = scheduleGranularityRadios.find(
            (radio) => radio.dataset.granularity === activeScheduleGranularity
          );
          if (target) {{
            target.focus();
          }}
        }}
      }}
    );

    bindRadioGroup(
      scheduleSeriesSwitch,
      scheduleSeriesRadios,
      () => activeScheduleSeries,
      (radio) => radio.dataset.series,
      (value, shouldFocus) => {{
        if (value !== "accelerated" && value !== "baseline") {{
          return;
        }}
        activeScheduleSeries = value;
        applyScheduleToggleUi();
        if (latestState && latestState.amortization) {{
          renderScheduleTable(latestState.amortization);
        }}
        if (shouldFocus) {{
          const target = scheduleSeriesRadios.find(
            (radio) => radio.dataset.series === activeScheduleSeries
          );
          if (target) {{
            target.focus();
          }}
        }}
      }}
    );

    function inspectChartAtClientX(clientX) {{
      if (!activeChartLayout) {{
        return;
      }}
      const rect = amortizationChart.getBoundingClientRect();
      if (rect.width <= 0) {{
        return;
      }}
      const svgX = ((clientX - rect.left) / rect.width) * CHART_BOX.width;
      const plotW = CHART_BOX.width - CHART_BOX.left - CHART_BOX.right;
      const fraction = (svgX - CHART_BOX.left) / plotW;
      const year = Math.round(
        Math.max(0, Math.min(1, fraction)) * activeChartLayout.totalYears
      );
      updateChartCursor(year);
    }}

    amortizationChart.addEventListener("pointermove", (event) => {{
      inspectChartAtClientX(event.clientX);
    }});

    amortizationChart.addEventListener("click", (event) => {{
      inspectChartAtClientX(event.clientX);
    }});

    amortizationChart.addEventListener("keydown", (event) => {{
      if (!activeChartLayout) {{
        return;
      }}
      const maxYear = activeChartLayout.totalYears;
      let targetYear = -1;
      if (event.key === "ArrowRight") {{
        targetYear = Math.min(maxYear, activeChartYear + 1);
      }} else if (event.key === "ArrowLeft") {{
        targetYear = Math.max(0, activeChartYear - 1);
      }} else if (event.key === "Home") {{
        targetYear = 0;
      }} else if (event.key === "End") {{
        targetYear = maxYear;
      }}
      if (targetYear !== -1) {{
        event.preventDefault();
        updateChartCursor(targetYear);
      }}
    }});

    async function runExtraPaymentUpdate(extraValue) {{
      if (!lastCalculatedPayload) {{
        return;
      }}
      showExtraError("");
      const payload = {{ ...lastCalculatedPayload, extra_monthly_principal: extraValue }};
      try {{
        const response = await fetch("/api/calculate", {{
          method: "POST",
          headers: {{ "Content-Type": "application/json" }},
          body: JSON.stringify(payload),
        }});
        const data = await response.json();
        if (!response.ok) {{
          showExtraError(data.error || "Unable to apply extra monthly principal.");
          return;
        }}
        if (data.amortization && data.amortization.accelerated) {{
          activeScheduleSeries = "accelerated";
        }}
        renderState(data);
        if (data.amortization && data.amortization.accelerated) {{
          const accel = data.amortization.accelerated;
          amortStatusAnnouncer.textContent =
            `Extra principal applied: saves ${{formatCurrency(accel.interest_saved)}} in interest and ${{formatDuration(accel.months_saved)}}.`;
        }} else {{
          amortStatusAnnouncer.textContent = "Extra monthly principal cleared.";
        }}
      }} catch (_err) {{
        showExtraError("Unable to reach the Affordable server.");
      }}
    }}

    extraPaymentForm.addEventListener("submit", async (event) => {{
      event.preventDefault();
      await runExtraPaymentUpdate(extraMonthlyPrincipalInput.value);
    }});

    clearExtraButton.addEventListener("click", async () => {{
      const hadFocus = document.activeElement === clearExtraButton;
      extraMonthlyPrincipalInput.value = "";
      extraMonthlyPrincipalInput.dataset.lastValid = "";
      await runExtraPaymentUpdate("0");
      if (hadFocus) {{
        extraMonthlyPrincipalInput.focus();
      }}
    }});

    form.addEventListener("submit", async (event) => {{
      event.preventDefault();
      showError("");
      showExtraError("");
      const basePayload = Object.fromEntries(new FormData(form).entries());
      basePayload.mode = activeMode;
      basePayload.down_payment_unit = activeDownPaymentUnit;
      basePayload.loan_type = activeLoanType;
      const requestPayload = {{ ...basePayload }};
      const extraDraft = extraMonthlyPrincipalInput.value.trim();
      if (extraDraft) {{
        requestPayload.extra_monthly_principal = extraDraft;
      }}
      try {{
        const response = await fetch("/api/calculate", {{
          method: "POST",
          headers: {{ "Content-Type": "application/json" }},
          body: JSON.stringify(requestPayload),
        }});
        const data = await response.json();
        if (!response.ok) {{
          showError(data.error || "Unable to calculate mortgage estimate.");
          return;
        }}
        lastCalculatedPayload = basePayload;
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
