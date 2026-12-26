from __future__ import annotations

from collections.abc import Mapping
import html
import json
from pathlib import Path
import re

from models.fha import MIN_DOWN_PERCENT
from views.api import ALLOWED_LOAN_TERMS, FormDefaults, PMI_WARNING_MESSAGE
from views.markdown_renderer import render_markdown

APP_TITLE = "Affordable"
MISSING_GUIDE_MESSAGE = (
    "File Not Found: Please open an issue -> https://github.com/Josh-Voyles/affordable/issues"
)
_VIEWS_DIR = Path(__file__).resolve().parent
DEFAULT_GUIDE_PATH = _VIEWS_DIR.parent / "docs" / "user_guide.md"
_INDEX_TEMPLATE_PATH = _VIEWS_DIR / "templates" / "index.html"
_STATIC_DIR = _VIEWS_DIR / "static"
_JS_DIR = _STATIC_DIR / "js"
_CSS_CONTENT_TYPE = "text/css; charset=utf-8"
_JS_CONTENT_TYPE = "text/javascript; charset=utf-8"

STATIC_ASSETS: dict[str, tuple[Path, str]] = {
    "/static/styles.css": (_STATIC_DIR / "styles.css", _CSS_CONTENT_TYPE),
    "/static/js/utils.js": (_JS_DIR / "utils.js", _JS_CONTENT_TYPE),
    "/static/js/form.js": (_JS_DIR / "form.js", _JS_CONTENT_TYPE),
    "/static/js/summary.js": (_JS_DIR / "summary.js", _JS_CONTENT_TYPE),
    "/static/js/amortization_chart.js": (
        _JS_DIR / "amortization_chart.js",
        _JS_CONTENT_TYPE,
    ),
    "/static/js/amortization.js": (_JS_DIR / "amortization.js", _JS_CONTENT_TYPE),
    "/static/js/app.js": (_JS_DIR / "app.js", _JS_CONTENT_TYPE),
}

_TEMPLATE_TOKEN_RE = re.compile(r"\{\{([a-zA-Z0-9_]+)\}\}")


def load_guide(guide_path: Path = DEFAULT_GUIDE_PATH) -> str:
    try:
        return guide_path.read_text(encoding="utf-8")
    except FileNotFoundError:
        return MISSING_GUIDE_MESSAGE


def serialize_inline_json(value: object) -> str:
    """Serialize value to JSON safe for embedding inside HTML script tags."""
    return (
        json.dumps(value, separators=(",", ":"))
        .replace("<", "\\u003c")
        .replace(">", "\\u003e")
        .replace("&", "\\u0026")
        .replace("\u2028", "\\u2028")
        .replace("\u2029", "\\u2029")
    )


def render_template(template: str, context: Mapping[str, str]) -> str:
    used_keys: set[str] = set()

    def _replace(match: re.Match[str]) -> str:
        key = match.group(1)
        if key not in context:
            raise KeyError(f"Missing template key: {key}")
        used_keys.add(key)
        return context[key]

    rendered = _TEMPLATE_TOKEN_RE.sub(_replace, template)
    unused_keys = set(context) - used_keys
    if unused_keys:
        names = ", ".join(sorted(unused_keys))
        raise KeyError(f"Unknown template keys: {names}")
    return rendered


def _format_default(value: float, decimals: int | None = None) -> str:
    if decimals is not None:
        return f"{value:.{decimals}f}"
    if value.is_integer():
        return str(int(value))
    return str(value)


def _render_term_option(term: int, *, is_default: bool) -> str:
    selected = " selected" if is_default else ""
    return f'<option value="{term}"{selected}>{term}</option>'


def _render_term_button(term: int, *, is_default: bool) -> str:
    active_class = " active" if is_default else ""
    checked = "true" if is_default else "false"
    tabindex = "0" if is_default else "-1"
    return (
        f'<button id="loanTerm{term}Btn" type="button" role="radio" '
        f'class="seg-option{active_class}" data-loan-term="{term}" '
        f'aria-checked="{checked}" tabindex="{tabindex}">{term} yrs</button>'
    )


def _build_template_context(
    *,
    defaults: FormDefaults,
    default_term: int,
    guide_html: str,
) -> dict[str, str]:
    term_options = "\n".join(
        _render_term_option(term, is_default=term == default_term)
        for term in ALLOWED_LOAN_TERMS
    )
    term_buttons = "\n".join(
        _render_term_button(term, is_default=term == default_term)
        for term in ALLOWED_LOAN_TERMS
    )
    bootstrap = {
        "default_loan_term": str(default_term),
        "default_pmi_placeholder": _format_default(defaults.pmi, decimals=2),
        "default_pmi_warning": PMI_WARNING_MESSAGE,
        "down_payment_placeholders": {
            "dollars": _format_default(defaults.down_payment),
            "percent": _format_default(defaults.down_payment_percent),
        },
        "property_tax_placeholders": {
            "percent": _format_default(defaults.property_tax),
            "dollars": _format_default(defaults.property_tax_dollars),
        },
        "house_insurance_placeholders": {
            "percent": _format_default(defaults.house_insurance),
            "dollars": _format_default(defaults.house_insurance_dollars),
        },
    }
    return {
        "escaped_title": html.escape(APP_TITLE),
        "escaped_pmi_warning": html.escape(PMI_WARNING_MESSAGE),
        "monthly_placeholder": _format_default(defaults.monthly_payment),
        "home_price_placeholder": _format_default(defaults.home_price),
        "down_payment_placeholder": _format_default(defaults.down_payment),
        "fha_down_payment_placeholder": _format_default(MIN_DOWN_PERCENT),
        "interest_placeholder": _format_default(defaults.interest_rate),
        "hoa_placeholder": _format_default(defaults.hoa_monthly),
        "tax_placeholder": _format_default(defaults.property_tax),
        "pmi_placeholder": _format_default(defaults.pmi, decimals=2),
        "insurance_placeholder": _format_default(defaults.house_insurance),
        "selling_cost_placeholder": _format_default(defaults.selling_cost_percent),
        "buyer_closing_placeholder": _format_default(
            defaults.buyer_closing_cost_percent
        ),
        "term_options": term_options,
        "term_buttons": term_buttons,
        "guide_html": guide_html,
        "bootstrap_json": serialize_inline_json(bootstrap),
    }


def render_page(
    *,
    guide_path: Path = DEFAULT_GUIDE_PATH,
    defaults: FormDefaults = FormDefaults(),
) -> str:
    guide_html = render_markdown(load_guide(guide_path))
    default_term = (
        defaults.loan_term
        if defaults.loan_term in ALLOWED_LOAN_TERMS
        else ALLOWED_LOAN_TERMS[0]
    )
    context = _build_template_context(
        defaults=defaults,
        default_term=default_term,
        guide_html=guide_html,
    )
    template = _INDEX_TEMPLATE_PATH.read_text(encoding="utf-8")
    return render_template(template, context)
