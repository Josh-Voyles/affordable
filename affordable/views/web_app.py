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
from models.sell_and_buy import (
    DownPaymentSource,
    HomeSaleAssumptions,
    HomeSaleSummary,
    SellAndBuyResult,
    calculate_sell_and_buy_affordability,
    calculate_sell_and_buy_payment,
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
    selling_cost_percent: float = 7.0
    buyer_closing_cost_percent: float = 3.0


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
    home_sale: HomeSaleSummary | None = None

    @property
    def down_payment_label(self) -> str:
        if self.down_payment_percent is None:
            return "-"
        if self.home_sale is not None:
            return (
                f"Down Payment: ${self.down_payment_amount:,} "
                f"({self.down_payment_percent}%)"
            )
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
            "home_sale": self.home_sale.to_dict() if self.home_sale else None,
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


def _parse_optional_number(raw: object, label: str) -> float | None:
    if raw is None or (isinstance(raw, str) and not raw.strip()):
        return None
    return _parse_number(raw, 0.0, label)


def _parse_required_number(
    raw: object,
    label: str,
    missing_message: str,
) -> float:
    if raw is None or (isinstance(raw, str) and not raw.strip()):
        raise ValidationError(missing_message)
    return _parse_number(raw, 0.0, label)


def _parse_home_sale(
    raw: object,
    defaults: FormDefaults,
) -> HomeSaleAssumptions | None:
    if raw is None:
        return None
    if not isinstance(raw, Mapping):
        raise ValidationError("Home sale details must be a JSON object.")
    down_payment_source = _parse_enum(
        raw.get("down_payment_source"),
        DownPaymentSource,
        DownPaymentSource.SALE_PROCEEDS,
        "Down payment source must be 'sale_proceeds' or 'custom'.",
    )
    sale_price = _parse_required_number(
        raw.get("sale_price"),
        "Expected Sale Price",
        "Enter an Expected Sale Price (or turn off Selling a Current Home).",
    )
    return HomeSaleAssumptions(
        sale_price=sale_price,
        mortgage_payoff=_parse_number(
            raw.get("mortgage_payoff"), 0.0, "Mortgage Payoff"
        ),
        selling_cost_percent=_parse_number(
            raw.get("selling_cost_percent"),
            defaults.selling_cost_percent,
            "Selling Costs",
        ),
        buyer_closing_cost_percent=_parse_number(
            raw.get("buyer_closing_cost_percent"),
            defaults.buyer_closing_cost_percent,
            "Buyer Closing Costs",
        ),
        additional_cash=_parse_number(
            raw.get("additional_cash"), 0.0, "Additional Cash"
        ),
        cash_reserve=_parse_number(raw.get("cash_reserve"), 0.0, "Cash to Keep"),
        current_monthly_payment=_parse_optional_number(
            raw.get("current_monthly_payment"), "Current Monthly Payment"
        ),
        down_payment_source=down_payment_source,
    )


def _parse_assumptions(
    data: Mapping[str, object],
    defaults: FormDefaults,
    *,
    ignore_down_payment: bool = False,
) -> LoanAssumptions:
    loan_type = _parse_enum(
        data.get("loan_type"),
        LoanType,
        LoanType.CONVENTIONAL,
        "Loan type must be 'conventional' or 'va'.",
    )
    if ignore_down_payment:
        down_payment_unit = DownPaymentUnit.DOLLARS
        down_payment = 0.0
    else:
        down_payment_unit = _parse_enum(
            data.get("down_payment_unit"),
            DownPaymentUnit,
            DownPaymentUnit.DOLLARS,
            "Down payment unit must be 'dollars' or 'percent'.",
        )
        down_payment_default = (
            defaults.down_payment_percent
            if down_payment_unit is DownPaymentUnit.PERCENT
            else defaults.down_payment
        )
        down_payment = _parse_number(
            data.get("down_payment"), down_payment_default, "Down Payment"
        )
    pmi = (
        _parse_number(data.get("pmi"), defaults.pmi, "Private Mortgage Insurance")
        if loan_type.allows_pmi
        else 0.0
    )
    return LoanAssumptions(
        down_payment=down_payment,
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


def _run_sell_and_buy_calculation(
    mode: CalculatorMode,
    data: Mapping[str, object],
    assumptions: LoanAssumptions,
    home_sale: HomeSaleAssumptions,
    defaults: FormDefaults,
) -> SellAndBuyResult:
    try:
        if mode is CalculatorMode.PAYMENT:
            home_price = _parse_number(
                data.get("home_price"), defaults.home_price, "Home Price"
            )
            return calculate_sell_and_buy_payment(home_price, assumptions, home_sale)

        monthly_payment = _parse_number(
            data.get("monthly_payment"),
            defaults.monthly_payment,
            "Desired Monthly Payment",
        )
        return calculate_sell_and_buy_affordability(
            monthly_payment, assumptions, home_sale
        )
    except ValidationError:
        raise
    except (ValueError, TypeError) as exc:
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
    home_sale_input = _parse_home_sale(data.get("home_sale"), defaults)
    ignore_down_payment = (
        home_sale_input is not None
        and home_sale_input.down_payment_source is DownPaymentSource.SALE_PROCEEDS
    )
    assumptions = _parse_assumptions(
        data, defaults, ignore_down_payment=ignore_down_payment
    )
    extra_monthly_principal = _parse_number(
        data.get("extra_monthly_principal"),
        0.0,
        "Extra Monthly Principal",
    )

    if home_sale_input is None:
        result = _run_calculation(mode, data, assumptions, defaults)
        effective_assumptions = assumptions
        home_sale_summary: HomeSaleSummary | None = None
        down_payment_percent = _compute_down_payment_percent(
            assumptions, result.home_price
        )
    else:
        sell_result = _run_sell_and_buy_calculation(
            mode, data, assumptions, home_sale_input, defaults
        )
        result = sell_result.mortgage
        effective_assumptions = sell_result.effective_assumptions
        home_sale_summary = sell_result.home_sale
        down_payment_percent = home_sale_summary.down_payment_percent

    try:
        amortization = calculate_amortization_schedule(
            result,
            effective_assumptions,
            extra_monthly_principal=extra_monthly_principal,
        )
    except ValueError as exc:
        raise ValidationError(str(exc)) from exc
    monthly_breakdown_shares = calculate_monthly_breakdown_shares(
        result.monthly_breakdown
    )
    pmi_warning = _evaluate_pmi_warning(
        loan_type=effective_assumptions.loan_type,
        down_payment_percent=down_payment_percent,
        pmi=effective_assumptions.pmi,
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
        down_payment_unit=effective_assumptions.down_payment_unit,
        down_payment_amount=result.down_payment_amount,
        loan_type=effective_assumptions.loan_type,
        amortization=amortization,
        home_sale=home_sale_summary,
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
        default_term = (
            self.defaults.loan_term
            if self.defaults.loan_term in ALLOWED_LOAN_TERMS
            else ALLOWED_LOAN_TERMS[0]
        )
        term_options = "\n".join(
            self._render_term_option(term, is_default=(term == default_term))
            for term in ALLOWED_LOAN_TERMS
        )
        term_buttons = "\n".join(
            self._render_term_button(term, is_default=(term == default_term))
            for term in ALLOWED_LOAN_TERMS
        )
        initial_state = calculate_payload({}, self.defaults).to_dict()
        return _build_html_document(
            title=APP_TITLE,
            defaults=self.defaults,
            default_term=default_term,
            term_options=term_options,
            term_buttons=term_buttons,
            guide_html=guide_html,
            initial_state_json=_serialize_inline_json(initial_state),
        )

    @staticmethod
    def _render_term_option(term: int, *, is_default: bool) -> str:
        selected = " selected" if is_default else ""
        return f'<option value="{term}"{selected}>{term}</option>'

    @staticmethod
    def _render_term_button(term: int, *, is_default: bool) -> str:
        active_class = " active" if is_default else ""
        checked = "true" if is_default else "false"
        tabindex = "0" if is_default else "-1"
        return (
            f'<button id="loanTerm{term}Btn" type="button" role="radio" '
            f'class="seg-option{active_class}" data-loan-term="{term}" '
            f'aria-checked="{checked}" tabindex="{tabindex}">{term} yrs</button>'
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


def _serialize_inline_json(value: object) -> str:
    return (
        json.dumps(value, separators=(",", ":"))
        .replace("<", "\\u003c")
        .replace(">", "\\u003e")
        .replace("&", "\\u0026")
        .replace("\u2028", "\\u2028")
        .replace("\u2029", "\\u2029")
    )


_PAGE_CSS = r"""
    :root {
      --canvas: #F7F8FA;
      --surface: #FFFFFF;
      --surface-subtle: #F1F3F6;
      --surface-hover: #E7EBF0;
      --surface-zebra: #F9FAFB;
      --border: #E2E6ED;
      --border-strong: #8A94A6;
      --border-control-hover: #647084;
      --text: #111827;
      --text-secondary: #434C5B;
      --text-muted: #5C6675;
      --text-placeholder: #687385;
      --accent: #0F6B63;
      --accent-hover: #0B554F;
      --accent-active: #08433E;
      --accent-tint: #EAF5F3;
      --accent-tint-border: #B8DDD9;
      --error-bg: #FDF2F2;
      --error-border: #F2C6C6;
      --error-icon: #B91C1C;
      --error-text: #9B1C1C;
      --warn-bg: #FCF7EC;
      --warn-border: #E8D2A6;
      --warn-icon: #9A5B0A;
      --warn-title: #8F4F06;
      --warn-text: #754206;
      --warn-hover: #F5E9CE;
      --viz-pi: #1E3A5F;
      --viz-tax: #2A7B9B;
      --viz-insurance: #6E55B8;
      --viz-hoa: #BD7210;
      --viz-pmi: #B83B5E;
      --viz-balance: #111827;
      --viz-principal: #0F6B63;
      --viz-interest: #B84F11;
      --viz-accelerated: #2459C7;
      --viz-milestone: #9A5B0A;
      --viz-grid: #ECEFF4;
      --viz-axis: #98A2B3;
      --viz-cursor: #647084;
      --control-h: 36px;
      --control-h-sm: 28px;
      --radius-card: 8px;
      --radius-control: 6px;
      --radius-inner: 4px;
      --radius-swatch: 2px;
      --radius-pill: 999px;
      --dur-fast: 140ms;
      --dur-base: 200ms;
      --dur-bar: 260ms;
      --ease-out: cubic-bezier(0.22, 1, 0.36, 1);
      --ease-in: cubic-bezier(0.4, 0, 1, 1);
      --font-sans: system-ui, -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, "Helvetica Neue", Arial, sans-serif;
      --font-mono: ui-monospace, SFMono-Regular, Menlo, Monaco, Consolas, monospace;
    }
    * { box-sizing: border-box; }
    html {
      font-size: 16px;
      scrollbar-gutter: stable;
    }
    html, body {
      margin: 0;
      padding: 0;
      min-height: 100%;
      background: var(--canvas);
      color: var(--text);
      font-family: var(--font-sans);
      font-size: 0.875rem;
      line-height: 1.45;
      -webkit-font-smoothing: antialiased;
    }
    button, input, select {
      font-family: inherit;
    }
    .hidden { display: none !important; }
    .sr-only {
      position: absolute;
      width: 1px;
      height: 1px;
      padding: 0;
      margin: -1px;
      overflow: hidden;
      clip: rect(0, 0, 0, 0);
      white-space: nowrap;
      border: 0;
    }
    .ui-icon,
    .callout-icon {
      display: block;
      flex-shrink: 0;
    }
    .app-shell {
      display: flex;
      flex-direction: column;
      min-height: 100vh;
    }
    .topbar {
      background: var(--surface);
      border-bottom: 1px solid var(--border);
    }
    .topbar-inner {
      max-width: 1120px;
      margin: 0 auto;
      height: 52px;
      padding: 0 24px;
      display: flex;
      align-items: center;
      justify-content: space-between;
      gap: 16px;
    }
    .brand {
      display: inline-flex;
      align-items: center;
      gap: 10px;
      min-width: 0;
    }
    .brand-icon {
      display: block;
      flex-shrink: 0;
    }
    .brand-name {
      font-size: 0.9375rem;
      font-weight: 700;
      letter-spacing: -0.015em;
      color: var(--text);
    }
    .nav {
      display: inline-flex;
      align-items: center;
      gap: 4px;
    }
    .nav-button {
      appearance: none;
      display: inline-flex;
      align-items: center;
      gap: 7px;
      height: var(--control-h);
      padding: 0 12px;
      border: 1px solid transparent;
      border-radius: var(--radius-control);
      background: transparent;
      color: var(--text-secondary);
      font-size: 0.875rem;
      font-weight: 500;
      cursor: pointer;
      transition: background-color 0.12s ease, border-color 0.12s ease, color 0.12s ease;
    }
    .nav-button:hover {
      background: var(--surface-subtle);
      color: var(--text);
    }
    .nav-button.active {
      background: var(--accent-tint);
      border-color: var(--accent-tint-border);
      color: var(--accent);
      font-weight: 600;
    }
    .nav-button:focus-visible,
    .btn:focus-visible,
    .btn-icon:focus-visible,
    .status-jump-btn:focus-visible,
    .amort-svg:focus-visible,
    .schedule-summary:focus-visible,
    .schedule-table-wrap:focus-visible,
    .guide-card a:focus-visible {
      outline: 2px solid var(--accent);
      outline-offset: 2px;
    }
    .content {
      flex: 1;
      width: 100%;
      max-width: 1120px;
      margin: 0 auto;
      padding: 16px 24px 32px;
    }
    .calculator-workspace {
      display: grid;
      grid-template-columns: minmax(430px, 520px) minmax(0, 1fr);
      gap: 20px;
      align-items: stretch;
    }
    .card {
      background: var(--surface);
      border: 1px solid var(--border);
      border-radius: var(--radius-card);
    }
    .form-card,
    .summary-card {
      padding: 20px;
      display: flex;
      flex-direction: column;
      min-width: 0;
    }
    .seg-control {
      display: grid;
      grid-template-columns: repeat(2, minmax(0, 1fr));
      align-items: stretch;
      width: 100%;
      height: var(--control-h);
      background: var(--surface-subtle);
      border: 1px solid var(--border-strong);
      border-radius: var(--radius-control);
      padding: 2px;
      gap: 2px;
    }
    .mode-toggle {
      margin-bottom: 12px;
    }
    .sale-toggle-bar {
      appearance: none;
      width: 100%;
      display: flex;
      align-items: center;
      justify-content: space-between;
      gap: 12px;
      padding: 9px 12px;
      margin-bottom: 14px;
      border: 1px solid var(--border);
      border-radius: var(--radius-control);
      background: var(--surface-subtle);
      color: var(--text);
      text-align: left;
      cursor: pointer;
      transition: background-color 0.12s ease, border-color 0.12s ease;
    }
    .sale-toggle-bar:hover {
      border-color: var(--border-control-hover);
    }
    .sale-toggle-bar.active {
      background: var(--accent-tint);
      border-color: var(--accent-tint-border);
    }
    .sale-toggle-bar:focus-visible,
    .handoff-link-btn:focus-visible {
      outline: 2px solid var(--accent);
      outline-offset: 2px;
    }
    .sale-toggle-copy {
      display: flex;
      flex-direction: column;
      gap: 1px;
      min-width: 0;
    }
    .sale-toggle-title {
      font-size: 0.8125rem;
      font-weight: 600;
      color: var(--text);
      line-height: 1.3;
    }
    .sale-toggle-sub {
      font-size: 0.74rem;
      color: var(--text-muted);
      line-height: 1.3;
    }
    .switch-track {
      position: relative;
      display: inline-flex;
      align-items: center;
      width: 34px;
      height: 20px;
      padding: 3px;
      border-radius: var(--radius-pill);
      background: var(--border-strong);
      flex-shrink: 0;
      transition: background-color var(--dur-fast) ease;
    }
    .sale-toggle-bar.active .switch-track {
      background: var(--accent);
    }
    .switch-thumb {
      display: block;
      width: 14px;
      height: 14px;
      border-radius: 50%;
      background: var(--surface);
      transform: translateX(0);
      transition: transform var(--dur-fast) var(--ease-out);
    }
    .sale-toggle-bar.active .switch-thumb {
      transform: translateX(14px);
    }
    .home-sale-panel {
      padding: 12px;
      margin-bottom: 14px;
      background: var(--surface-subtle);
      border: 1px solid var(--border);
      border-radius: var(--radius-control);
    }
    .home-sale-panel .field-control {
      background: var(--surface);
    }
    .field-label-row {
      display: flex;
      align-items: center;
      justify-content: space-between;
      gap: 6px;
      min-width: 0;
    }
    .inline-check {
      display: inline-flex;
      align-items: center;
      gap: 4px;
      font-size: 0.72rem;
      font-weight: 600;
      color: var(--accent);
      white-space: nowrap;
      flex-shrink: 0;
      cursor: pointer;
      user-select: none;
    }
    .inline-check input {
      margin: 0;
      width: 13px;
      height: 13px;
      accent-color: var(--accent);
      cursor: pointer;
    }
    .seg-option {
      appearance: none;
      display: inline-flex;
      align-items: center;
      justify-content: center;
      min-width: 0;
      height: 100%;
      padding: 0 10px;
      border: 1px solid transparent;
      border-radius: var(--radius-inner);
      background: transparent;
      color: var(--text-muted);
      font-size: 0.8125rem;
      font-weight: 500;
      line-height: 1;
      white-space: nowrap;
      cursor: pointer;
      transition: background-color 0.12s ease, border-color 0.12s ease, color 0.12s ease;
    }
    .seg-option:hover {
      color: var(--text);
    }
    .seg-option.active {
      background: var(--surface);
      border-color: var(--border-strong);
      color: var(--text);
      font-weight: 600;
    }
    .seg-option:focus-visible {
      outline: 2px solid var(--accent);
      outline-offset: 1px;
    }
    .form-grid {
      display: grid;
      grid-template-columns: repeat(2, minmax(0, 1fr));
      gap: 12px 14px;
    }
    .field {
      display: flex;
      flex-direction: column;
      gap: 5px;
      min-width: 0;
    }
    .field-full {
      grid-column: 1 / -1;
    }
    .field-label {
      display: block;
      font-size: 0.78rem;
      font-weight: 600;
      line-height: 1.3;
      color: var(--text-secondary);
      white-space: nowrap;
      overflow: hidden;
      text-overflow: ellipsis;
      transition: color var(--dur-fast) ease;
    }
    .field-disabled {
      color: var(--text-muted);
    }
    .field-control {
      display: flex;
      align-items: stretch;
      width: 100%;
      height: var(--control-h);
      background: var(--surface);
      border: 1px solid var(--border-strong);
      border-radius: var(--radius-control);
      overflow: hidden;
      transition: border-color 0.12s ease, background-color 0.12s ease;
    }
    .field-control:hover:not(.field-control-disabled) {
      border-color: var(--border-control-hover);
    }
    .field-control:focus-within:not(.field-control-disabled) {
      border-color: var(--accent);
      box-shadow: 0 0 0 1px var(--accent);
    }
    .field-control-disabled {
      background: var(--surface-subtle);
      border-color: var(--border);
    }
    .field-control input {
      flex: 1;
      min-width: 0;
      width: 100%;
      border: none;
      background: transparent;
      padding: 0 10px;
      font-size: 0.875rem;
      font-weight: 500;
      color: var(--text);
      text-align: left;
      font-variant-numeric: tabular-nums lining-nums;
      outline: none;
    }
    .field-control input::placeholder {
      color: var(--text-placeholder);
      font-weight: 400;
      opacity: 1;
    }
    .field-control input:disabled {
      color: var(--text-muted);
      cursor: not-allowed;
    }
    .field-unit {
      display: inline-flex;
      align-items: center;
      justify-content: center;
      padding: 0 10px;
      background: var(--surface-subtle);
      border-left: 1px solid var(--border);
      color: var(--text-muted);
      font-size: 0.78rem;
      font-weight: 600;
      white-space: nowrap;
      flex-shrink: 0;
      user-select: none;
      transition: color var(--dur-fast) ease, background-color var(--dur-fast) ease;
    }
    #pmiUnit {
      min-width: 64px;
    }
    .seg-control-attached {
      width: 72px;
      height: 100%;
      flex-shrink: 0;
      border: none;
      border-left: 1px solid var(--border);
      border-radius: 0;
      padding: 2px;
    }
    .seg-control-attached .seg-option {
      padding: 0;
      font-size: 0.8125rem;
    }
    .seg-control-attached .seg-option:focus-visible {
      outline-offset: -2px;
    }
    .form-actions {
      margin-top: 16px;
      padding-top: 16px;
      border-top: 1px solid var(--border);
      display: grid;
      grid-template-columns: 112px 1fr;
      gap: 10px;
    }
    .btn {
      appearance: none;
      display: inline-flex;
      align-items: center;
      justify-content: center;
      gap: 6px;
      height: var(--control-h);
      padding: 0 16px;
      border-radius: var(--radius-control);
      border: 1px solid transparent;
      font-size: 0.875rem;
      font-weight: 600;
      line-height: 1;
      white-space: nowrap;
      cursor: pointer;
      transition:
        background-color 0.12s ease,
        border-color 0.12s ease,
        color 0.12s ease,
        opacity var(--dur-fast) ease;
    }
    .btn:disabled,
    .seg-option:disabled {
      opacity: 0.48;
      cursor: not-allowed;
      pointer-events: none;
    }
    .btn-primary {
      background: var(--accent);
      border-color: var(--accent);
      color: #FFFFFF;
    }
    .btn-primary:hover {
      background: var(--accent-hover);
      border-color: var(--accent-hover);
    }
    .btn-primary:active {
      background: var(--accent-active);
      border-color: var(--accent-active);
    }
    .btn-secondary {
      background: var(--surface);
      border-color: var(--border-strong);
      color: var(--text);
    }
    .btn-secondary:hover {
      background: var(--surface-subtle);
      border-color: var(--border-control-hover);
    }
    .btn-secondary:active {
      background: var(--surface-hover);
    }
    .btn-sm {
      height: var(--control-h-sm);
      padding: 0 10px;
      border-radius: var(--radius-inner);
      font-size: 0.78rem;
    }
    .btn-warn {
      border-color: var(--warn-icon);
      color: var(--warn-title);
      background: var(--surface);
    }
    .btn-warn:hover {
      background: var(--warn-hover);
      border-color: var(--warn-title);
    }
    .btn-icon {
      appearance: none;
      display: inline-flex;
      align-items: center;
      justify-content: center;
      width: var(--control-h-sm);
      height: var(--control-h-sm);
      padding: 0;
      border: 1px solid transparent;
      border-radius: var(--radius-inner);
      background: transparent;
      color: var(--warn-text);
      cursor: pointer;
      transition: background-color 0.12s ease;
    }
    .btn-icon:hover {
      background: var(--warn-hover);
    }
    .callout {
      display: flex;
      align-items: flex-start;
      gap: 10px;
      padding: 10px 12px;
      border: 1px solid var(--border);
      border-radius: var(--radius-control);
      font-size: 0.8125rem;
      line-height: 1.4;
      font-variant-numeric: tabular-nums lining-nums;
    }
    .callout .callout-icon {
      margin-top: 1px;
    }
    .callout-danger {
      background: var(--error-bg);
      border-color: var(--error-border);
      color: var(--error-text);
    }
    .callout-danger .callout-icon {
      color: var(--error-icon);
    }
    .callout-warn {
      background: var(--warn-bg);
      border-color: var(--warn-border);
      color: var(--warn-text);
      align-items: center;
      flex-wrap: wrap;
      justify-content: space-between;
      gap: 10px 12px;
    }
    .callout-warn .callout-icon {
      color: var(--warn-icon);
    }
    .callout-info {
      background: var(--accent-tint);
      border-color: var(--accent-tint-border);
      color: var(--text);
    }
    .callout-info .callout-icon {
      color: var(--accent);
    }
    .status-slot {
      display: grid;
      align-items: center;
    }
    .status-slot > .slot-item {
      grid-area: 1 / 1;
      opacity: 1;
      visibility: visible;
      transition: opacity var(--dur-base) var(--ease-out), visibility 0s linear 0s;
    }
    .status-slot > .slot-item.is-hidden-slot {
      opacity: 0;
      visibility: hidden;
      pointer-events: none;
      transition: opacity var(--dur-fast) var(--ease-in), visibility 0s linear var(--dur-fast);
    }
    .form-status-slot {
      margin-top: 10px;
      min-height: 40px;
    }
    .form-status-normal {
      display: flex;
      align-items: center;
      justify-content: space-between;
      gap: 10px;
      min-height: 40px;
    }
    .status-note {
      font-size: 0.78rem;
      color: var(--text-muted);
      line-height: 1.4;
      font-variant-numeric: tabular-nums lining-nums;
    }
    .status-jump-btn {
      appearance: none;
      display: none;
      align-items: center;
      gap: 4px;
      height: var(--control-h-sm);
      padding: 0 10px;
      border: 1px solid var(--accent-tint-border);
      border-radius: var(--radius-inner);
      background: var(--accent-tint);
      color: var(--accent);
      font-size: 0.76rem;
      font-weight: 600;
      white-space: nowrap;
      flex-shrink: 0;
      cursor: pointer;
      transition:
        background-color 0.12s ease,
        border-color 0.12s ease,
        opacity var(--dur-fast) ease;
    }
    .status-jump-btn:hover {
      background: var(--surface-subtle);
      border-color: var(--accent);
    }
    .status-jump-btn:disabled {
      opacity: 0.45;
      cursor: not-allowed;
      pointer-events: none;
    }
    .form-error {
      margin-top: 0;
    }
    .summary-card {
      gap: 16px;
      scroll-margin-top: 16px;
    }
    .summary-live {
      display: flex;
      flex-direction: column;
      gap: 16px;
    }
    .summary-hero {
      display: flex;
      align-items: flex-start;
      justify-content: space-between;
      gap: 12px;
      flex-wrap: wrap;
    }
    .summary-hero-main {
      min-width: 0;
    }
    .overline {
      display: block;
      font-size: 0.72rem;
      font-weight: 600;
      text-transform: uppercase;
      letter-spacing: 0.04em;
      color: var(--text-muted);
    }
    .hero-value {
      margin-top: 4px;
      font-size: clamp(1.65rem, 2.5vw, 2rem);
      font-weight: 700;
      line-height: 1.1;
      letter-spacing: -0.03em;
      color: var(--text);
      font-variant-numeric: tabular-nums lining-nums;
      overflow-wrap: anywhere;
      transition: color var(--dur-base) var(--ease-out);
    }
    .summary-card.is-empty .hero-value,
    .summary-card.is-empty .metric-value,
    .summary-card.is-empty .down-payment-note {
      color: var(--text-muted);
    }
    .down-payment-note {
      display: inline-flex;
      align-items: center;
      padding: 5px 10px;
      border-radius: var(--radius-control);
      background: var(--surface-subtle);
      border: 1px solid var(--border);
      color: var(--text-secondary);
      font-size: 0.8rem;
      font-weight: 600;
      font-variant-numeric: tabular-nums lining-nums;
      white-space: nowrap;
      transition: color var(--dur-base) var(--ease-out);
    }
    .empty-hint {
      display: flex;
      align-items: center;
      align-self: stretch;
      padding: 10px 12px;
      background: var(--surface-subtle);
      border: 1px solid var(--border);
      border-radius: var(--radius-control);
      color: var(--text-secondary);
      font-size: 0.8125rem;
      line-height: 1.4;
    }
    .monthly-breakdown {
      display: flex;
      flex-direction: column;
      gap: 8px;
      padding-top: 14px;
      border-top: 1px solid var(--border);
      font-variant-numeric: tabular-nums lining-nums;
    }
    .breakdown-context {
      font-size: 0.8rem;
      font-weight: 600;
      color: var(--text-secondary);
      min-height: 1.45em;
    }
    .stacked-bar {
      display: flex;
      gap: 0;
      width: 100%;
      height: 10px;
      border-radius: var(--radius-pill);
      overflow: hidden;
      background: var(--viz-grid);
    }
    .stacked-bar-slim {
      height: 6px;
    }
    .stacked-segment {
      flex: 0 1 0%;
      min-width: 0;
      height: 100%;
      opacity: 0;
      transition:
        flex-grow var(--dur-bar) var(--ease-out),
        opacity var(--dur-base) var(--ease-out);
    }
    .stacked-segment.is-active {
      min-width: 3px;
      opacity: 1;
    }
    .stacked-segment.is-active ~ .stacked-segment.is-active {
      box-shadow: inset 2px 0 0 var(--surface);
    }
    .breakdown-legend {
      list-style: none;
      display: flex;
      flex-wrap: wrap;
      align-content: flex-start;
      gap: 6px 14px;
      min-height: 44px;
      margin: 2px 0 0;
      padding: 0;
      font-size: 0.8rem;
      color: var(--text-secondary);
    }
    .breakdown-legend li {
      display: inline-flex;
      align-items: center;
      gap: 6px;
      white-space: nowrap;
    }
    .breakdown-legend li.legend-placeholder {
      color: var(--text-muted);
      white-space: normal;
    }
    .swatch {
      display: inline-block;
      width: 8px;
      height: 8px;
      border-radius: var(--radius-swatch);
      flex-shrink: 0;
    }
    .swatch-principal { background: var(--viz-principal); }
    .swatch-interest { background: var(--viz-interest); }
    .swatch-line {
      display: inline-block;
      width: 16px;
      height: 0;
      border-top: 2.25px solid var(--viz-balance);
      flex-shrink: 0;
    }
    .swatch-line-balance { border-top-color: var(--viz-balance); }
    .swatch-line-principal { border-top-color: var(--viz-principal); }
    .swatch-line-interest { border-top-color: var(--viz-interest); }
    .swatch-line-dashed {
      border-top-style: dashed;
      border-top-color: var(--viz-accelerated);
    }
    .stat-strip {
      display: grid;
      grid-template-columns: repeat(3, minmax(0, 1fr));
      gap: 1px;
      background: var(--border);
      border: 1px solid var(--border);
      border-radius: var(--radius-control);
      overflow: hidden;
    }
    .stat-cell {
      background: var(--surface-subtle);
      padding: 10px 12px;
      min-width: 0;
    }
    .metric-label {
      display: inline-flex;
      align-items: center;
      gap: 6px;
      font-size: 0.72rem;
      font-weight: 600;
      text-transform: uppercase;
      letter-spacing: 0.04em;
      color: var(--text-muted);
    }
    .loan-summary-group {
      border: 1px solid var(--border);
      border-radius: var(--radius-control);
      overflow: hidden;
      background: var(--surface);
    }
    .loan-summary-group .stat-strip {
      border: none;
      border-radius: 0;
    }
    .metric-value {
      margin-top: 4px;
      font-size: clamp(0.95rem, 1.35vw, 1.125rem);
      font-weight: 700;
      line-height: 1.2;
      letter-spacing: -0.015em;
      color: var(--text);
      font-variant-numeric: tabular-nums lining-nums;
      overflow-wrap: anywhere;
      transition: color var(--dur-base) var(--ease-out);
    }
    .metric-sub {
      margin-top: 2px;
      font-size: 0.75rem;
      color: var(--text-muted);
      font-variant-numeric: tabular-nums lining-nums;
      min-height: 1.4em;
    }
    .metric-positive { color: var(--viz-principal); }
    .metric-accelerated { color: var(--viz-accelerated); }
    .metric-danger { color: var(--error-text); }
    .metric-warn { color: var(--warn-title); }
    .hero-delta-row {
      margin-top: 6px;
      display: flex;
      flex-wrap: wrap;
      align-items: center;
      gap: 6px 10px;
    }
    .payment-delta {
      display: inline-flex;
      align-items: center;
      padding: 2px 8px;
      border-radius: var(--radius-inner);
      border: 1px solid var(--border);
      background: var(--surface-subtle);
      color: var(--text-secondary);
      font-size: 0.76rem;
      font-weight: 600;
      font-variant-numeric: tabular-nums lining-nums;
    }
    .payment-delta.delta-savings {
      background: var(--accent-tint);
      border-color: var(--accent-tint-border);
      color: var(--accent);
    }
    .payment-delta.delta-increase {
      background: var(--warn-bg);
      border-color: var(--warn-border);
      color: var(--warn-text);
    }
    .handoff-link-btn {
      appearance: none;
      display: inline-flex;
      align-items: center;
      gap: 4px;
      padding: 2px 0;
      border: none;
      background: transparent;
      color: var(--accent);
      font-size: 0.78rem;
      font-weight: 600;
      font-variant-numeric: tabular-nums lining-nums;
      cursor: pointer;
    }
    .handoff-link-btn:hover {
      color: var(--accent-hover);
      text-decoration: underline;
      text-underline-offset: 2px;
    }
    .home-sale-summary {
      border: 1px solid var(--border);
      border-radius: var(--radius-control);
      overflow: hidden;
      background: var(--surface);
    }
    .home-sale-summary .stat-strip {
      border: none;
      border-radius: 0;
    }
    .sale-move-context {
      display: flex;
      flex-wrap: wrap;
      gap: 4px 14px;
      padding: 8px 12px;
      border-top: 1px solid var(--border);
      background: var(--surface);
      font-size: 0.76rem;
      color: var(--text-secondary);
      font-variant-numeric: tabular-nums lining-nums;
    }
    .sale-context-item {
      white-space: nowrap;
    }
    .callout-danger.summary-notice {
      align-items: center;
      flex-wrap: wrap;
      justify-content: space-between;
      gap: 10px 12px;
    }
    .callout-danger .notice-title {
      color: var(--error-text);
    }
    .loan-split {
      display: flex;
      flex-direction: column;
      gap: 6px;
      padding: 10px 12px;
      border-top: 1px solid var(--border);
      background: var(--surface);
    }
    .loan-split-caption {
      font-size: 0.78rem;
      color: var(--text-muted);
      font-variant-numeric: tabular-nums lining-nums;
      min-height: 1.4em;
    }
    .notice-main {
      display: flex;
      align-items: flex-start;
      gap: 8px;
      flex: 1 1 220px;
      min-width: 0;
    }
    .notice-body {
      min-width: 0;
    }
    .notice-title {
      color: var(--warn-title);
      font-weight: 600;
    }
    .notice-actions {
      display: flex;
      align-items: center;
      gap: 6px;
      flex-shrink: 0;
      margin-left: auto;
    }
    .summary-footer-slot {
      margin-top: auto;
    }
    .summary-footer-slot > .slot-item {
      align-self: stretch;
    }
    .summary-notice {
      margin-top: 0;
    }
    .results-card {
      padding: 20px;
      margin-top: 20px;
    }
    .results-header {
      display: flex;
      align-items: flex-end;
      justify-content: space-between;
      flex-wrap: wrap;
      gap: 10px 20px;
      margin-bottom: 14px;
    }
    .results-title-group {
      display: flex;
      flex-direction: column;
      gap: 3px;
    }
    .results-title {
      margin: 0;
      font-size: 1rem;
      font-weight: 600;
      letter-spacing: -0.015em;
      color: var(--text);
    }
    .results-subtitle {
      font-size: 0.8125rem;
      color: var(--text-muted);
      font-variant-numeric: tabular-nums lining-nums;
      min-height: 1.45em;
    }
    .chart-legend {
      display: flex;
      flex-wrap: wrap;
      gap: 6px 16px;
      font-size: 0.78rem;
      color: var(--text-secondary);
    }
    .chart-legend-item {
      display: inline-flex;
      align-items: center;
      gap: 6px;
      white-space: nowrap;
      transition: opacity var(--dur-base) var(--ease-out);
    }
    .chart-legend-item.is-inactive {
      opacity: 0.4;
    }
    .milestone-banner {
      margin-top: 14px;
      margin-bottom: 0;
      min-height: 40px;
      align-items: center;
      transition:
        background-color var(--dur-base) ease,
        border-color var(--dur-base) ease,
        color var(--dur-base) ease;
    }
    .milestone-banner.is-neutral {
      background: var(--surface-subtle);
      border-color: var(--border);
      color: var(--text-muted);
    }
    .milestone-banner.is-neutral .callout-icon {
      color: var(--text-muted);
    }
    .amort-workspace {
      display: grid;
      grid-template-columns: minmax(0, 1.75fr) minmax(272px, 336px);
      gap: 20px;
      align-items: start;
    }
    .amort-chart-col {
      min-width: 0;
    }
    .chart-readout {
      display: grid;
      grid-template-columns: 0.72fr 0.95fr 1.38fr 1fr 0.95fr;
      gap: 4px 10px;
      padding: 8px 12px;
      margin-bottom: 10px;
      border-radius: var(--radius-control);
      background: var(--surface-subtle);
      border: 1px solid var(--border);
      font-variant-numeric: tabular-nums lining-nums;
    }
    .readout-cell {
      min-width: 0;
      display: flex;
      flex-direction: column;
      gap: 1px;
      transition: opacity var(--dur-base) var(--ease-out);
    }
    .readout-cell.is-inactive {
      opacity: 0.48;
    }
    .readout-label {
      display: inline-flex;
      align-items: center;
      gap: 5px;
      font-size: 0.68rem;
      font-weight: 600;
      text-transform: uppercase;
      letter-spacing: 0.03em;
      color: var(--text-muted);
      white-space: nowrap;
    }
    .readout-val {
      font-size: 0.8rem;
      font-weight: 600;
      color: var(--text);
      white-space: nowrap;
      overflow: hidden;
      text-overflow: ellipsis;
    }
    .chart-wrap {
      width: 100%;
    }
    .amort-svg {
      display: block;
      width: 100%;
      height: auto;
      cursor: crosshair;
      border-radius: var(--radius-control);
      touch-action: pan-y;
    }
    .amort-svg.is-static {
      cursor: default;
    }
    .svg-fade-layer {
      opacity: 0;
      transition: opacity var(--dur-base) var(--ease-out);
    }
    .svg-fade-layer.is-visible {
      opacity: 1;
    }
    .amort-extra-col {
      background: var(--surface-subtle);
      border: 1px solid var(--border);
      border-radius: var(--radius-control);
      padding: 14px;
      min-width: 0;
    }
    .extra-payment-form {
      display: flex;
      flex-direction: column;
      gap: 8px;
    }
    .extra-actions {
      display: grid;
      grid-template-columns: 1fr 78px;
      gap: 8px;
      margin-top: 2px;
    }
    .extra-status-slot {
      margin-top: 10px;
      min-height: 40px;
    }
    .extra-error {
      margin-top: 0;
    }
    .savings-strip {
      margin-top: 12px;
      grid-template-columns: 1fr;
    }
    .savings-strip .stat-cell {
      background: var(--surface);
    }
    .savings-strip.is-idle .metric-value {
      color: var(--text-muted);
    }
    .schedule-details {
      border-top: 1px solid var(--border);
      margin-top: 18px;
      padding-top: 14px;
    }
    .schedule-summary {
      display: flex;
      align-items: center;
      justify-content: space-between;
      gap: 10px;
      cursor: pointer;
      font-weight: 600;
      font-size: 0.875rem;
      color: var(--text);
      list-style: none;
      padding: 2px 0;
      border-radius: var(--radius-inner);
    }
    .schedule-summary::-webkit-details-marker {
      display: none;
    }
    .schedule-summary-left {
      display: inline-flex;
      align-items: center;
      gap: 6px;
    }
    .schedule-chevron {
      display: block;
      color: var(--text-muted);
      transition: transform 0.14s ease, color 0.14s ease;
    }
    .schedule-details[open] .schedule-chevron {
      transform: rotate(90deg);
      color: var(--accent);
    }
    .schedule-meta {
      font-weight: 500;
      font-size: 0.8rem;
      color: var(--text-muted);
      font-variant-numeric: tabular-nums lining-nums;
    }
    .schedule-body {
      margin-top: 12px;
    }
    .schedule-controls {
      display: flex;
      flex-wrap: wrap;
      align-items: center;
      justify-content: space-between;
      gap: 10px;
      margin-bottom: 10px;
    }
    .schedule-toggle {
      width: 184px;
    }
    .schedule-table-wrap {
      max-height: 340px;
      overflow: auto;
      border: 1px solid var(--border);
      border-radius: var(--radius-control);
    }
    .schedule-table {
      width: 100%;
      border-collapse: collapse;
      font-size: 0.8125rem;
      font-variant-numeric: tabular-nums lining-nums;
    }
    .schedule-table thead th {
      position: sticky;
      top: 0;
      background: var(--surface-subtle);
      color: var(--text-muted);
      font-size: 0.72rem;
      font-weight: 600;
      text-transform: uppercase;
      letter-spacing: 0.04em;
      text-align: right;
      padding: 9px 12px;
      border-bottom: 1px solid var(--border);
      white-space: nowrap;
    }
    .schedule-table thead th:first-child,
    .schedule-table tbody td:first-child {
      text-align: left;
    }
    .schedule-table tbody td {
      text-align: right;
      padding: 8px 12px;
      border-bottom: 1px solid var(--border);
      color: var(--text);
      white-space: nowrap;
    }
    .schedule-table tbody tr:nth-child(even) {
      background: var(--surface-zebra);
    }
    .schedule-table tbody tr:last-child td {
      border-bottom: none;
    }
    .schedule-empty-row td {
      text-align: center !important;
      color: var(--text-muted);
      padding: 14px 12px;
    }
    @keyframes calmSettle {
      from { opacity: 0.55; }
      to { opacity: 1; }
    }
    .value-updated {
      animation: calmSettle 180ms var(--ease-out);
    }
    .schedule-details[open] .schedule-body {
      animation: calmSettle 160ms var(--ease-out);
    }
    .guide-card {
      max-width: 760px;
      margin: 0 auto;
      padding: 28px 32px;
      color: var(--text-secondary);
      line-height: 1.6;
    }
    .guide-card h1 {
      margin: 0 0 12px;
      font-size: 1.5rem;
      font-weight: 700;
      line-height: 1.2;
      letter-spacing: -0.025em;
      color: var(--text);
    }
    .guide-card h2 {
      margin: 26px 0 10px;
      padding-bottom: 6px;
      border-bottom: 1px solid var(--border);
      font-size: 1.125rem;
      font-weight: 600;
      letter-spacing: -0.015em;
      color: var(--text);
    }
    .guide-card h3 {
      margin: 18px 0 6px;
      font-size: 0.95rem;
      font-weight: 600;
      color: var(--text);
    }
    .guide-card h4 {
      margin: 14px 0 6px;
      font-size: 0.875rem;
      font-weight: 600;
      color: var(--text);
    }
    .guide-card p {
      margin: 0 0 12px;
    }
    .guide-card ul,
    .guide-card ol {
      margin: 0 0 14px;
      padding-left: 22px;
    }
    .guide-card li {
      margin-bottom: 6px;
    }
    .guide-card strong {
      color: var(--text);
      font-weight: 600;
    }
    .guide-card code {
      font-family: var(--font-mono);
      font-size: 0.84em;
      background: var(--surface-subtle);
      border: 1px solid var(--border);
      border-radius: var(--radius-inner);
      padding: 1px 5px;
      color: var(--text);
    }
    .guide-card a {
      color: var(--accent);
      text-decoration: underline;
      text-underline-offset: 2px;
    }
    .guide-card a:hover {
      color: var(--accent-hover);
    }
    @media (max-width: 899px) {
      .topbar-inner {
        padding: 0 16px;
      }
      .content {
        padding: 16px 16px 28px;
      }
      .calculator-workspace {
        grid-template-columns: 1fr;
        gap: 16px;
      }
      .amort-workspace {
        grid-template-columns: 1fr;
        gap: 16px;
      }
      .savings-strip {
        grid-template-columns: repeat(3, minmax(0, 1fr));
      }
      .results-header {
        align-items: flex-start;
      }
      .status-jump-btn {
        display: inline-flex;
      }
    }
    @media (max-width: 639px) {
      .chart-readout {
        grid-template-columns: repeat(2, minmax(0, 1fr));
        gap: 8px 12px;
      }
      .readout-cell-year {
        grid-column: 1 / -1;
        flex-direction: row;
        align-items: baseline;
        gap: 6px;
      }
    }
    @media (max-width: 559px) {
      .topbar-inner {
        height: 48px;
        padding: 0 12px;
      }
      .brand-icon {
        width: 24px;
        height: 24px;
      }
      .nav-button {
        padding: 0 10px;
        font-size: 0.8125rem;
      }
      .content {
        padding: 12px 12px 24px;
      }
      .form-card,
      .summary-card,
      .results-card {
        padding: 16px;
      }
      .guide-card {
        padding: 20px 16px;
      }
      .form-grid {
        grid-template-columns: 1fr;
        gap: 12px;
      }
      .form-actions {
        grid-template-columns: 1fr 1fr;
      }
      .summary-hero {
        flex-direction: column;
        align-items: flex-start;
        gap: 6px;
      }
      .breakdown-legend {
        min-height: 64px;
      }
      .savings-strip {
        grid-template-columns: 1fr;
      }
      .schedule-summary {
        flex-direction: column;
        align-items: flex-start;
        gap: 2px;
      }
      .schedule-toggle {
        width: 100%;
      }
      .schedule-table {
        font-size: 0.78rem;
      }
      .schedule-table thead th,
      .schedule-table tbody td {
        padding: 6px 8px;
      }
    }
    @media (max-width: 419px) {
      .summary-metrics,
      .sale-waterfall-strip {
        grid-template-columns: 1fr;
      }
      .mode-toggle .seg-option {
        font-size: 0.76rem;
        padding: 0 6px;
      }
    }
    @media (prefers-reduced-motion: reduce) {
      *,
      *::before,
      *::after {
        animation-duration: 0.001ms !important;
        animation-iteration-count: 1 !important;
        transition-duration: 0.001ms !important;
        transition-delay: 0s !important;
        scroll-behavior: auto !important;
      }
    }
"""


_PAGE_SCRIPT = r"""
    const form = document.getElementById("calculatorForm");
    const formFields = document.getElementById("calculatorFormFields");
    const formStatusNormal = document.getElementById("formStatusNormal");
    const formStatusText = document.getElementById("formStatusText");
    const jumpToSummaryBtn = document.getElementById("jumpToSummaryBtn");
    const errorBanner = document.getElementById("errorBanner");
    const errorBannerText = document.getElementById("errorBannerText");
    const pmiNotice = document.getElementById("pmiNotice");
    const pmiNoticeMessage = document.getElementById("pmiNoticeMessage");
    const pmiNoticeAnnouncer = document.getElementById("pmiNoticeAnnouncer");
    const pmiNoticeUseVaBtn = document.getElementById("pmiNoticeUseVaBtn");
    const pmiNoticeDismissBtn = document.getElementById("pmiNoticeDismissBtn");
    const saleNotice = document.getElementById("saleNotice");
    const saleNoticeTitle = document.getElementById("saleNoticeTitle");
    const saleNoticeMessage = document.getElementById("saleNoticeMessage");
    const saleNoticeActions = document.getElementById("saleNoticeActions");
    const saleNoticeUseProceedsBtn = document.getElementById("saleNoticeUseProceedsBtn");
    const saleNoticeUseVaBtn = document.getElementById("saleNoticeUseVaBtn");
    const sellingHomeSwitch = document.getElementById("sellingHomeSwitch");
    const homeSalePanel = document.getElementById("homeSalePanel");
    const salePriceInput = document.getElementById("salePrice");
    const mortgagePayoffInput = document.getElementById("mortgagePayoff");
    const currentMonthlyPaymentInput = document.getElementById("currentMonthlyPayment");
    const sellingCostPercentInput = document.getElementById("sellingCostPercent");
    const buyerClosingCostPercentInput = document.getElementById("buyerClosingCostPercent");
    const cashReserveInput = document.getElementById("cashReserve");
    const additionalCashInput = document.getElementById("additionalCash");
    const homeSaleInputs = [
      salePriceInput,
      mortgagePayoffInput,
      currentMonthlyPaymentInput,
      sellingCostPercentInput,
      buyerClosingCostPercentInput,
      cashReserveInput,
      additionalCashInput,
    ];
    const downPaymentLabel = document.getElementById("downPaymentLabel");
    const downPaymentControl = document.getElementById("downPaymentControl");
    const useProceedsToggleWrap = document.getElementById("useProceedsToggleWrap");
    const useSaleProceedsCheckbox = document.getElementById("useSaleProceedsCheckbox");
    const heroSubRow = document.getElementById("heroSubRow");
    const paymentDeltaBadge = document.getElementById("paymentDeltaBadge");
    const handoffPriceBtn = document.getElementById("handoffPriceBtn");
    const homeSaleSummary = document.getElementById("homeSaleSummary");
    const saleNetProceedsEl = document.getElementById("saleNetProceeds");
    const saleNetProceedsSubEl = document.getElementById("saleNetProceedsSub");
    const saleCashToCloseEl = document.getElementById("saleCashToClose");
    const saleCashToCloseSubEl = document.getElementById("saleCashToCloseSub");
    const saleCashOutcomeLabelEl = document.getElementById("saleCashOutcomeLabel");
    const saleCashOutcomeEl = document.getElementById("saleCashOutcome");
    const saleCashOutcomeSubEl = document.getElementById("saleCashOutcomeSub");
    const saleMoveContextEl = document.getElementById("saleMoveContext");
    const calculatorPage = document.getElementById("calculatorPage");
    const guidePage = document.getElementById("guidePage");
    const calculatorNavButton = document.getElementById("calculatorNavButton");
    const guideNavButton = document.getElementById("guideNavButton");
    const resetButton = document.getElementById("resetButton");
    const summaryCard = document.getElementById("summaryCard");
    const summaryEmptyState = document.getElementById("summaryEmptyState");
    const heroLabel = document.getElementById("heroLabel");
    const heroValue = document.getElementById("heroValue");
    const downPaymentHeader = document.getElementById("downPaymentHeader");
    const totalCostEl = document.getElementById("totalCost");
    const principalEl = document.getElementById("principal");
    const interestEl = document.getElementById("interest");
    const monthlyBreakdownContext = document.getElementById("monthlyBreakdownContext");
    const monthlyBreakdownBar = document.getElementById("monthlyBreakdownBar");
    const monthlyBreakdownLegend = document.getElementById("monthlyBreakdownLegend");
    const loanSplitBar = document.getElementById("loanSplitBar");
    const loanSplitCaption = document.getElementById("loanSplitCaption");
    const amortizationSubtitle = document.getElementById("amortizationSubtitle");
    const pmiDropoffBanner = document.getElementById("pmiDropoffBanner");
    const pmiDropoffText = document.getElementById("pmiDropoffText");
    const accelLegendItem = document.getElementById("accelLegendItem");
    const readoutYearVal = document.getElementById("readoutYearVal");
    const readoutBalanceVal = document.getElementById("readoutBalanceVal");
    const readoutEquityVal = document.getElementById("readoutEquityVal");
    const readoutInterestVal = document.getElementById("readoutInterestVal");
    const readoutAccelCell = document.getElementById("readoutAccelCell");
    const readoutAccelVal = document.getElementById("readoutAccelVal");
    const amortizationChart = document.getElementById("amortizationChart");
    const amortChartDesc = document.getElementById("amortChartDesc");
    const amortGridLayer = document.getElementById("amortGridLayer");
    const amortBaseSeriesLayer = document.getElementById("amortBaseSeriesLayer");
    const amortAccelSeriesLayer = document.getElementById("amortAccelSeriesLayer");
    const amortCursorLayer = document.getElementById("amortCursorLayer");
    const extraPaymentForm = document.getElementById("extraPaymentForm");
    const extraMonthlyLabel = document.getElementById("extraMonthlyLabel");
    const extraMonthlyControl = document.getElementById("extraMonthlyControl");
    const extraMonthlyPrincipalInput = document.getElementById("extraMonthlyPrincipal");
    const extraMonthlyUnit = document.getElementById("extraMonthlyUnit");
    const applyExtraButton = document.getElementById("applyExtraButton");
    const clearExtraButton = document.getElementById("clearExtraButton");
    const extraStatusNote = document.getElementById("extraStatusNote");
    const extraPaymentError = document.getElementById("extraPaymentError");
    const extraPaymentErrorText = document.getElementById("extraPaymentErrorText");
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
    const loanTermSwitch = document.getElementById("loanTermSwitch");
    const loanTermRadios = Array.from(loanTermSwitch.querySelectorAll('[role="radio"]'));
    const downPaymentInput = document.getElementById("downPayment");
    const downPaymentUnitSwitch = document.getElementById("downPaymentUnitSwitch");
    const downPaymentUnitRadios = Array.from(
      downPaymentUnitSwitch.querySelectorAll('[role="radio"]')
    );
    const loanTermSelect = document.getElementById("loanTerm");
    const pmiLabel = document.getElementById("pmiLabel");
    const pmiControl = document.getElementById("pmiControl");
    const pmiInput = document.getElementById("pmi");
    const pmiUnit = document.getElementById("pmiUnit");
    const affordabilityRow = [
      document.getElementById("monthlyPaymentField"),
      document.getElementById("monthlyPaymentLabel"),
      monthlyPaymentInput,
      document.getElementById("monthlyPaymentUnit"),
    ];
    const paymentRow = [
      document.getElementById("homePriceField"),
      document.getElementById("homePriceLabel"),
      homePriceInput,
      document.getElementById("homePriceUnit"),
    ];

    const formTextInputs = Array.from(form.querySelectorAll('input[type="text"]'));
    const numericInputs = [...formTextInputs, extraMonthlyPrincipalInput];
    const validPartialNumber = /^\d*(\.\d*)?$/;
    const SVG_NS = "http://www.w3.org/2000/svg";
    const CHART_BOX = { width: 640, height: 230, left: 62, right: 18, top: 16, bottom: 32 };
    const INITIAL_PAYLOAD = {
      mode: "affordability",
      monthly_payment: "",
      down_payment: "",
      down_payment_unit: "dollars",
      interest_rate: "",
      loan_term: DEFAULT_LOAN_TERM,
      property_tax: "",
      house_insurance: "",
      hoa_monthly: "",
      pmi: "",
      loan_type: "conventional",
    };

    function readCssVar(name, fallback) {
      const value = getComputedStyle(document.documentElement)
        .getPropertyValue(name)
        .trim();
      return value || fallback;
    }

    const THEME = {
      vizPi: readCssVar("--viz-pi", "#1E3A5F"),
      vizTax: readCssVar("--viz-tax", "#2A7B9B"),
      vizInsurance: readCssVar("--viz-insurance", "#6E55B8"),
      vizHoa: readCssVar("--viz-hoa", "#BD7210"),
      vizPmi: readCssVar("--viz-pmi", "#B83B5E"),
      vizBalance: readCssVar("--viz-balance", "#111827"),
      vizPrincipal: readCssVar("--viz-principal", "#0F6B63"),
      vizInterest: readCssVar("--viz-interest", "#B84F11"),
      vizAccelerated: readCssVar("--viz-accelerated", "#2459C7"),
      vizMilestone: readCssVar("--viz-milestone", "#9A5B0A"),
      vizGrid: readCssVar("--viz-grid", "#ECEFF4"),
      vizAxis: readCssVar("--viz-axis", "#98A2B3"),
      vizCursor: readCssVar("--viz-cursor", "#647084"),
      textMuted: readCssVar("--text-muted", "#5C6675"),
      surface: readCssVar("--surface", "#FFFFFF"),
    };

    const BREAKDOWN_PARTS = [
      ["principal_and_interest", "P&I", THEME.vizPi],
      ["property_tax", "Tax", THEME.vizTax],
      ["house_insurance", "Insurance", THEME.vizInsurance],
      ["hoa", "HOA", THEME.vizHoa],
      ["pmi", "PMI", THEME.vizPmi],
    ];

    const breakdownSegments = new Map();
    for (const [key, , color] of BREAKDOWN_PARTS) {
      let segment = monthlyBreakdownBar.querySelector(`[data-part="${key}"]`);
      if (!segment) {
        segment = document.createElement("span");
        segment.className = "stacked-segment";
        segment.dataset.part = key;
        monthlyBreakdownBar.appendChild(segment);
      }
      segment.style.background = color;
      breakdownSegments.set(key, segment);
    }

    const loanSplitSegments = {
      principal: loanSplitBar.querySelector('[data-split="principal"]'),
      interest: loanSplitBar.querySelector('[data-split="interest"]'),
    };
    if (loanSplitSegments.principal) {
      loanSplitSegments.principal.style.background = THEME.vizPrincipal;
    }
    if (loanSplitSegments.interest) {
      loanSplitSegments.interest.style.background = THEME.vizInterest;
    }

    let activeMode = "affordability";
    let activeDownPaymentUnit = "dollars";
    let activeLoanType = "conventional";
    let activeLoanTerm = DEFAULT_LOAN_TERM;
    let isSellingHome = false;
    let useSaleProceeds = true;
    const downPaymentDrafts = { dollars: "", percent: "" };
    const homeSaleDrafts = {
      salePrice: "",
      mortgagePayoff: "",
      currentMonthlyPayment: "",
      sellingCostPercent: "",
      buyerClosingCostPercent: "",
      cashReserve: "",
      additionalCash: "",
    };
    let conventionalPmiDraft = "";
    let pmiNoticeDismissed = false;
    let isShowingInitialDefault = true;
    let lastAnnouncedPmi = "";
    let lastCalculatedPayload = null;
    let latestState = null;
    let calcRequestSeq = 0;
    let activeScheduleGranularity = "yearly";
    let activeScheduleSeries = "baseline";
    let activeChartYear = null;
    let activeChartLayout = null;

    function formatCurrency(value) {
      return "$" + Number(value).toLocaleString("en-US");
    }

    function formatSignedCurrency(value, { alwaysSign = false } = {}) {
      const num = Number(value);
      if (num < 0) {
        return `-${formatCurrency(Math.abs(num))}`;
      }
      if (alwaysSign && num > 0) {
        return `+${formatCurrency(num)}`;
      }
      return formatCurrency(num);
    }

    function formatCompactCurrency(value) {
      const num = Number(value);
      if (num === 0) {
        return "$0";
      }
      const sign = num < 0 ? "-" : "";
      const absNum = Math.abs(num);
      const scales = [
        [1e12, "T"],
        [1e9, "B"],
        [1e6, "M"],
        [1e3, "k"],
      ];
      for (const [threshold, suffix] of scales) {
        if (absNum >= threshold) {
          const scaled = (absNum / threshold).toFixed(1).replace(/\.0$/, "");
          return `${sign}$${scaled}${suffix}`;
        }
      }
      return `${sign}$${Math.round(absNum).toLocaleString("en-US")}`;
    }

    function sanitizeNumericDraft(raw) {
      return String(raw).replace(/[$,\s]/g, "");
    }

    function formatDuration(totalMonths) {
      const months = Math.max(0, Math.round(Number(totalMonths)));
      if (months === 0) {
        return "0 mos";
      }
      const yrs = Math.floor(months / 12);
      const rem = months % 12;
      const parts = [];
      if (yrs > 0) {
        parts.push(yrs === 1 ? "1 yr" : `${yrs} yrs`);
      }
      if (rem > 0) {
        parts.push(rem === 1 ? "1 mo" : `${rem} mos`);
      }
      return parts.join(" ");
    }

    function formatMilestoneMonth(month) {
      return `${formatDuration(month)} (Mo ${month})`;
    }

    function formatHeroValue(mode, amount) {
      return mode === "payment"
        ? formatCurrency(amount) + "/mo"
        : formatCurrency(amount);
    }

    function triggerCalmSettle(el) {
      el.classList.remove("value-updated");
      void el.offsetWidth;
      el.classList.add("value-updated");
      el.addEventListener("animationend", () => el.classList.remove("value-updated"), {
        once: true,
      });
    }

    function setMetricText(el, nextText, animate) {
      if (el.textContent === nextText) {
        return;
      }
      el.textContent = nextText;
      if (animate) {
        triggerCalmSettle(el);
      }
    }

    function setSlotLayerVisible(el, visible) {
      el.classList.toggle("is-hidden-slot", !visible);
      if (visible) {
        el.removeAttribute("aria-hidden");
        el.inert = false;
      } else {
        el.setAttribute("aria-hidden", "true");
        el.inert = true;
      }
    }

    function setStatusSlot(normalEl, alertEl, alertTextEl, errorMessage) {
      if (!errorMessage) {
        alertTextEl.textContent = "";
        alertEl.classList.add("is-hidden-slot");
        setSlotLayerVisible(normalEl, true);
        return;
      }
      if (normalEl.contains(document.activeElement)) {
        const fallbackFocus =
          activeMode === "payment" ? homePriceInput : monthlyPaymentInput;
        fallbackFocus.focus();
      }
      setSlotLayerVisible(normalEl, false);
      alertTextEl.textContent = errorMessage;
      alertEl.classList.remove("is-hidden-slot");
    }

    function setFormStatus(message, canJump) {
      formStatusText.textContent = message;
      jumpToSummaryBtn.disabled = !canJump;
    }

    function showError(message) {
      setStatusSlot(formStatusNormal, errorBanner, errorBannerText, message);
    }

    function showExtraError(message) {
      setStatusSlot(extraStatusNote, extraPaymentError, extraPaymentErrorText, message);
    }

    function buildSummaryStatusText(state, { isInitial, dismissed }) {
      if (isInitial) {
        return "Showing default assumptions. Edit any field and select Calculate to update.";
      }
      if (dismissed) {
        return "PMI notice dismissed for this estimate.";
      }
      if (state.home_sale && state.home_price > 0) {
        const hs = state.home_sale;
        const dpText =
          hs.down_payment_percent !== null ? `${hs.down_payment_percent}%` : "0%";
        if (state.total_principal === 0) {
          return `Sale proceeds cover the purchase and closing costs in full with ${formatCurrency(hs.cash_left_after_closing)} left over.`;
        }
        return `Sale proceeds cover your ${dpText} down payment and closing costs with ${formatCurrency(hs.cash_left_after_closing)} left after closing.`;
      }
      if (state.home_price === 0) {
        return "No housing cost estimated for $0 inputs.";
      }
      if (state.total_principal === 0) {
        return "No financed loan. Paid in full at closing.";
      }
      if (state.loan_type === "va") {
        return "VA loan active. Private Mortgage Insurance does not apply.";
      }
      if (state.monthly_breakdown && Number(state.monthly_breakdown.pmi || 0) > 0) {
        return "Estimated PMI is included in the monthly breakdown. See drop-off milestones below.";
      }
      if (state.down_payment_percent !== null && Number(state.down_payment_percent) >= 20) {
        return "Down payment is 20% or more. Conventional PMI is typically not required.";
      }
      return "Estimate updated for your current loan assumptions.";
    }

    function setSummaryFooter({
      showNotice = false,
      warningMessage = "",
      saleAlert = null,
      fallbackText = "",
      announce = false,
    }) {
      const preservedWarning = warningMessage || DEFAULT_PMI_WARNING;
      if (pmiNoticeMessage.textContent !== preservedWarning) {
        pmiNoticeMessage.textContent = preservedWarning;
      }

      const showSaleAlert = Boolean(saleAlert);
      const showPmi = !showSaleAlert && Boolean(showNotice);

      if (!showPmi && pmiNotice.contains(document.activeElement)) {
        const fallbackFocus =
          activeMode === "payment" ? homePriceInput : monthlyPaymentInput;
        fallbackFocus.focus();
      }
      if (!showSaleAlert && saleNotice.contains(document.activeElement)) {
        const fallbackFocus =
          activeMode === "payment" ? homePriceInput : monthlyPaymentInput;
        fallbackFocus.focus();
      }

      if (showSaleAlert) {
        const wasHidden = saleNotice.classList.contains("is-hidden-slot");
        saleNotice.classList.toggle("callout-danger", saleAlert.severity === "danger");
        saleNotice.classList.toggle("callout-warn", saleAlert.severity !== "danger");
        saleNoticeTitle.textContent = saleAlert.title;
        saleNoticeMessage.textContent = saleAlert.message;
        saleNoticeUseProceedsBtn.classList.toggle("hidden", !saleAlert.canUseProceeds);
        saleNoticeUseVaBtn.classList.toggle("hidden", !saleAlert.canUseVa);
        saleNoticeActions.classList.toggle(
          "hidden",
          !saleAlert.canUseProceeds && !saleAlert.canUseVa
        );
        setSlotLayerVisible(summaryEmptyState, false);
        setSlotLayerVisible(pmiNotice, false);
        setSlotLayerVisible(saleNotice, true);
        const fullAnnouncement = `${saleAlert.title} ${saleAlert.message}`;
        if (announce && (wasHidden || lastAnnouncedPmi !== fullAnnouncement)) {
          pmiNoticeAnnouncer.textContent = fullAnnouncement;
          lastAnnouncedPmi = fullAnnouncement;
        }
        return;
      }

      setSlotLayerVisible(saleNotice, false);

      if (showPmi) {
        const wasHidden = pmiNotice.classList.contains("is-hidden-slot");
        setSlotLayerVisible(summaryEmptyState, false);
        setSlotLayerVisible(pmiNotice, true);
        if (announce && (wasHidden || lastAnnouncedPmi !== preservedWarning)) {
          pmiNoticeAnnouncer.textContent = preservedWarning;
          lastAnnouncedPmi = preservedWarning;
        }
        return;
      }

      setSlotLayerVisible(pmiNotice, false);
      pmiNoticeAnnouncer.textContent = "";
      lastAnnouncedPmi = "";
      summaryEmptyState.textContent = fallbackText;
      setSlotLayerVisible(summaryEmptyState, true);
    }

    function buildSaleAlert(state) {
      const hs = state.home_sale;
      if (!hs) {
        return null;
      }
      const pmiSuffix = state.pmi_warning
        ? " Conventional PMI also typically applies below 20% down."
        : "";
      const canUseProceeds = hs.down_payment_source === "custom";
      const canUseVa = Boolean(state.pmi_warning);
      const limitNote =
        hs.cash_limited_max_price !== null
          ? ` At ${hs.down_payment_percent}% down, available cash supports up to ${formatCurrency(hs.cash_limited_max_price)}.`
          : "";

      if (hs.net_sale_proceeds < 0) {
        const gap = formatCurrency(Math.abs(hs.net_sale_proceeds));
        const totalNeed = formatCurrency(hs.cash_shortfall);
        const msg =
          hs.cash_shortfall > 0
            ? `Payoff and selling costs exceed the sale price by ${gap}. You need ${totalNeed} in cash to close both transactions.${limitNote}${pmiSuffix}`
            : `Payoff and selling costs exceed the sale price by ${gap}, covered by your additional cash.${pmiSuffix}`;
        return {
          severity: "danger",
          title: "Underwater Sale:",
          message: msg,
          canUseProceeds: canUseProceeds && hs.cash_shortfall > 0,
          canUseVa,
        };
      }

      if (hs.cash_shortfall > 0) {
        return {
          severity: "warn",
          title: "Cash Shortfall:",
          message: `You need ${formatCurrency(hs.cash_shortfall)} more in cash to cover down payment and closing costs.${limitNote}${pmiSuffix}`,
          canUseProceeds,
          canUseVa,
        };
      }

      if (hs.reserve_shortfall > 0) {
        return {
          severity: "warn",
          title: "Reserve Shortfall:",
          message: `${formatCurrency(hs.cash_left_after_closing)} remains after closing, ${formatCurrency(hs.reserve_shortfall)} below your ${formatCurrency(hs.cash_reserve_target)} reserve goal.${limitNote}${pmiSuffix}`,
          canUseProceeds,
          canUseVa,
        };
      }

      return null;
    }

    function renderHomeSaleSummary(state, animate) {
      const hs = state.home_sale;
      const showHandoff = state.mode === "affordability" && Number(state.home_price) > 0;
      if (showHandoff) {
        handoffPriceBtn.textContent = `Test ${formatCurrency(state.home_price)} in Monthly Payment \u2192`;
        handoffPriceBtn.classList.remove("hidden");
      } else {
        handoffPriceBtn.classList.add("hidden");
      }

      if (!hs) {
        paymentDeltaBadge.classList.add("hidden");
        homeSaleSummary.classList.add("hidden");
        heroSubRow.classList.toggle("hidden", !showHandoff);
        return;
      }

      const showDelta = hs.monthly_payment_delta !== null && hs.current_monthly_payment !== null;
      if (showDelta) {
        const delta = Number(hs.monthly_payment_delta);
        const annual = Number(hs.annual_payment_delta);
        const currentText = formatCurrency(hs.current_monthly_payment);
        paymentDeltaBadge.classList.remove("delta-savings", "delta-increase");
        if (delta === 0) {
          paymentDeltaBadge.textContent = `Same as current ${currentText}/mo`;
        } else if (delta < 0) {
          paymentDeltaBadge.classList.add("delta-savings");
          paymentDeltaBadge.textContent = `-${formatCurrency(Math.abs(delta))}/mo (-${formatCurrency(Math.abs(annual))}/yr) vs. current ${currentText}/mo`;
        } else {
          paymentDeltaBadge.classList.add("delta-increase");
          paymentDeltaBadge.textContent = `+${formatCurrency(delta)}/mo (+${formatCurrency(annual)}/yr) vs. current ${currentText}/mo`;
        }
        paymentDeltaBadge.classList.remove("hidden");
      } else {
        paymentDeltaBadge.classList.add("hidden");
      }
      heroSubRow.classList.toggle("hidden", !showDelta && !showHandoff);

      homeSaleSummary.classList.remove("hidden");
      setMetricText(saleNetProceedsEl, formatSignedCurrency(hs.net_sale_proceeds), animate);
      saleNetProceedsEl.classList.toggle("metric-danger", hs.net_sale_proceeds < 0);
      let proceedsSub = `${formatCompactCurrency(hs.sale_price)} \u2212 ${formatCompactCurrency(hs.mortgage_payoff)} \u2212 ${formatCompactCurrency(hs.selling_costs)} (${hs.selling_cost_percent}%)`;
      if (hs.additional_cash > 0) {
        proceedsSub += ` + ${formatCompactCurrency(hs.additional_cash)} added`;
      }
      saleNetProceedsSubEl.textContent = proceedsSub;

      setMetricText(saleCashToCloseEl, formatCurrency(hs.total_cash_to_close), animate);
      saleCashToCloseSubEl.textContent =
        `${formatCompactCurrency(hs.down_payment_applied)} down + ${formatCompactCurrency(hs.buyer_closing_costs)} (${hs.buyer_closing_cost_percent}%)`;

      saleCashOutcomeEl.classList.remove("metric-positive", "metric-danger", "metric-warn");
      if (hs.cash_shortfall > 0) {
        saleCashOutcomeLabelEl.textContent = "Cash Needed";
        setMetricText(saleCashOutcomeEl, `-${formatCurrency(hs.cash_shortfall)}`, animate);
        saleCashOutcomeEl.classList.add("metric-danger");
        saleCashOutcomeSubEl.textContent =
          hs.net_sale_proceeds < 0 ? "Sale & closing shortfall" : "Short at closing";
      } else if (hs.reserve_shortfall > 0) {
        saleCashOutcomeLabelEl.textContent = "Cash Left Over";
        setMetricText(saleCashOutcomeEl, formatCurrency(hs.cash_left_after_closing), animate);
        saleCashOutcomeEl.classList.add("metric-warn");
        saleCashOutcomeSubEl.textContent =
          `${formatCompactCurrency(hs.reserve_shortfall)} below ${formatCompactCurrency(hs.cash_reserve_target)} reserve`;
      } else {
        saleCashOutcomeLabelEl.textContent = "Cash Left Over";
        setMetricText(saleCashOutcomeEl, formatCurrency(hs.cash_left_after_closing), animate);
        saleCashOutcomeEl.classList.add("metric-positive");
        if (hs.cash_reserve_target > 0 && hs.excess_cash_above_reserve > 0) {
          saleCashOutcomeSubEl.textContent =
            `${formatCompactCurrency(hs.cash_reserve_target)} reserve + ${formatCompactCurrency(hs.excess_cash_above_reserve)} extra`;
        } else if (hs.cash_reserve_target > 0) {
          saleCashOutcomeSubEl.textContent = `Meets ${formatCompactCurrency(hs.cash_reserve_target)} reserve`;
        } else {
          saleCashOutcomeSubEl.textContent = "After down & closing";
        }
      }

      saleMoveContextEl.replaceChildren();
      const contextItems = [
        `Switching costs: ${formatCurrency(hs.total_transaction_costs)}`,
        hs.mortgage_balance_delta === 0
          ? "Loan balance: Same"
          : `Loan balance: ${formatSignedCurrency(hs.mortgage_balance_delta, { alwaysSign: true })}`,
      ];
      if (state.home_price > 0 && hs.current_equity_percent !== null && hs.down_payment_percent !== null) {
        contextItems.push(
          `Equity: ${formatCompactCurrency(hs.gross_equity)} (${hs.current_equity_percent}%) \u2192 ${formatCompactCurrency(hs.down_payment_applied)} (${hs.down_payment_percent}%)`
        );
      }
      if (hs.cash_flow_breakeven_months !== null) {
        contextItems.push(`Break-even: ${formatDuration(hs.cash_flow_breakeven_months)}`);
      }
      for (const text of contextItems) {
        const span = document.createElement("span");
        span.className = "sale-context-item";
        span.textContent = text;
        saleMoveContextEl.appendChild(span);
      }
    }

    function createSvgEl(tag, attrs) {
      const el = document.createElementNS(SVG_NS, tag);
      for (const [key, value] of Object.entries(attrs)) {
        el.setAttribute(key, String(value));
      }
      return el;
    }

    function computeNiceMax(rawMax) {
      if (rawMax <= 0) {
        return 100;
      }
      const rawStep = rawMax / 4;
      const magnitude = Math.pow(10, Math.floor(Math.log10(rawStep)));
      const normalized = rawStep / magnitude;
      let niceNorm = 10;
      if (normalized <= 1) {
        niceNorm = 1;
      } else if (normalized <= 1.25) {
        niceNorm = 1.25;
      } else if (normalized <= 1.5) {
        niceNorm = 1.5;
      } else if (normalized <= 2) {
        niceNorm = 2;
      } else if (normalized <= 2.5) {
        niceNorm = 2.5;
      } else if (normalized <= 5) {
        niceNorm = 5;
      }
      return niceNorm * magnitude * 4;
    }

    function setLegendPlaceholder(text) {
      monthlyBreakdownLegend.replaceChildren();
      const item = document.createElement("li");
      item.className = "legend-placeholder";
      item.textContent = text;
      monthlyBreakdownLegend.appendChild(item);
    }

    function renderMonthlyBreakdown(state) {
      monthlyBreakdownLegend.replaceChildren();
      const total = Number(state.monthly_payment);
      const breakdown = state.monthly_breakdown;
      const shares = state.monthly_breakdown_shares || {};
      if (!breakdown || total <= 0) {
        monthlyBreakdownContext.textContent = "Monthly Breakdown ($0/mo)";
        for (const segment of breakdownSegments.values()) {
          segment.style.flexGrow = "0";
          segment.classList.remove("is-active");
        }
        setLegendPlaceholder("No monthly housing costs estimated.");
        return;
      }

      monthlyBreakdownContext.textContent =
        state.mode === "payment"
          ? `Monthly Breakdown (on ${formatCurrency(state.home_price)} home)`
          : `Monthly Breakdown (${formatCurrency(total)}/mo)`;

      let rendered = 0;
      for (const [key, label, color] of BREAKDOWN_PARTS) {
        const amount = Number(breakdown[key] || 0);
        const segment = breakdownSegments.get(key);
        if (amount <= 0) {
          if (segment) {
            segment.style.flexGrow = "0";
            segment.classList.remove("is-active");
          }
          continue;
        }
        rendered += 1;
        if (segment) {
          segment.style.flexGrow = String(amount);
          segment.classList.add("is-active");
        }

        const share = Number(shares[key] ?? Math.round((amount / total) * 100));
        const item = document.createElement("li");
        const swatch = document.createElement("span");
        swatch.className = "swatch";
        swatch.style.background = color;
        swatch.setAttribute("aria-hidden", "true");
        item.appendChild(swatch);
        item.appendChild(
          document.createTextNode(`${label} ${formatCurrency(amount)} (${share}%)`)
        );
        monthlyBreakdownLegend.appendChild(item);
      }

      if (rendered === 0) {
        setLegendPlaceholder("No monthly housing costs estimated.");
      }
    }

    function renderLoanSplit(state) {
      const totalCost = Number(state.total_loan_cost || 0);
      const principal = Number(state.total_principal || 0);
      const interest = Number(state.total_interest || 0);
      if (totalCost <= 0 || principal <= 0) {
        if (loanSplitSegments.principal) {
          loanSplitSegments.principal.style.flexGrow = "0";
          loanSplitSegments.principal.classList.remove("is-active");
        }
        if (loanSplitSegments.interest) {
          loanSplitSegments.interest.style.flexGrow = "0";
          loanSplitSegments.interest.classList.remove("is-active");
        }
        loanSplitCaption.textContent =
          Number(state.home_price || 0) > 0
            ? "Paid in full at closing \u00b7 No financed loan"
            : "Principal \u2014 \u00b7 Interest \u2014";
        return;
      }

      const principalPct = Math.round((principal / totalCost) * 100);
      const interestPct = 100 - principalPct;
      if (loanSplitSegments.principal) {
        loanSplitSegments.principal.style.flexGrow = String(principal);
        loanSplitSegments.principal.classList.toggle("is-active", principal > 0);
      }
      if (loanSplitSegments.interest) {
        loanSplitSegments.interest.style.flexGrow = String(interest);
        loanSplitSegments.interest.classList.toggle("is-active", interest > 0);
      }
      loanSplitCaption.textContent =
        `Principal ${principalPct}% \u00b7 Interest ${interestPct}%`;
    }

    function buildChartSeries(state) {
      const amort = state.amortization;
      const accel = amort.accelerated;
      const points = [
        {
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
        },
      ];
      amort.yearly.forEach((row, idx) => {
        points.push({
          year: row.period,
          balance: row.ending_balance,
          cumPrincipal: row.cumulative_principal,
          cumInterest: row.cumulative_interest,
          equity: row.equity,
          equityPct: row.equity_percent,
          accelBalance: accel ? accel.yearly_balances[idx] : null,
        });
      });
      return points;
    }

    function computeBaseChartKey(state) {
      const amort = state.amortization;
      const pmiMonth =
        amort.pmi_dropoff && amort.pmi_dropoff.request_80_month
          ? amort.pmi_dropoff.request_80_month
          : 0;
      return [
        state.total_principal,
        state.total_interest,
        state.down_payment_amount,
        state.home_price,
        amort.loan_term_years,
        pmiMonth,
      ].join("|");
    }

    function buildPathD(points, xForYear, yForValue, getter) {
      return points
        .map(
          (pt, idx) =>
            `${idx === 0 ? "M" : "L"} ${xForYear(pt.year).toFixed(1)} ${yForValue(getter(pt)).toFixed(1)}`
        )
        .join(" ");
    }

    function updateChartCursor(yearIndex) {
      if (!activeChartLayout) {
        return;
      }
      const { points, xForYear, yForValue } = activeChartLayout;
      const clamped = Math.max(0, Math.min(points.length - 1, yearIndex));
      activeChartYear = clamped;
      const pt = points[clamped];
      const x = xForYear(pt.year);

      amortCursorLayer.replaceChildren();
      amortCursorLayer.appendChild(
        createSvgEl("line", {
          x1: x.toFixed(1),
          x2: x.toFixed(1),
          y1: CHART_BOX.top,
          y2: CHART_BOX.height - CHART_BOX.bottom,
          stroke: THEME.vizCursor,
          "stroke-width": 1,
          "stroke-dasharray": "3 3",
        })
      );
      const markers = [
        [pt.balance, THEME.vizBalance],
        [pt.cumPrincipal, THEME.vizPrincipal],
        [pt.cumInterest, THEME.vizInterest],
      ];
      if (pt.accelBalance !== null) {
        markers.push([pt.accelBalance, THEME.vizAccelerated]);
      }
      for (const [val, color] of markers) {
        amortCursorLayer.appendChild(
          createSvgEl("circle", {
            cx: x.toFixed(1),
            cy: yForValue(val).toFixed(1),
            r: 4,
            fill: color,
            stroke: THEME.surface,
            "stroke-width": 1.5,
          })
        );
      }

      readoutYearVal.textContent = `${pt.year} of ${points.length - 1}`;
      readoutBalanceVal.textContent = formatCurrency(pt.balance);
      readoutEquityVal.textContent = `${formatCurrency(pt.equity)} (${pt.equityPct}%)`;
      readoutInterestVal.textContent = formatCurrency(pt.cumInterest);
      if (pt.accelBalance !== null) {
        readoutAccelVal.textContent = formatCurrency(pt.accelBalance);
        readoutAccelCell.classList.remove("is-inactive");
      } else {
        readoutAccelVal.textContent = "\u2014";
        readoutAccelCell.classList.add("is-inactive");
      }
    }

    function renderAmortizationChart(state, { extraOnly = false, animate = false } = {}) {
      const amort = state.amortization;
      const accel = amort.accelerated;
      const points = buildChartSeries(state);
      const totalYears = amort.loan_term_years;
      const baseKey = computeBaseChartKey(state);

      let desc =
        `Amortization over ${totalYears} years starting from ${formatCurrency(state.total_principal)} principal and reaching ${formatCurrency(state.total_interest)} total interest.`;
      if (accel) {
        desc += ` Adding ${formatCurrency(accel.extra_monthly_principal)} per month saves ${formatCurrency(accel.interest_saved)} in interest and ${formatDuration(accel.months_saved)}.`;
      }
      amortChartDesc.textContent = desc;
      amortizationChart.tabIndex = 0;
      amortizationChart.classList.remove("is-static");

      if (extraOnly && activeChartLayout && activeChartLayout.baseKey === baseKey) {
        activeChartLayout.points = points;
        if (accel) {
          amortAccelSeriesLayer.replaceChildren(
            createSvgEl("path", {
              d: buildPathD(
                points,
                activeChartLayout.xForYear,
                activeChartLayout.yForValue,
                (pt) => pt.accelBalance
              ),
              fill: "none",
              stroke: THEME.vizAccelerated,
              "stroke-width": 2.25,
              "stroke-linecap": "round",
              "stroke-linejoin": "round",
              "stroke-dasharray": "6 4",
            })
          );
          amortAccelSeriesLayer.classList.add("is-visible");
        } else {
          amortAccelSeriesLayer.classList.remove("is-visible");
        }
        updateChartCursor(activeChartYear !== null ? activeChartYear : Math.min(5, totalYears));
        return;
      }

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

      amortGridLayer.replaceChildren();
      for (let i = 0; i <= 4; i += 1) {
        const tickVal = (maxY / 4) * i;
        const y = yForValue(tickVal);
        amortGridLayer.appendChild(
          createSvgEl("line", {
            x1: CHART_BOX.left,
            x2: CHART_BOX.width - CHART_BOX.right,
            y1: y.toFixed(1),
            y2: y.toFixed(1),
            stroke: i === 0 ? THEME.vizAxis : THEME.vizGrid,
            "stroke-width": 1,
          })
        );
        const label = createSvgEl("text", {
          x: CHART_BOX.left - 8,
          y: (y + 4).toFixed(1),
          "text-anchor": "end",
          "font-size": 11,
          "font-weight": 500,
          fill: THEME.textMuted,
        });
        label.textContent = formatCompactCurrency(tickVal);
        amortGridLayer.appendChild(label);
      }

      const xStep = totalYears <= 15 ? 3 : 5;
      const xTicks = [];
      for (let yr = 0; yr <= totalYears; yr += xStep) {
        xTicks.push(yr);
      }
      if (xTicks[xTicks.length - 1] !== totalYears) {
        xTicks.push(totalYears);
      }
      for (const yr of xTicks) {
        const x = xForYear(yr);
        const label = createSvgEl("text", {
          x: x.toFixed(1),
          y: CHART_BOX.height - 10,
          "text-anchor": yr === 0 ? "start" : yr === totalYears ? "end" : "middle",
          "font-size": 11,
          "font-weight": 500,
          fill: THEME.textMuted,
        });
        label.textContent = `Yr ${yr}`;
        amortGridLayer.appendChild(label);
      }

      const pmiDropoff = amort.pmi_dropoff;
      if (pmiDropoff && pmiDropoff.request_80_month > 0) {
        const markerYear = pmiDropoff.request_80_month / 12;
        if (markerYear > 0 && markerYear <= totalYears) {
          const mx = xForYear(markerYear);
          amortGridLayer.appendChild(
            createSvgEl("line", {
              x1: mx.toFixed(1),
              x2: mx.toFixed(1),
              y1: CHART_BOX.top,
              y2: CHART_BOX.height - CHART_BOX.bottom,
              stroke: THEME.vizMilestone,
              "stroke-width": 1.25,
              "stroke-dasharray": "4 3",
              opacity: "0.85",
            })
          );
          const tag = createSvgEl("text", {
            x: Math.min(CHART_BOX.width - CHART_BOX.right - 2, mx + 4).toFixed(1),
            y: CHART_BOX.top + 11,
            "text-anchor": mx > CHART_BOX.width - 90 ? "end" : "start",
            "font-size": 10,
            "font-weight": 600,
            fill: THEME.vizMilestone,
          });
          tag.textContent = "80% LTV";
          amortGridLayer.appendChild(tag);
        }
      }

      amortBaseSeriesLayer.replaceChildren();
      const seriesDefs = [
        [buildPathD(points, xForYear, yForValue, (pt) => pt.cumInterest), THEME.vizInterest, 2],
        [buildPathD(points, xForYear, yForValue, (pt) => pt.cumPrincipal), THEME.vizPrincipal, 2],
        [buildPathD(points, xForYear, yForValue, (pt) => pt.balance), THEME.vizBalance, 2.25],
      ];
      for (const [d, stroke, width] of seriesDefs) {
        amortBaseSeriesLayer.appendChild(
          createSvgEl("path", {
            d,
            fill: "none",
            stroke,
            "stroke-width": width,
            "stroke-linecap": "round",
            "stroke-linejoin": "round",
          })
        );
      }
      if (animate) {
        triggerCalmSettle(amortBaseSeriesLayer);
      }

      if (accel) {
        amortAccelSeriesLayer.replaceChildren(
          createSvgEl("path", {
            d: buildPathD(points, xForYear, yForValue, (pt) => pt.accelBalance),
            fill: "none",
            stroke: THEME.vizAccelerated,
            "stroke-width": 2.25,
            "stroke-linecap": "round",
            "stroke-linejoin": "round",
            "stroke-dasharray": "6 4",
          })
        );
        amortAccelSeriesLayer.classList.add("is-visible");
      } else {
        amortAccelSeriesLayer.replaceChildren();
        amortAccelSeriesLayer.classList.remove("is-visible");
      }

      activeChartLayout = { points, xForYear, yForValue, totalYears, baseKey };
      const defaultYear = Math.min(5, totalYears);
      updateChartCursor(
        activeChartYear !== null && activeChartYear <= totalYears
          ? activeChartYear
          : defaultYear
      );
    }

    function renderEmptyChartGrid(message) {
      const plotH = CHART_BOX.height - CHART_BOX.top - CHART_BOX.bottom;
      amortGridLayer.replaceChildren();
      amortBaseSeriesLayer.replaceChildren();
      amortAccelSeriesLayer.replaceChildren();
      amortAccelSeriesLayer.classList.remove("is-visible");
      amortCursorLayer.replaceChildren();

      for (let i = 0; i <= 4; i += 1) {
        const y = CHART_BOX.top + plotH - (i / 4) * plotH;
        amortGridLayer.appendChild(
          createSvgEl("line", {
            x1: CHART_BOX.left,
            x2: CHART_BOX.width - CHART_BOX.right,
            y1: y.toFixed(1),
            y2: y.toFixed(1),
            stroke: i === 0 ? THEME.vizAxis : THEME.vizGrid,
            "stroke-width": 1,
          })
        );
      }
      const label = createSvgEl("text", {
        x: ((CHART_BOX.left + CHART_BOX.width - CHART_BOX.right) / 2).toFixed(1),
        y: (CHART_BOX.top + plotH / 2 + 4).toFixed(1),
        "text-anchor": "middle",
        "font-size": 12,
        "font-weight": 500,
        fill: THEME.textMuted,
      });
      label.textContent = message;
      amortGridLayer.appendChild(label);
      amortChartDesc.textContent = message;
      amortizationChart.tabIndex = -1;
      amortizationChart.classList.add("is-static");
    }

    function renderPmiDropoff(amort, { animate = false } = {}) {
      const basePmi = amort.pmi_dropoff;
      if (!basePmi) {
        pmiDropoffBanner.classList.add("is-neutral");
        pmiDropoffText.textContent = "PMI Drop-Off: No conventional PMI active on this loan.";
        return;
      }
      pmiDropoffBanner.classList.remove("is-neutral");
      if (basePmi.request_80_month === 0) {
        const text =
          `PMI Drop-Off: Initial LTV is ${basePmi.initial_ltv_percent}% (already at or below 80% LTV; conventional PMI is typically not required).`;
        setMetricText(pmiDropoffText, text, animate);
        return;
      }
      const segments = [
        `PMI Drop-Off: 80% LTV in ${formatMilestoneMonth(basePmi.request_80_month)}`,
      ];
      if (basePmi.auto_78_month) {
        segments[0] += ` (78% auto in ${formatMilestoneMonth(basePmi.auto_78_month)})`;
      }
      segments.push(`Est. PMI: ${formatCurrency(basePmi.estimated_total_pmi)}`);
      segments.push(`After PMI: ${formatCurrency(basePmi.post_pmi_monthly_payment)}/mo`);

      const accelPmi = amort.accelerated ? amort.accelerated.pmi_dropoff : null;
      if (
        accelPmi &&
        accelPmi.request_80_month !== null &&
        basePmi.request_80_month !== null &&
        accelPmi.request_80_month < basePmi.request_80_month
      ) {
        const pmiMonthsSaved = basePmi.request_80_month - accelPmi.request_80_month;
        const pmiDollarsSaved = Math.max(
          0,
          basePmi.estimated_total_pmi - accelPmi.estimated_total_pmi
        );
        segments.push(
          `With extra: ${formatDuration(pmiMonthsSaved)} sooner (${formatCurrency(pmiDollarsSaved)} less PMI)`
        );
      }
      setMetricText(pmiDropoffText, segments.join(" \u00b7 "), animate);
    }

    function setExtraControlsEnabled(enabled, hasAccel, placeholderText) {
      extraMonthlyPrincipalInput.disabled = !enabled;
      extraMonthlyPrincipalInput.placeholder = placeholderText;
      applyExtraButton.disabled = !enabled;
      clearExtraButton.disabled = !(enabled && hasAccel);
      extraMonthlyControl.classList.toggle("field-control-disabled", !enabled);
      extraMonthlyLabel.classList.toggle("field-disabled", !enabled);
      extraMonthlyUnit.classList.toggle("field-disabled", !enabled);
    }

    function applyScheduleToggleUi({ hasAmort, hasAccel }) {
      if (!hasAccel) {
        activeScheduleSeries = "baseline";
      }
      scheduleGranularityRadios.forEach((radio) => {
        radio.disabled = !hasAmort;
        const selected = radio.dataset.granularity === activeScheduleGranularity;
        radio.classList.toggle("active", selected);
        radio.setAttribute("aria-checked", selected ? "true" : "false");
        radio.tabIndex = hasAmort && selected ? 0 : -1;
      });
      scheduleSeriesRadios.forEach((radio) => {
        const isAccelOption = radio.dataset.series === "accelerated";
        radio.disabled = !hasAmort || (isAccelOption && !hasAccel);
        const selected = radio.dataset.series === activeScheduleSeries;
        radio.classList.toggle("active", selected);
        radio.setAttribute("aria-checked", selected ? "true" : "false");
        radio.tabIndex = !radio.disabled && selected ? 0 : -1;
      });
    }

    function renderScheduleTable(amort) {
      const hasAccel = Boolean(amort.accelerated);
      const useAccel = hasAccel && activeScheduleSeries === "accelerated";
      const source = useAccel ? amort.accelerated : amort;
      const isMonthly = activeScheduleGranularity === "monthly";
      const rows = isMonthly ? source.monthly : source.yearly;
      const seriesLabel = useAccel ? "accelerated " : "";

      scheduleMeta.textContent =
        `${source.yearly.length} yearly \u00b7 ${source.monthly.length} monthly rows`;
      schedulePeriodHeader.textContent = isMonthly ? "Month" : "Year";
      scheduleCaption.textContent =
        `${isMonthly ? "Monthly" : "Yearly"} ${seriesLabel}amortization schedule`;

      const fragment = document.createDocumentFragment();
      for (const row of rows) {
        const tr = document.createElement("tr");
        const cells = [
          String(row.period),
          formatCurrency(row.principal),
          formatCurrency(row.interest),
          formatCurrency(row.ending_balance),
          `${formatCurrency(row.equity)} (${row.equity_percent}%)`,
        ];
        for (const text of cells) {
          const td = document.createElement("td");
          td.textContent = text;
          tr.appendChild(td);
        }
        fragment.appendChild(tr);
      }
      scheduleTableBody.replaceChildren(fragment);
    }

    function renderInactiveAmortization({
      subtitle,
      chartMessage,
      pmiMessage,
      scheduleMessage,
      extraPlaceholder,
      outflowText,
    }) {
      activeChartLayout = null;
      activeChartYear = null;
      amortizationSubtitle.textContent = subtitle;
      accelLegendItem.classList.add("is-inactive");
      readoutYearVal.textContent = "\u2014";
      readoutBalanceVal.textContent = "\u2014";
      readoutEquityVal.textContent = "\u2014";
      readoutInterestVal.textContent = "\u2014";
      readoutAccelVal.textContent = "\u2014";
      readoutAccelCell.classList.add("is-inactive");
      renderEmptyChartGrid(chartMessage);
      setExtraControlsEnabled(false, false, extraPlaceholder);
      extraSavingsSummary.classList.add("is-idle");
      extraInterestSaved.textContent = "$0";
      extraTotalInterestNote.textContent = "No financed interest";
      extraTimeSaved.textContent = "0 mos";
      extraPayoffNote.textContent = "No active loan term";
      extraMonthlyOutflow.textContent = outflowText;
      extraOutflowNote.textContent = "Base monthly housing cost";
      showExtraError("");
      pmiDropoffBanner.classList.add("is-neutral");
      pmiDropoffText.textContent = pmiMessage;
      applyScheduleToggleUi({ hasAmort: false, hasAccel: false });
      scheduleMeta.textContent = "No schedule rows";
      schedulePeriodHeader.textContent =
        activeScheduleGranularity === "monthly" ? "Month" : "Year";
      scheduleCaption.textContent = "Amortization schedule unavailable";
      const emptyRow = document.createElement("tr");
      emptyRow.className = "schedule-empty-row";
      const emptyCell = document.createElement("td");
      emptyCell.colSpan = 5;
      emptyCell.textContent = scheduleMessage;
      emptyRow.appendChild(emptyCell);
      scheduleTableBody.replaceChildren(emptyRow);
      scheduleDetails.open = false;
    }

    function renderAmortization(state, { extraOnly = false, animate = false } = {}) {
      const amort = state.amortization;
      if (!amort) {
        const isZeroHome = Number(state.home_price || 0) === 0;
        renderInactiveAmortization({
          subtitle: isZeroHome
            ? "No financed balance to amortize"
            : "No financed balance \u00b7 Paid in full at closing",
          chartMessage: "No mortgage balance to amortize",
          pmiMessage: "PMI Drop-Off: Not applicable (no financed loan).",
          scheduleMessage: "No loan balance to amortize for this estimate.",
          extraPlaceholder: "N/A",
          outflowText: `${formatCurrency(state.monthly_payment || 0)}/mo`,
        });
        return;
      }

      const subtitleParts = [`${amort.loan_term_years}-year loan`];
      if (amort.principal_exceeds_interest_month === 1) {
        subtitleParts.push("Majority principal from Month 1");
      } else if (amort.principal_exceeds_interest_month) {
        subtitleParts.push(
          `Principal exceeds interest at ${formatMilestoneMonth(amort.principal_exceeds_interest_month)}`
        );
      }
      amortizationSubtitle.textContent = subtitleParts.join(" \u00b7 ");

      renderPmiDropoff(amort, { animate });

      const accel = amort.accelerated;
      const hasAccel = Boolean(accel);
      accelLegendItem.classList.toggle("is-inactive", !hasAccel);
      setExtraControlsEnabled(true, hasAccel, "0");
      extraSavingsSummary.classList.toggle("is-idle", !hasAccel);
      if (accel) {
        setMetricText(extraInterestSaved, formatCurrency(accel.interest_saved), animate);
        extraTotalInterestNote.textContent =
          `New total interest: ${formatCurrency(accel.total_interest)}`;
        setMetricText(
          extraTimeSaved,
          accel.months_saved > 0 ? formatDuration(accel.months_saved) : "0 mos",
          animate
        );
        extraPayoffNote.textContent = `Payoff in ${formatDuration(accel.payoff_months)}`;
        setMetricText(
          extraMonthlyOutflow,
          `${formatCurrency(accel.total_monthly_outflow)}/mo`,
          animate
        );
        extraOutflowNote.textContent =
          `Base + ${formatCurrency(accel.extra_monthly_principal)} extra`;
      } else {
        setMetricText(extraInterestSaved, "$0", animate);
        extraTotalInterestNote.textContent =
          `Baseline total: ${formatCurrency(state.total_interest)}`;
        setMetricText(extraTimeSaved, "0 mos", animate);
        extraPayoffNote.textContent = `Payoff in ${formatDuration(amort.total_months)}`;
        setMetricText(
          extraMonthlyOutflow,
          `${formatCurrency(state.monthly_payment)}/mo`,
          animate
        );
        extraOutflowNote.textContent = "Base monthly payment";
      }

      renderAmortizationChart(state, { extraOnly, animate });
      applyScheduleToggleUi({ hasAmort: true, hasAccel });
      renderScheduleTable(amort);
    }

    function clearSummary({ statusMessage, summaryMessage, closeSchedule = false } = {}) {
      calcRequestSeq += 1;
      isShowingInitialDefault = false;
      summaryCard.classList.add("is-empty");
      heroLabel.textContent =
        activeMode === "payment"
          ? "Estimated Monthly Payment"
          : "Your Max House Price";
      heroValue.textContent = formatHeroValue(activeMode, 0);
      totalCostEl.textContent = "$0";
      principalEl.textContent = "$0";
      interestEl.textContent = "$0";
      downPaymentHeader.textContent = "Down Payment: \u2014";
      heroSubRow.classList.add("hidden");
      paymentDeltaBadge.classList.add("hidden");
      handoffPriceBtn.classList.add("hidden");
      homeSaleSummary.classList.add("hidden");
      monthlyBreakdownContext.textContent = "Monthly Breakdown";
      for (const segment of breakdownSegments.values()) {
        segment.style.flexGrow = "0";
        segment.classList.remove("is-active");
      }
      setLegendPlaceholder("Select Calculate to view monthly cost shares.");
      if (loanSplitSegments.principal) {
        loanSplitSegments.principal.style.flexGrow = "0";
        loanSplitSegments.principal.classList.remove("is-active");
      }
      if (loanSplitSegments.interest) {
        loanSplitSegments.interest.style.flexGrow = "0";
        loanSplitSegments.interest.classList.remove("is-active");
      }
      loanSplitCaption.textContent = "Principal \u2014 \u00b7 Interest \u2014";
      lastCalculatedPayload = null;
      latestState = null;
      extraMonthlyPrincipalInput.value = "";
      extraMonthlyPrincipalInput.dataset.lastValid = "";
      activeScheduleGranularity = "yearly";
      activeScheduleSeries = "baseline";
      setSummaryFooter({
        showNotice: false,
        fallbackText:
          summaryMessage || "Enter your assumptions and select Calculate to update your estimate.",
        announce: false,
      });
      setFormStatus(
        statusMessage || "Select Calculate to update your estimate.",
        false
      );
      renderInactiveAmortization({
        subtitle: "Select Calculate to generate loan amortization",
        chartMessage: "Select Calculate to plot loan amortization",
        pmiMessage: "PMI Drop-Off: Select Calculate to view PMI milestones.",
        scheduleMessage: "Select Calculate to populate the amortization schedule.",
        extraPlaceholder: "0",
        outflowText: "$0/mo",
      });
      if (closeSchedule) {
        scheduleDetails.open = false;
      }
    }

    function applyModeUi(mode) {
      activeMode = mode === "payment" ? "payment" : "affordability";
      const isPayment = activeMode === "payment";
      modeTabs.forEach((tab) => {
        const selected = tab.dataset.mode === activeMode;
        tab.classList.toggle("active", selected);
        tab.setAttribute("aria-selected", selected ? "true" : "false");
        tab.tabIndex = selected ? 0 : -1;
        if (selected) {
          formFields.setAttribute("aria-labelledby", tab.id);
        }
      });
      affordabilityRow.forEach((el) => el.classList.toggle("hidden", isPayment));
      paymentRow.forEach((el) => el.classList.toggle("hidden", !isPayment));
      monthlyPaymentInput.disabled = isPayment;
      homePriceInput.disabled = !isPayment;
    }

    function switchMode(mode, shouldFocus) {
      if (mode !== "affordability" && mode !== "payment") {
        return;
      }
      if (mode === activeMode) {
        return;
      }
      applyModeUi(mode);
      showError("");
      pmiNoticeDismissed = false;
      clearSummary({
        statusMessage: "Switched mode. Select Calculate to update.",
        summaryMessage:
          mode === "payment"
            ? "Enter a home price and select Calculate to estimate your monthly payment."
            : "Enter a monthly budget and select Calculate to estimate your max home price.",
      });
      if (shouldFocus) {
        const targetTab = modeTabs.find((tab) => tab.dataset.mode === activeMode);
        if (targetTab) {
          targetTab.focus();
        }
      }
    }

    function applyDownPaymentSourceUi() {
      const proceedsOwned = isSellingHome && useSaleProceeds;
      useProceedsToggleWrap.classList.toggle("hidden", !isSellingHome);
      useSaleProceedsCheckbox.checked = useSaleProceeds;
      if (proceedsOwned) {
        if (!downPaymentInput.disabled) {
          downPaymentDrafts[activeDownPaymentUnit] = downPaymentInput.value;
        }
        downPaymentInput.value = "";
        downPaymentInput.dataset.lastValid = "";
        downPaymentInput.disabled = true;
        downPaymentInput.placeholder = "Auto from sale";
      } else {
        const wasDisabled = downPaymentInput.disabled;
        downPaymentInput.disabled = false;
        downPaymentInput.placeholder = DOWN_PAYMENT_PLACEHOLDERS[activeDownPaymentUnit];
        if (wasDisabled) {
          const restored = downPaymentDrafts[activeDownPaymentUnit] || "";
          downPaymentInput.value = restored;
          downPaymentInput.dataset.lastValid = restored;
        }
      }
      downPaymentUnitRadios.forEach((radio) => {
        radio.disabled = proceedsOwned;
      });
      downPaymentControl.classList.toggle("field-control-disabled", proceedsOwned);
      downPaymentLabel.classList.toggle("field-disabled", proceedsOwned);
    }

    function applySellingHomeUi(enabled) {
      isSellingHome = Boolean(enabled);
      sellingHomeSwitch.classList.toggle("active", isSellingHome);
      sellingHomeSwitch.setAttribute("aria-checked", isSellingHome ? "true" : "false");
      homeSalePanel.classList.toggle("hidden", !isSellingHome);
      if (isSellingHome) {
        homeSalePanel.removeAttribute("aria-hidden");
        homeSalePanel.inert = false;
        homeSaleInputs.forEach((input) => {
          input.disabled = false;
        });
      } else {
        homeSalePanel.setAttribute("aria-hidden", "true");
        homeSalePanel.inert = true;
        homeSaleInputs.forEach((input) => {
          input.disabled = true;
        });
      }
      applyDownPaymentSourceUi();
    }

    function toggleSellingHome(nextEnabled) {
      const target = Boolean(nextEnabled);
      if (target === isSellingHome) {
        return;
      }
      if (!target) {
        homeSaleInputs.forEach((input) => {
          homeSaleDrafts[input.id] = input.value;
          input.value = "";
          input.dataset.lastValid = "";
        });
        applySellingHomeUi(false);
      } else {
        applySellingHomeUi(true);
        homeSaleInputs.forEach((input) => {
          const restored = homeSaleDrafts[input.id] || "";
          input.value = restored;
          input.dataset.lastValid = restored;
        });
      }
      showError("");
      setFormStatus(
        target
          ? "Enter your current home sale details and select Calculate."
          : "Current home sale turned off. Select Calculate to update.",
        Boolean(latestState)
      );
      if (target && !salePriceInput.value.trim()) {
        salePriceInput.focus();
      }
    }

    function applyDownPaymentUnitUi(unit) {
      activeDownPaymentUnit = unit === "percent" ? "percent" : "dollars";
      downPaymentUnitRadios.forEach((radio) => {
        const selected = radio.dataset.unit === activeDownPaymentUnit;
        radio.classList.toggle("active", selected);
        radio.setAttribute("aria-checked", selected ? "true" : "false");
        radio.tabIndex = selected ? 0 : -1;
      });
      if (!downPaymentInput.disabled) {
        downPaymentInput.placeholder = DOWN_PAYMENT_PLACEHOLDERS[activeDownPaymentUnit];
      }
    }

    function switchDownPaymentUnit(unit, shouldFocus) {
      if (unit !== "dollars" && unit !== "percent") {
        return;
      }
      if (unit === activeDownPaymentUnit) {
        return;
      }
      downPaymentDrafts[activeDownPaymentUnit] = downPaymentInput.value;
      applyDownPaymentUnitUi(unit);
      const restored = downPaymentDrafts[activeDownPaymentUnit] || "";
      downPaymentInput.value = restored;
      downPaymentInput.dataset.lastValid = restored;
      showError("");
      setFormStatus("Inputs changed. Select Calculate to update.", Boolean(latestState));
      if (shouldFocus) {
        const targetRadio = downPaymentUnitRadios.find(
          (radio) => radio.dataset.unit === activeDownPaymentUnit
        );
        if (targetRadio) {
          targetRadio.focus();
        }
      }
    }

    function applyLoanTypeUi(loanType) {
      activeLoanType = loanType === "va" ? "va" : "conventional";
      const isVa = activeLoanType === "va";
      loanTypeRadios.forEach((radio) => {
        const selected = radio.dataset.loanType === activeLoanType;
        radio.classList.toggle("active", selected);
        radio.setAttribute("aria-checked", selected ? "true" : "false");
        radio.tabIndex = selected ? 0 : -1;
      });
      pmiInput.disabled = isVa;
      pmiInput.placeholder = isVa ? "N/A" : DEFAULT_PMI_PLACEHOLDER;
      pmiUnit.textContent = isVa ? "No PMI" : "%";
      pmiControl.classList.toggle("field-control-disabled", isVa);
      pmiLabel.classList.toggle("field-disabled", isVa);
      pmiUnit.classList.toggle("field-disabled", isVa);
    }

    function syncLoanTypeUi(loanType) {
      const normalized = loanType === "va" ? "va" : "conventional";
      if (normalized === activeLoanType) {
        return;
      }
      if (normalized === "va") {
        conventionalPmiDraft = pmiInput.value;
        pmiInput.value = "";
        pmiInput.dataset.lastValid = "";
        applyLoanTypeUi("va");
      } else {
        applyLoanTypeUi("conventional");
        pmiInput.value = conventionalPmiDraft;
        pmiInput.dataset.lastValid = conventionalPmiDraft;
      }
    }

    function switchLoanType(loanType, shouldFocus) {
      if (loanType !== "conventional" && loanType !== "va") {
        return;
      }
      if (loanType === activeLoanType) {
        return;
      }
      syncLoanTypeUi(loanType);
      showError("");
      pmiNoticeDismissed = false;
      if (!pmiNotice.classList.contains("is-hidden-slot")) {
        setSummaryFooter({
          showNotice: false,
          fallbackText:
            loanType === "va"
              ? "VA loan selected. Select Calculate to update."
              : "Conventional loan selected. Select Calculate to update.",
          announce: false,
        });
      }
      setFormStatus("Loan type changed. Select Calculate to update.", Boolean(latestState));
      if (shouldFocus) {
        const targetRadio = loanTypeRadios.find(
          (radio) => radio.dataset.loanType === activeLoanType
        );
        if (targetRadio) {
          targetRadio.focus();
        }
      }
    }

    function applyLoanTermUi(term) {
      const normalized = String(term);
      const valid = loanTermRadios.some((radio) => radio.dataset.loanTerm === normalized);
      activeLoanTerm = valid ? normalized : DEFAULT_LOAN_TERM;
      loanTermSelect.value = activeLoanTerm;
      loanTermRadios.forEach((radio) => {
        const selected = radio.dataset.loanTerm === activeLoanTerm;
        radio.classList.toggle("active", selected);
        radio.setAttribute("aria-checked", selected ? "true" : "false");
        radio.tabIndex = selected ? 0 : -1;
      });
    }

    function switchLoanTerm(term, shouldFocus) {
      const normalized = String(term);
      if (normalized === activeLoanTerm) {
        return;
      }
      applyLoanTermUi(normalized);
      showError("");
      setFormStatus("Inputs changed. Select Calculate to update.", Boolean(latestState));
      if (shouldFocus) {
        const targetRadio = loanTermRadios.find(
          (radio) => radio.dataset.loanTerm === activeLoanTerm
        );
        if (targetRadio) {
          targetRadio.focus();
        }
      }
    }

    function renderState(
      state,
      { isInitial = false, animate = false, extraOnly = false, suppressPmiNotice = false } = {}
    ) {
      const mode = state.mode === "payment" ? "payment" : "affordability";
      if (mode !== activeMode) {
        applyModeUi(mode);
      }
      const isProceedsOwned = Boolean(
        state.home_sale && state.home_sale.down_payment_source === "sale_proceeds"
      );
      if (
        !isProceedsOwned &&
        (state.down_payment_unit === "dollars" || state.down_payment_unit === "percent") &&
        state.down_payment_unit !== activeDownPaymentUnit
      ) {
        applyDownPaymentUnitUi(state.down_payment_unit);
      }
      if (
        (state.loan_type === "conventional" || state.loan_type === "va") &&
        state.loan_type !== activeLoanType
      ) {
        syncLoanTypeUi(state.loan_type);
      }
      summaryCard.classList.remove("is-empty");
      heroLabel.textContent =
        mode === "payment"
          ? "Estimated Monthly Payment"
          : "Your Max House Price";
      const primaryAmount =
        mode === "payment" ? state.monthly_payment : state.home_price;
      setMetricText(heroValue, formatHeroValue(mode, primaryAmount), animate && !extraOnly);
      setMetricText(totalCostEl, formatCurrency(state.total_loan_cost), animate && !extraOnly);
      setMetricText(principalEl, formatCurrency(state.total_principal), animate && !extraOnly);
      setMetricText(interestEl, formatCurrency(state.total_interest), animate && !extraOnly);
      downPaymentHeader.textContent = state.down_payment_label;

      latestState = state;
      if (!extraOnly) {
        renderHomeSaleSummary(state, animate);
        renderMonthlyBreakdown(state);
        renderLoanSplit(state);
      }
      renderAmortization(state, { extraOnly, animate });

      const saleAlert = !isInitial ? buildSaleAlert(state) : null;
      if (saleAlert) {
        setSummaryFooter({
          saleAlert,
          announce: !extraOnly,
        });
      } else if (state.pmi_warning) {
        const shouldShowNotice = !isInitial && !suppressPmiNotice && !pmiNoticeDismissed;
        setSummaryFooter({
          showNotice: shouldShowNotice,
          warningMessage: state.pmi_warning,
          fallbackText: buildSummaryStatusText(state, {
            isInitial: isInitial || suppressPmiNotice,
            dismissed: pmiNoticeDismissed,
          }),
          announce: !isInitial && !extraOnly,
        });
      } else {
        pmiNoticeDismissed = false;
        setSummaryFooter({
          showNotice: false,
          fallbackText: buildSummaryStatusText(state, { isInitial, dismissed: false }),
          announce: false,
        });
      }
    }

    function bindRadioGroup(container, radios, getCurrent, getValue, onSelect) {
      radios.forEach((radio) => {
        radio.addEventListener("click", () => {
          if (radio.disabled) {
            return;
          }
          onSelect(getValue(radio), false);
        });
      });
      container.addEventListener("keydown", (event) => {
        const enabledRadios = radios.filter((radio) => !radio.disabled);
        if (enabledRadios.length <= 1) {
          return;
        }
        const currentIndex = enabledRadios.findIndex(
          (radio) => getValue(radio) === getCurrent()
        );
        const startIndex = currentIndex === -1 ? 0 : currentIndex;
        let nextIndex = -1;
        if (event.key === "ArrowRight" || event.key === "ArrowDown") {
          nextIndex = (startIndex + 1) % enabledRadios.length;
        } else if (event.key === "ArrowLeft" || event.key === "ArrowUp") {
          nextIndex = (startIndex - 1 + enabledRadios.length) % enabledRadios.length;
        } else if (event.key === "Home") {
          nextIndex = 0;
        } else if (event.key === "End") {
          nextIndex = enabledRadios.length - 1;
        }
        if (nextIndex !== -1) {
          event.preventDefault();
          onSelect(getValue(enabledRadios[nextIndex]), true);
        }
      });
    }

    modeTabs.forEach((tab) => {
      tab.addEventListener("click", () => switchMode(tab.dataset.mode, false));
    });

    modeSwitch.addEventListener("keydown", (event) => {
      const currentIndex = modeTabs.findIndex((tab) => tab.dataset.mode === activeMode);
      let nextIndex = -1;
      if (event.key === "ArrowRight") {
        nextIndex = (currentIndex + 1) % modeTabs.length;
      } else if (event.key === "ArrowLeft") {
        nextIndex = (currentIndex - 1 + modeTabs.length) % modeTabs.length;
      } else if (event.key === "Home") {
        nextIndex = 0;
      } else if (event.key === "End") {
        nextIndex = modeTabs.length - 1;
      }
      if (nextIndex !== -1) {
        event.preventDefault();
        switchMode(modeTabs[nextIndex].dataset.mode, true);
      }
    });

    bindRadioGroup(
      downPaymentUnitSwitch,
      downPaymentUnitRadios,
      () => activeDownPaymentUnit,
      (radio) => radio.dataset.unit,
      switchDownPaymentUnit
    );

    bindRadioGroup(
      loanTypeSwitch,
      loanTypeRadios,
      () => activeLoanType,
      (radio) => radio.dataset.loanType,
      switchLoanType
    );

    bindRadioGroup(
      loanTermSwitch,
      loanTermRadios,
      () => activeLoanTerm,
      (radio) => radio.dataset.loanTerm,
      switchLoanTerm
    );

    loanTermSelect.addEventListener("change", () => {
      applyLoanTermUi(loanTermSelect.value);
    });

    numericInputs.forEach((input) => {
      input.dataset.lastValid = "";
      input.addEventListener("input", () => {
        const cleaned = sanitizeNumericDraft(input.value);
        if (validPartialNumber.test(cleaned)) {
          if (input.value !== cleaned) {
            input.value = cleaned;
          }
          input.dataset.lastValid = cleaned;
        } else {
          input.value = input.dataset.lastValid || "";
        }
      });
    });

    sellingHomeSwitch.addEventListener("click", () => {
      toggleSellingHome(!isSellingHome);
    });

    useSaleProceedsCheckbox.addEventListener("change", () => {
      useSaleProceeds = useSaleProceedsCheckbox.checked;
      applyDownPaymentSourceUi();
      showError("");
      setFormStatus("Inputs changed. Select Calculate to update.", Boolean(latestState));
    });

    formTextInputs.forEach((input) => {
      input.addEventListener("input", () => {
        showError("");
        setFormStatus("Inputs changed. Select Calculate to update.", Boolean(latestState));
      });
    });

    jumpToSummaryBtn.addEventListener("click", () => {
      const reduced = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
      summaryCard.scrollIntoView({
        behavior: reduced ? "auto" : "smooth",
        block: "start",
      });
    });

    calculatorNavButton.addEventListener("click", () => {
      calculatorPage.classList.remove("hidden");
      guidePage.classList.add("hidden");
      calculatorNavButton.classList.add("active");
      calculatorNavButton.setAttribute("aria-current", "page");
      guideNavButton.classList.remove("active");
      guideNavButton.removeAttribute("aria-current");
      window.scrollTo(0, 0);
    });

    guideNavButton.addEventListener("click", () => {
      calculatorPage.classList.add("hidden");
      guidePage.classList.remove("hidden");
      guideNavButton.classList.add("active");
      guideNavButton.setAttribute("aria-current", "page");
      calculatorNavButton.classList.remove("active");
      calculatorNavButton.removeAttribute("aria-current");
      window.scrollTo(0, 0);
    });

    function buildFormPayload() {
      const basePayload = Object.fromEntries(new FormData(form).entries());
      basePayload.mode = activeMode;
      basePayload.down_payment_unit =
        isSellingHome && useSaleProceeds ? "dollars" : activeDownPaymentUnit;
      if (isSellingHome && useSaleProceeds) {
        basePayload.down_payment = "";
      }
      basePayload.loan_type = activeLoanType;
      basePayload.loan_term = activeLoanTerm;
      if (isSellingHome) {
        basePayload.home_sale = {
          sale_price: salePriceInput.value,
          mortgage_payoff: mortgagePayoffInput.value,
          current_monthly_payment: currentMonthlyPaymentInput.value,
          selling_cost_percent: sellingCostPercentInput.value,
          buyer_closing_cost_percent: buyerClosingCostPercentInput.value,
          cash_reserve: cashReserveInput.value,
          additional_cash: additionalCashInput.value,
          down_payment_source: useSaleProceeds ? "sale_proceeds" : "custom",
        };
      }
      return basePayload;
    }

    async function submitCalculation({
      basePayload = null,
      extraOverride = null,
      statusPrefix = "Updated",
      errorFallback = "Unable to calculate mortgage estimate.",
    } = {}) {
      showError("");
      showExtraError("");
      const resolvedBase = basePayload || buildFormPayload();
      const requestPayload = { ...resolvedBase };
      const extraDraft =
        extraOverride !== null ? extraOverride : extraMonthlyPrincipalInput.value.trim();
      if (extraDraft) {
        requestPayload.extra_monthly_principal = extraDraft;
      }
      const requestId = ++calcRequestSeq;
      try {
        const response = await fetch("/api/calculate", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify(requestPayload),
        });
        const data = await response.json();
        if (requestId !== calcRequestSeq) {
          return;
        }
        if (!response.ok) {
          showError(data.error || errorFallback);
          return;
        }
        isShowingInitialDefault = false;
        lastCalculatedPayload = resolvedBase;
        renderState(data, { animate: true });
        const heroSummary =
          data.mode === "payment"
            ? `${formatCurrency(data.monthly_payment)}/mo`
            : `${formatCurrency(data.home_price)} max price`;
        setFormStatus(`${statusPrefix}: ${heroSummary}.`, true);
      } catch (_err) {
        if (requestId === calcRequestSeq) {
          showError("Unable to reach the Affordable server.");
        }
      }
    }

    async function applyVaLoanAndRecalculate() {
      const vaRadio = loanTypeRadios.find((radio) => radio.dataset.loanType === "va");
      if (vaRadio) {
        vaRadio.focus();
      }
      syncLoanTypeUi("va");
      pmiNoticeDismissed = false;
      isShowingInitialDefault = false;

      const basePayload = {
        ...(lastCalculatedPayload || INITIAL_PAYLOAD),
        loan_type: "va",
        pmi: "0",
      };
      const activeExtra =
        latestState && latestState.amortization && latestState.amortization.accelerated
          ? String(latestState.amortization.accelerated.extra_monthly_principal)
          : extraMonthlyPrincipalInput.value.trim();
      await submitCalculation({
        basePayload,
        extraOverride: activeExtra,
        statusPrefix: "Updated (VA)",
        errorFallback: "Unable to update VA loan estimate.",
      });
    }

    pmiNoticeUseVaBtn.addEventListener("click", applyVaLoanAndRecalculate);
    saleNoticeUseVaBtn.addEventListener("click", applyVaLoanAndRecalculate);

    saleNoticeUseProceedsBtn.addEventListener("click", async () => {
      useSaleProceeds = true;
      applyDownPaymentSourceUi();
      pmiNoticeDismissed = false;
      const prior = lastCalculatedPayload || buildFormPayload();
      const basePayload = {
        ...prior,
        down_payment: "",
        down_payment_unit: "dollars",
        home_sale: {
          ...(prior.home_sale || {}),
          down_payment_source: "sale_proceeds",
        },
      };
      await submitCalculation({
        basePayload,
        statusPrefix: "Updated (Sale Proceeds)",
        errorFallback: "Unable to apply sale proceeds.",
      });
    });

    handoffPriceBtn.addEventListener("click", async () => {
      if (!latestState || latestState.mode !== "affordability" || latestState.home_price <= 0) {
        return;
      }
      const testedPrice = String(latestState.home_price);
      applyModeUi("payment");
      homePriceInput.value = testedPrice;
      homePriceInput.dataset.lastValid = testedPrice;
      pmiNoticeDismissed = false;
      await submitCalculation({
        statusPrefix: "Testing payment",
        errorFallback: "Unable to calculate monthly payment.",
      });
    });

    pmiNoticeDismissBtn.addEventListener("click", () => {
      const hadFocus = pmiNotice.contains(document.activeElement);
      if (hadFocus) {
        const targetInput =
          activeMode === "payment" ? homePriceInput : monthlyPaymentInput;
        targetInput.focus();
      }
      pmiNoticeDismissed = true;
      setSummaryFooter({
        showNotice: false,
        fallbackText: "PMI notice dismissed for this estimate.",
        announce: false,
      });
    });

    bindRadioGroup(
      scheduleGranularitySwitch,
      scheduleGranularityRadios,
      () => activeScheduleGranularity,
      (radio) => radio.dataset.granularity,
      (value, shouldFocus) => {
        if (value !== "yearly" && value !== "monthly") {
          return;
        }
        activeScheduleGranularity = value;
        const hasAmort = Boolean(latestState && latestState.amortization);
        const hasAccel = Boolean(hasAmort && latestState.amortization.accelerated);
        applyScheduleToggleUi({ hasAmort, hasAccel });
        if (hasAmort) {
          renderScheduleTable(latestState.amortization);
        }
        if (shouldFocus) {
          const target = scheduleGranularityRadios.find(
            (radio) => radio.dataset.granularity === activeScheduleGranularity
          );
          if (target) {
            target.focus();
          }
        }
      }
    );

    bindRadioGroup(
      scheduleSeriesSwitch,
      scheduleSeriesRadios,
      () => activeScheduleSeries,
      (radio) => radio.dataset.series,
      (value, shouldFocus) => {
        if (value !== "accelerated" && value !== "baseline") {
          return;
        }
        activeScheduleSeries = value;
        const hasAmort = Boolean(latestState && latestState.amortization);
        const hasAccel = Boolean(hasAmort && latestState.amortization.accelerated);
        applyScheduleToggleUi({ hasAmort, hasAccel });
        if (hasAmort) {
          renderScheduleTable(latestState.amortization);
        }
        if (shouldFocus) {
          const target = scheduleSeriesRadios.find(
            (radio) => radio.dataset.series === activeScheduleSeries
          );
          if (target) {
            target.focus();
          }
        }
      }
    );

    function inspectChartAtClientX(clientX) {
      if (!activeChartLayout) {
        return;
      }
      const rect = amortizationChart.getBoundingClientRect();
      if (rect.width <= 0) {
        return;
      }
      const svgX = ((clientX - rect.left) / rect.width) * CHART_BOX.width;
      const plotW = CHART_BOX.width - CHART_BOX.left - CHART_BOX.right;
      const fraction = (svgX - CHART_BOX.left) / plotW;
      const year = Math.round(
        Math.max(0, Math.min(1, fraction)) * activeChartLayout.totalYears
      );
      updateChartCursor(year);
    }

    amortizationChart.addEventListener("pointermove", (event) => {
      inspectChartAtClientX(event.clientX);
    });

    amortizationChart.addEventListener("click", (event) => {
      inspectChartAtClientX(event.clientX);
    });

    amortizationChart.addEventListener("keydown", (event) => {
      if (!activeChartLayout) {
        return;
      }
      const maxYear = activeChartLayout.totalYears;
      let targetYear = -1;
      if (event.key === "ArrowRight") {
        targetYear = Math.min(maxYear, activeChartYear + 1);
      } else if (event.key === "ArrowLeft") {
        targetYear = Math.max(0, activeChartYear - 1);
      } else if (event.key === "Home") {
        targetYear = 0;
      } else if (event.key === "End") {
        targetYear = maxYear;
      }
      if (targetYear !== -1) {
        event.preventDefault();
        updateChartCursor(targetYear);
      }
    });

    async function runExtraPaymentUpdate(extraValue) {
      if (!lastCalculatedPayload) {
        return;
      }
      showExtraError("");
      const payload = { ...lastCalculatedPayload, extra_monthly_principal: extraValue };
      const requestId = ++calcRequestSeq;
      try {
        const response = await fetch("/api/calculate", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify(payload),
        });
        const data = await response.json();
        if (requestId !== calcRequestSeq) {
          return;
        }
        if (!response.ok) {
          showExtraError(data.error || "Unable to apply extra monthly principal.");
          return;
        }
        if (data.amortization && data.amortization.accelerated) {
          activeScheduleSeries = "accelerated";
        }
        renderState(data, {
          animate: true,
          extraOnly: true,
          suppressPmiNotice: isShowingInitialDefault,
        });
        if (data.amortization && data.amortization.accelerated) {
          const accel = data.amortization.accelerated;
          amortStatusAnnouncer.textContent =
            `Extra principal applied: saves ${formatCurrency(accel.interest_saved)} in interest and ${formatDuration(accel.months_saved)}.`;
        } else {
          amortStatusAnnouncer.textContent = "Extra monthly principal cleared.";
        }
      } catch (_err) {
        if (requestId === calcRequestSeq) {
          showExtraError("Unable to reach the Affordable server.");
        }
      }
    }

    extraPaymentForm.addEventListener("submit", async (event) => {
      event.preventDefault();
      await runExtraPaymentUpdate(extraMonthlyPrincipalInput.value);
    });

    clearExtraButton.addEventListener("click", async () => {
      const hadFocus = document.activeElement === clearExtraButton;
      if (hadFocus) {
        extraMonthlyPrincipalInput.focus();
      }
      extraMonthlyPrincipalInput.value = "";
      extraMonthlyPrincipalInput.dataset.lastValid = "";
      await runExtraPaymentUpdate("0");
    });

    form.addEventListener("submit", async (event) => {
      event.preventDefault();
      await submitCalculation();
    });

    resetButton.addEventListener("click", () => {
      showError("");
      pmiNoticeDismissed = false;
      form.reset();
      downPaymentDrafts.dollars = "";
      downPaymentDrafts.percent = "";
      Object.keys(homeSaleDrafts).forEach((key) => {
        homeSaleDrafts[key] = "";
      });
      conventionalPmiDraft = "";
      numericInputs.forEach((input) => {
        input.value = "";
        input.dataset.lastValid = "";
      });
      applyModeUi(activeMode);
      applyDownPaymentUnitUi(activeDownPaymentUnit);
      applyLoanTypeUi(activeLoanType);
      applyLoanTermUi(DEFAULT_LOAN_TERM);
      applySellingHomeUi(isSellingHome);
      clearSummary({
        statusMessage: "Inputs cleared. Select Calculate to estimate.",
        summaryMessage: isSellingHome
          ? "Inputs cleared. Enter your Expected Sale Price and select Calculate."
          : "Inputs cleared. Leave any field blank for defaults and select Calculate.",
        closeSchedule: true,
      });
    });

    lastCalculatedPayload = { ...INITIAL_PAYLOAD };
    renderState(INITIAL_STATE, { isInitial: true });
    setFormStatus("Default estimate shown. Edit fields and select Calculate.", true);
"""


def _build_html_document(
    title: str,
    defaults: FormDefaults,
    default_term: int,
    term_options: str,
    term_buttons: str,
    guide_html: str,
    initial_state_json: str,
) -> str:
    escaped_title = html.escape(title)
    escaped_pmi_warning = html.escape(PMI_WARNING_MESSAGE)
    default_pmi_warning_json = _serialize_inline_json(PMI_WARNING_MESSAGE)
    monthly_placeholder = _format_default(defaults.monthly_payment)
    home_price_placeholder = _format_default(defaults.home_price)
    down_payment_placeholder = _format_default(defaults.down_payment)
    down_payment_percent_placeholder = _format_default(defaults.down_payment_percent)
    interest_placeholder = _format_default(defaults.interest_rate)
    hoa_placeholder = _format_default(defaults.hoa_monthly)
    tax_placeholder = _format_default(defaults.property_tax)
    pmi_placeholder = _format_default(defaults.pmi, decimals=2)
    insurance_placeholder = _format_default(defaults.house_insurance)
    selling_cost_placeholder = _format_default(defaults.selling_cost_percent)
    buyer_closing_placeholder = _format_default(defaults.buyer_closing_cost_percent)
    default_term_str = str(default_term)

    return f"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>{escaped_title}</title>
  <style>{_PAGE_CSS}  </style>
</head>
<body>
  <div class="app-shell">
    <header class="topbar">
      <div class="topbar-inner">
        <div class="brand">
          <svg class="brand-icon" width="28" height="28" viewBox="0 0 32 32" fill="none"
               aria-hidden="true">
            <rect width="32" height="32" rx="7" fill="var(--accent)"/>
            <path d="M8 16.5L16 9.5L24 16.5" stroke="#FFFFFF" stroke-width="2.25"
                  stroke-linecap="round" stroke-linejoin="round"/>
            <path d="M10.5 14.5V23H21.5V14.5" stroke="#FFFFFF" stroke-width="2.25"
                  stroke-linecap="round" stroke-linejoin="round"/>
            <path d="M14 23V18.5H18V23" stroke="#FFFFFF" stroke-width="2"
                  stroke-linecap="round" stroke-linejoin="round"/>
          </svg>
          <div class="brand-name">{escaped_title}</div>
        </div>
        <nav class="nav" aria-label="Main navigation">
          <button id="calculatorNavButton" type="button" class="nav-button active"
                  aria-current="page">
            <svg class="ui-icon" width="16" height="16" viewBox="0 0 20 20" fill="none"
                 aria-hidden="true">
              <rect x="4" y="2.5" width="12" height="15" rx="2" stroke="currentColor"
                    stroke-width="1.75"/>
              <path d="M7 6.5H13M7.5 10.5H7.51M10 10.5H10.01M12.5 10.5H12.51M7.5 14H7.51M10 14H10.01M12.5 14H12.51"
                    stroke="currentColor" stroke-width="1.75" stroke-linecap="round"/>
            </svg>
            <span>Calculator</span>
          </button>
          <button id="guideNavButton" type="button" class="nav-button">
            <svg class="ui-icon" width="16" height="16" viewBox="0 0 20 20" fill="none"
                 aria-hidden="true">
              <path d="M4.5 4.5C4.5 3.67 5.17 3 6 3H15.5V16.5H6C5.17 16.5 4.5 15.83 4.5 15V4.5Z"
                    stroke="currentColor" stroke-width="1.75" stroke-linejoin="round"/>
              <path d="M4.5 13.75H15.5M8 7H12.5" stroke="currentColor" stroke-width="1.75"
                    stroke-linecap="round"/>
            </svg>
            <span>Guide</span>
          </button>
        </nav>
      </div>
    </header>

    <main class="content">
      <section id="calculatorPage">
        <div class="calculator-workspace">
          <form id="calculatorForm" class="card form-card" novalidate>
            <div id="modeSwitch" class="seg-control mode-toggle" role="tablist"
                 aria-label="Calculator mode">
              <button id="affordabilityModeTab" type="button" role="tab"
                      class="seg-option active" data-mode="affordability"
                      aria-selected="true" aria-controls="calculatorFormFields"
                      tabindex="0">Find Home Price</button>
              <button id="paymentModeTab" type="button" role="tab"
                      class="seg-option" data-mode="payment"
                      aria-selected="false" aria-controls="calculatorFormFields"
                      tabindex="-1">Find Monthly Payment</button>
            </div>

            <button id="sellingHomeSwitch" type="button" role="switch"
                    class="sale-toggle-bar" aria-checked="false"
                    aria-controls="homeSalePanel">
              <span class="sale-toggle-copy">
                <span class="sale-toggle-title">Selling a current home?</span>
                <span class="sale-toggle-sub">Estimate sale proceeds, cash to close &amp; monthly change</span>
              </span>
              <span class="switch-track" aria-hidden="true">
                <span class="switch-thumb"></span>
              </span>
            </button>

            <div id="homeSalePanel" class="home-sale-panel hidden" aria-hidden="true" inert>
              <div class="form-grid">
                <div class="field field-full">
                  <label class="field-label" for="salePrice">Expected Sale Price</label>
                  <div class="field-control">
                    <input id="salePrice" type="text" inputmode="decimal"
                           placeholder="e.g. 450000" autocomplete="off" disabled>
                    <span class="field-unit">$</span>
                  </div>
                </div>

                <div class="field">
                  <label class="field-label" for="mortgagePayoff">Mortgage Payoff</label>
                  <div class="field-control">
                    <input id="mortgagePayoff" type="text" inputmode="decimal"
                           placeholder="0" autocomplete="off" disabled>
                    <span class="field-unit">$</span>
                  </div>
                </div>

                <div class="field">
                  <label class="field-label" for="currentMonthlyPayment">Current Payment</label>
                  <div class="field-control">
                    <input id="currentMonthlyPayment" type="text" inputmode="decimal"
                           placeholder="Optional" autocomplete="off" disabled>
                    <span class="field-unit">$/mo</span>
                  </div>
                </div>

                <div class="field">
                  <label class="field-label" for="sellingCostPercent">Selling Costs</label>
                  <div class="field-control">
                    <input id="sellingCostPercent" type="text" inputmode="decimal"
                           maxlength="6" placeholder="{selling_cost_placeholder}"
                           autocomplete="off" disabled>
                    <span class="field-unit">%</span>
                  </div>
                </div>

                <div class="field">
                  <label class="field-label" for="buyerClosingCostPercent">Buyer Closing Costs</label>
                  <div class="field-control">
                    <input id="buyerClosingCostPercent" type="text" inputmode="decimal"
                           maxlength="6" placeholder="{buyer_closing_placeholder}"
                           autocomplete="off" disabled>
                    <span class="field-unit">%</span>
                  </div>
                </div>

                <div class="field">
                  <label class="field-label" for="cashReserve">Cash to Keep</label>
                  <div class="field-control">
                    <input id="cashReserve" type="text" inputmode="decimal"
                           placeholder="0" autocomplete="off" disabled>
                    <span class="field-unit">$</span>
                  </div>
                </div>

                <div class="field">
                  <label class="field-label" for="additionalCash">Additional Cash</label>
                  <div class="field-control">
                    <input id="additionalCash" type="text" inputmode="decimal"
                           placeholder="0" autocomplete="off" disabled>
                    <span class="field-unit">$</span>
                  </div>
                </div>
              </div>
            </div>

            <div id="calculatorFormFields" class="form-grid" role="tabpanel"
                 aria-labelledby="affordabilityModeTab">
              <div id="monthlyPaymentField" class="field field-full">
                <label id="monthlyPaymentLabel" class="field-label"
                       for="monthlyPayment">Desired Monthly Payment</label>
                <div class="field-control">
                  <input id="monthlyPayment" name="monthly_payment" type="text"
                         inputmode="decimal" placeholder="{monthly_placeholder}"
                         autocomplete="off">
                  <span id="monthlyPaymentUnit" class="field-unit">$/mo</span>
                </div>
              </div>

              <div id="homePriceField" class="field field-full hidden">
                <label id="homePriceLabel" class="field-label hidden"
                       for="homePrice">Home Price</label>
                <div class="field-control">
                  <input id="homePrice" name="home_price" type="text"
                         inputmode="decimal" placeholder="{home_price_placeholder}"
                         autocomplete="off" class="hidden" disabled>
                  <span id="homePriceUnit" class="field-unit hidden">$</span>
                </div>
              </div>

              <div class="field">
                <span id="loanTypeLabel" class="field-label">Loan Type</span>
                <div id="loanTypeSwitch" class="seg-control" role="radiogroup"
                     aria-labelledby="loanTypeLabel">
                  <button id="loanTypeConventionalBtn" type="button" role="radio"
                          class="seg-option active" data-loan-type="conventional"
                          aria-checked="true" tabindex="0">Conventional</button>
                  <button id="loanTypeVaBtn" type="button" role="radio"
                          class="seg-option" data-loan-type="va"
                          aria-checked="false" tabindex="-1">VA</button>
                </div>
              </div>

              <div class="field">
                <span id="loanTermLabel" class="field-label">Loan Term</span>
                <div id="loanTermSwitch" class="seg-control" role="radiogroup"
                     aria-labelledby="loanTermLabel">
                  {term_buttons}
                </div>
                <select id="loanTerm" name="loan_term" class="sr-only" tabindex="-1"
                        aria-hidden="true">
                  {term_options}
                </select>
              </div>

              <div class="field">
                <div class="field-label-row">
                  <label id="downPaymentLabel" class="field-label"
                         for="downPayment">Down Payment</label>
                  <label id="useProceedsToggleWrap" class="inline-check hidden">
                    <input id="useSaleProceedsCheckbox" type="checkbox" checked>
                    <span>Use proceeds</span>
                  </label>
                </div>
                <div id="downPaymentControl" class="field-control">
                  <input id="downPayment" name="down_payment" type="text"
                         inputmode="decimal" placeholder="{down_payment_placeholder}"
                         autocomplete="off">
                  <div id="downPaymentUnitSwitch"
                       class="seg-control seg-control-attached" role="radiogroup"
                       aria-label="Down payment unit">
                    <button id="downPaymentDollarsBtn" type="button" role="radio"
                            class="seg-option active" data-unit="dollars"
                            aria-label="Dollars ($)" aria-checked="true" tabindex="0">$</button>
                    <button id="downPaymentPercentBtn" type="button" role="radio"
                            class="seg-option" data-unit="percent"
                            aria-label="Percent (%)" aria-checked="false" tabindex="-1">%</button>
                  </div>
                </div>
              </div>

              <div class="field">
                <label class="field-label" for="interestRate">Interest Rate</label>
                <div class="field-control">
                  <input id="interestRate" name="interest_rate" type="text"
                         inputmode="decimal" placeholder="{interest_placeholder}"
                         autocomplete="off">
                  <span class="field-unit">%</span>
                </div>
              </div>

              <div class="field">
                <label class="field-label" for="propertyTax">Property Tax Rate</label>
                <div class="field-control">
                  <input id="propertyTax" name="property_tax" type="text"
                         inputmode="decimal" maxlength="6" placeholder="{tax_placeholder}"
                         autocomplete="off">
                  <span class="field-unit">%/yr</span>
                </div>
              </div>

              <div class="field">
                <label class="field-label" for="houseInsurance">Homeowner's Insurance</label>
                <div class="field-control">
                  <input id="houseInsurance" name="house_insurance" type="text"
                         inputmode="decimal" maxlength="6"
                         placeholder="{insurance_placeholder}" autocomplete="off">
                  <span class="field-unit">%/yr</span>
                </div>
              </div>

              <div class="field">
                <label class="field-label" for="hoaMonthly">Expected HOA</label>
                <div class="field-control">
                  <input id="hoaMonthly" name="hoa_monthly" type="text"
                         inputmode="decimal" maxlength="9" placeholder="{hoa_placeholder}"
                         autocomplete="off">
                  <span class="field-unit">$/mo</span>
                </div>
              </div>

              <div class="field">
                <label id="pmiLabel" class="field-label"
                       for="pmi">Private Mortgage Insurance</label>
                <div id="pmiControl" class="field-control">
                  <input id="pmi" name="pmi" type="text" inputmode="decimal"
                         maxlength="6" placeholder="{pmi_placeholder}" autocomplete="off">
                  <span id="pmiUnit" class="field-unit">%</span>
                </div>
              </div>
            </div>

            <div class="form-actions">
              <button id="resetButton" type="button" class="btn btn-secondary">Reset</button>
              <button id="calculateButton" type="submit"
                      class="btn btn-primary">Calculate</button>
            </div>

            <div class="status-slot form-status-slot">
              <div id="formStatusNormal" class="slot-item form-status-normal">
                <span id="formStatusText" class="status-note">Default estimate shown. Edit fields and select Calculate.</span>
                <button id="jumpToSummaryBtn" type="button"
                        class="status-jump-btn">View summary &#8595;</button>
              </div>
              <div id="errorBanner"
                   class="callout callout-danger form-error slot-item is-hidden-slot"
                   role="alert">
                <svg class="callout-icon" width="16" height="16" viewBox="0 0 20 20"
                     fill="none" aria-hidden="true">
                  <circle cx="10" cy="10" r="7.25" stroke="currentColor" stroke-width="1.75"/>
                  <path d="M10 6.5V10.5M10 13.5H10.01" stroke="currentColor"
                        stroke-width="1.75" stroke-linecap="round"/>
                </svg>
                <span id="errorBannerText"></span>
              </div>
            </div>
          </form>

          <section id="summaryCard" class="card summary-card"
                   aria-label="Mortgage estimate summary">
            <div class="summary-live" aria-live="polite">
              <div class="summary-hero">
                <div class="summary-hero-main">
                  <span id="heroLabel" class="overline">Your Max House Price</span>
                  <div id="heroValue" class="hero-value">$0</div>
                  <div id="heroSubRow" class="hero-delta-row hidden">
                    <span id="paymentDeltaBadge" class="payment-delta hidden"></span>
                    <button id="handoffPriceBtn" type="button"
                            class="handoff-link-btn hidden"></button>
                  </div>
                </div>
                <div id="downPaymentHeader" class="down-payment-note">Down Payment: &#8212;</div>
              </div>

              <div id="homeSaleSummary" class="home-sale-summary hidden"
                   aria-label="Home sale and cash to close">
                <div class="stat-strip sale-waterfall-strip">
                  <div class="stat-cell">
                    <div class="metric-label">Net Sale Proceeds</div>
                    <div id="saleNetProceeds" class="metric-value">$0</div>
                    <div id="saleNetProceedsSub" class="metric-sub"></div>
                  </div>
                  <div class="stat-cell">
                    <div class="metric-label">Cash to Close</div>
                    <div id="saleCashToClose" class="metric-value">$0</div>
                    <div id="saleCashToCloseSub" class="metric-sub"></div>
                  </div>
                  <div class="stat-cell">
                    <div id="saleCashOutcomeLabel" class="metric-label">Cash Left Over</div>
                    <div id="saleCashOutcome" class="metric-value">$0</div>
                    <div id="saleCashOutcomeSub" class="metric-sub"></div>
                  </div>
                </div>
                <div id="saleMoveContext" class="sale-move-context"></div>
              </div>

              <div id="monthlyBreakdown" class="monthly-breakdown">
                <div id="monthlyBreakdownContext" class="breakdown-context">Monthly Breakdown</div>
                <div id="monthlyBreakdownBar" class="stacked-bar" aria-hidden="true">
                  <span class="stacked-segment" data-part="principal_and_interest"></span>
                  <span class="stacked-segment" data-part="property_tax"></span>
                  <span class="stacked-segment" data-part="house_insurance"></span>
                  <span class="stacked-segment" data-part="hoa"></span>
                  <span class="stacked-segment" data-part="pmi"></span>
                </div>
                <ul id="monthlyBreakdownLegend" class="breakdown-legend"></ul>
              </div>

              <div class="loan-summary-group">
                <div class="summary-metrics stat-strip">
                  <div class="stat-cell">
                    <div class="metric-label">Total Cost</div>
                    <div id="totalCost" class="metric-value">$0</div>
                  </div>
                  <div class="stat-cell">
                    <div class="metric-label">
                      <span class="swatch swatch-principal" aria-hidden="true"></span>
                      <span>Principal</span>
                    </div>
                    <div id="principal" class="metric-value">$0</div>
                  </div>
                  <div class="stat-cell">
                    <div class="metric-label">
                      <span class="swatch swatch-interest" aria-hidden="true"></span>
                      <span>Interest</span>
                    </div>
                    <div id="interest" class="metric-value">$0</div>
                  </div>
                </div>

                <div id="loanSplitWrap" class="loan-split">
                  <div id="loanSplitBar" class="stacked-bar stacked-bar-slim"
                       aria-hidden="true">
                    <span class="stacked-segment" data-split="principal"></span>
                    <span class="stacked-segment" data-split="interest"></span>
                  </div>
                  <div id="loanSplitCaption" class="loan-split-caption"></div>
                </div>
              </div>
            </div>

            <div class="status-slot summary-footer-slot">
              <div id="summaryEmptyState" class="empty-hint slot-item">
                Showing default assumptions. Edit any field and select Calculate to update.
              </div>
              <div id="pmiNotice"
                   class="callout callout-warn summary-notice slot-item is-hidden-slot"
                   role="region" aria-label="PMI notice" aria-hidden="true" inert>
                <div class="notice-main">
                  <svg class="callout-icon" width="16" height="16" viewBox="0 0 20 20"
                       fill="none" aria-hidden="true">
                    <path d="M10 3.25L17.25 16H2.75L10 3.25Z" stroke="currentColor"
                          stroke-width="1.75" stroke-linejoin="round"/>
                    <path d="M10 8V11.25M10 13.75H10.01" stroke="currentColor"
                          stroke-width="1.75" stroke-linecap="round"/>
                  </svg>
                  <div class="notice-body">
                    <strong class="notice-title">PMI Notice:</strong>
                    <span id="pmiNoticeMessage">{escaped_pmi_warning}</span>
                  </div>
                </div>
                <div class="notice-actions">
                  <button id="pmiNoticeUseVaBtn" type="button"
                          class="btn btn-secondary btn-sm btn-warn">Use VA Loan</button>
                  <button id="pmiNoticeDismissBtn" type="button" class="btn-icon"
                          aria-label="Dismiss PMI notice">
                    <svg class="ui-icon" width="14" height="14" viewBox="0 0 20 20"
                         fill="none" aria-hidden="true">
                      <path d="M6 6L14 14M14 6L6 14" stroke="currentColor"
                            stroke-width="1.75" stroke-linecap="round"/>
                    </svg>
                  </button>
                </div>
              </div>
              <div id="saleNotice"
                   class="callout callout-warn summary-notice slot-item is-hidden-slot"
                   role="region" aria-label="Home sale cash notice" aria-hidden="true" inert>
                <div class="notice-main">
                  <svg class="callout-icon" width="16" height="16" viewBox="0 0 20 20"
                       fill="none" aria-hidden="true">
                    <path d="M10 3.25L17.25 16H2.75L10 3.25Z" stroke="currentColor"
                          stroke-width="1.75" stroke-linejoin="round"/>
                    <path d="M10 8V11.25M10 13.75H10.01" stroke="currentColor"
                          stroke-width="1.75" stroke-linecap="round"/>
                  </svg>
                  <div class="notice-body">
                    <strong id="saleNoticeTitle" class="notice-title">Cash Shortfall:</strong>
                    <span id="saleNoticeMessage"></span>
                  </div>
                </div>
                <div id="saleNoticeActions" class="notice-actions hidden">
                  <button id="saleNoticeUseProceedsBtn" type="button"
                          class="btn btn-secondary btn-sm btn-warn hidden">Use Sale Proceeds</button>
                  <button id="saleNoticeUseVaBtn" type="button"
                          class="btn btn-secondary btn-sm btn-warn hidden">Use VA Loan</button>
                </div>
              </div>
            </div>
            <div id="pmiNoticeAnnouncer" class="sr-only" role="status"
                 aria-live="polite" aria-atomic="true"></div>
          </section>
        </div>

        <section id="amortizationCard" class="card results-card"
                 aria-labelledby="amortizationHeading">
          <div class="results-header">
            <div class="results-title-group">
              <h2 id="amortizationHeading" class="results-title">Loan Amortization</h2>
              <div id="amortizationSubtitle" class="results-subtitle"></div>
            </div>
            <div class="chart-legend" aria-hidden="true">
              <span class="chart-legend-item">
                <span class="swatch-line swatch-line-balance"></span>Remaining Balance
              </span>
              <span class="chart-legend-item">
                <span class="swatch-line swatch-line-principal"></span>Cumulative Principal
              </span>
              <span class="chart-legend-item">
                <span class="swatch-line swatch-line-interest"></span>Cumulative Interest
              </span>
              <span id="accelLegendItem" class="chart-legend-item is-inactive">
                <span class="swatch-line swatch-line-dashed"></span>With Extra Principal
              </span>
            </div>
          </div>

          <div class="amort-workspace">
            <div class="amort-chart-col">
              <div id="amortReadout" class="chart-readout">
                <div class="readout-cell readout-cell-year">
                  <span class="readout-label">Year</span>
                  <span id="readoutYearVal" class="readout-val">&#8212;</span>
                </div>
                <div class="readout-cell">
                  <span class="readout-label">
                    <span class="swatch" style="background: var(--viz-balance);"
                          aria-hidden="true"></span>
                    <span>Balance</span>
                  </span>
                  <span id="readoutBalanceVal" class="readout-val">&#8212;</span>
                </div>
                <div class="readout-cell">
                  <span class="readout-label">
                    <span class="swatch swatch-principal" aria-hidden="true"></span>
                    <span>Equity</span>
                  </span>
                  <span id="readoutEquityVal" class="readout-val">&#8212;</span>
                </div>
                <div class="readout-cell">
                  <span class="readout-label">
                    <span class="swatch swatch-interest" aria-hidden="true"></span>
                    <span>Cum. Interest</span>
                  </span>
                  <span id="readoutInterestVal" class="readout-val">&#8212;</span>
                </div>
                <div id="readoutAccelCell" class="readout-cell is-inactive">
                  <span class="readout-label">
                    <span class="swatch" style="background: var(--viz-accelerated);"
                          aria-hidden="true"></span>
                    <span>With Extra</span>
                  </span>
                  <span id="readoutAccelVal" class="readout-val">&#8212;</span>
                </div>
              </div>
              <div class="chart-wrap">
                <svg id="amortizationChart" class="amort-svg" viewBox="0 0 640 230"
                     role="img" tabindex="0"
                     aria-labelledby="amortChartTitle amortChartDesc">
                  <title id="amortChartTitle">Loan amortization over time</title>
                  <desc id="amortChartDesc"></desc>
                  <g id="amortChartBody">
                    <g id="amortGridLayer"></g>
                    <g id="amortBaseSeriesLayer"></g>
                    <g id="amortAccelSeriesLayer" class="svg-fade-layer"></g>
                    <g id="amortCursorLayer"></g>
                  </g>
                </svg>
              </div>
            </div>

            <div class="amort-extra-col">
              <form id="extraPaymentForm" class="extra-payment-form" novalidate>
                <label id="extraMonthlyLabel" class="field-label"
                       for="extraMonthlyPrincipal">Extra Monthly Principal</label>
                <div id="extraMonthlyControl" class="field-control">
                  <input id="extraMonthlyPrincipal" name="extra_monthly_principal"
                         type="text" inputmode="decimal" placeholder="0" autocomplete="off">
                  <span id="extraMonthlyUnit" class="field-unit">$/mo</span>
                </div>
                <div class="extra-actions">
                  <button id="applyExtraButton" type="submit"
                          class="btn btn-primary">Apply</button>
                  <button id="clearExtraButton" type="button"
                          class="btn btn-secondary" disabled>Clear</button>
                </div>
              </form>
              <div id="extraSavingsSummary" class="stat-strip savings-strip is-idle">
                <div class="stat-cell">
                  <div class="metric-label">Interest Saved</div>
                  <div id="extraInterestSaved" class="metric-value metric-positive">$0</div>
                  <div id="extraTotalInterestNote" class="metric-sub"></div>
                </div>
                <div class="stat-cell">
                  <div class="metric-label">Time Saved</div>
                  <div id="extraTimeSaved" class="metric-value metric-accelerated">0 mos</div>
                  <div id="extraPayoffNote" class="metric-sub"></div>
                </div>
                <div class="stat-cell">
                  <div class="metric-label">Monthly Outflow</div>
                  <div id="extraMonthlyOutflow" class="metric-value">$0/mo</div>
                  <div id="extraOutflowNote" class="metric-sub"></div>
                </div>
              </div>
              <div class="status-slot extra-status-slot">
                <div id="extraStatusNote" class="slot-item status-note">
                  Extra principal cuts interest without changing your base payment.
                </div>
                <div id="extraPaymentError"
                     class="callout callout-danger extra-error slot-item is-hidden-slot"
                     role="alert">
                  <svg class="callout-icon" width="16" height="16" viewBox="0 0 20 20"
                       fill="none" aria-hidden="true">
                    <circle cx="10" cy="10" r="7.25" stroke="currentColor" stroke-width="1.75"/>
                    <path d="M10 6.5V10.5M10 13.5H10.01" stroke="currentColor"
                          stroke-width="1.75" stroke-linecap="round"/>
                  </svg>
                  <span id="extraPaymentErrorText"></span>
                </div>
              </div>
              <div id="amortStatusAnnouncer" class="sr-only" role="status"
                   aria-live="polite" aria-atomic="true"></div>
            </div>
          </div>

          <div id="pmiDropoffBanner" class="callout callout-info milestone-banner is-neutral">
            <svg class="callout-icon" width="16" height="16" viewBox="0 0 20 20"
                 fill="none" aria-hidden="true">
              <circle cx="10" cy="10" r="7.25" stroke="currentColor" stroke-width="1.75"/>
              <path d="M10 9.25V13.5M10 6.5H10.01" stroke="currentColor"
                    stroke-width="1.75" stroke-linecap="round"/>
            </svg>
            <span id="pmiDropoffText">PMI Drop-Off: No conventional PMI active on this loan.</span>
          </div>

          <details id="scheduleDetails" class="schedule-details">
            <summary class="schedule-summary">
              <span class="schedule-summary-left">
                <svg class="schedule-chevron" width="16" height="16" viewBox="0 0 20 20"
                     fill="none" aria-hidden="true">
                  <path d="M7.5 5.5L12.5 10L7.5 14.5" stroke="currentColor"
                        stroke-width="1.75" stroke-linecap="round" stroke-linejoin="round"/>
                </svg>
                <span>Amortization Schedule</span>
              </span>
              <span id="scheduleMeta" class="schedule-meta"></span>
            </summary>
            <div class="schedule-body">
              <div class="schedule-controls">
                <div id="scheduleGranularitySwitch" class="seg-control schedule-toggle"
                     role="radiogroup" aria-label="Schedule interval">
                  <button type="button" role="radio" class="seg-option active"
                          data-granularity="yearly" aria-checked="true" tabindex="0">Yearly</button>
                  <button type="button" role="radio" class="seg-option"
                          data-granularity="monthly" aria-checked="false" tabindex="-1">Monthly</button>
                </div>
                <div id="scheduleSeriesSwitch" class="seg-control schedule-toggle"
                     role="radiogroup" aria-label="Schedule series">
                  <button type="button" role="radio" class="seg-option"
                          data-series="accelerated" aria-checked="false" tabindex="-1"
                          disabled>With Extra</button>
                  <button type="button" role="radio" class="seg-option active"
                          data-series="baseline" aria-checked="true" tabindex="0">Baseline</button>
                </div>
              </div>
              <div class="schedule-table-wrap" tabindex="0"
                   aria-label="Amortization schedule table">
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

      <section id="guidePage" class="hidden">
        <article class="card guide-card">
          {guide_html}
        </article>
      </section>
    </main>
  </div>

  <script>
    const DEFAULT_LOAN_TERM = "{default_term_str}";
    const DEFAULT_PMI_PLACEHOLDER = "{pmi_placeholder}";
    const DEFAULT_PMI_WARNING = {default_pmi_warning_json};
    const DOWN_PAYMENT_PLACEHOLDERS = {{
      dollars: "{down_payment_placeholder}",
      percent: "{down_payment_percent_placeholder}",
    }};
    const INITIAL_STATE = {initial_state_json};{_PAGE_SCRIPT}  </script>
</body>
</html>
"""
