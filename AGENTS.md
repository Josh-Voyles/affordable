# Affordable agent guide

Affordable is a dual-mode mortgage calculator built on the Python 3.11+ standard library with template-rendered HTML, CSS, and zero-dependency ES modules. Keep runtime dependencies at zero. `flake8` and `pylint` are dev tools only. Base pull requests against `develop`.

## Verification gates

Run all commands from the repository root (the directory containing `pyproject.toml`). Never run them from the nested `affordable/` subdirectory.

```bash
python3 -m unittest discover -s affordable/tests -t affordable -v
pylint affordable --fail-under=10
flake8 affordable --count --select=E9,F63,F7,F82 --show-source --statistics
flake8 affordable --count --max-complexity=10 --max-line-length=127 --statistics
```

Follow these verification rules before reporting work complete:

- Run `python3 affordable/main.py` and verify affected behavior in a browser or test harness after changing routes, templates, styles, or scripts.
- Run `pylint affordable --fail-under=10` locally on every Python change. CI in `.github/workflows/python-app.yml` runs `unittest` and `flake8`, not `pylint`.
- Never add `# pylint: disable=...` pragmas or expand `disable` in `pyproject.toml`. Refactor into smaller helpers or frozen context dataclasses instead.

## Architecture and Python rules

Preserve the import layout, Python style, and security boundaries:

- `affordable/` has no `__init__.py` and is the import root. Import `models.*`, `views.*`, and `main`, never `affordable.*`.
- `affordable/main.py` owns CLI wiring and is tested in `affordable/tests/test_views/test_web_app.py`. `affordable/models/__init__.py` re-exports the public model API.
- Start every non-empty `.py` file with `from __future__ import annotations`. Use PEP 604 unions (`X | None`), PEP 585 generics, frozen `@dataclass(frozen=True)` models with `tuple` sequences, and `TypedDict` schemas for `.to_dict()`.
- Keep zero inline `#` comments and zero module docstrings in Python files. Add single-line docstrings only on public classes or functions whose contract needs clarification.
- Keep unit tests deterministic and in-memory without binding ports (see `_MemorySocket` in `affordable/tests/test_views/test_web_app.py`).
- Preserve HTTP, CSP, template key-set, inline JSON, and Markdown escaping guards in `affordable/views/`. Tests in `affordable/tests/test_views/` pin those contracts.
- Register every served CSS and JS file in `STATIC_ASSETS` (`affordable/views/page.py`). `test_web_app.py` crawls ES module imports and fails on unregistered or unreferenced assets.

## Calculator accuracy and invariants

When changing `affordable/models/` or `affordable/views/api.py`, verify every formula and boundary in `affordable/tests/`:

- Derive expected test values from closed-form formulas or independent arithmetic. Never copy unverified implementation output into assertions.
- Preserve zero-drift accounting identities and boundary tests in `affordable/tests/test_models/`. Reverse-to-forward `home_sale` equality holds when `cash_limited_max_price` is inactive. Optimality brackets hold when `cash_limited_max_price > 0` and below `2^53`.
- Reject `bool`, non-finite, negative, and raw-string `Enum` model inputs, plus `buyer_closing_cost_percent >= 100.0` and API `loan_term` outside `ALLOWED_LOAN_TERMS` (`(30, 15)`). Normalize `-0.0` to `0.0`.
- Keep stable formulas: `-math.expm1(-n * math.log1p(r))`, `(100.0 - dp_pct) / 100.0`, and `math.nextafter` in `refine_max_whole_dollar`. Never substitute `(1 + r) ** n`, `1.0 - dp_pct / 100.0`, or linear loops.
- Compute `total_loan_cost` from unrounded `principal_and_interest * (loan_term * 12.0)` clamped at `total_loan_principal`.
- Round monthly breakdowns with `_hamilton_round_components` (`_ROUNDING_TIE_ORDER`), which preserves exact integers and zeros. Apportion schedules with `apportion_sequence`. Derive `monthly_breakdown_shares` from rounded `RoundedMonthlyBreakdown`.
- Keep distinct 20% PMI threshold rounding. Buy-only dollar mode rounds `down_payment_percent` to the nearest integer (`19.6%` becomes `20%`). Sell-and-buy `SALE_PROCEEDS` and `CUSTOM` + `DOLLARS` floor below 20% to tenths (`(dp * 1000) // home_price / 10.0`). `CUSTOM` + `PERCENT` keeps the entered percent.
- Isolate `extra_monthly_principal` to accelerated payoff so it never alters qualification `home_price` or base `monthly_payment`.
- Preserve edge regimes:
  - `home_price == 0` zeroes HOA and all monthly components. All-cash (`principal == 0`) zeroes PMI.
  - VA loans zero PMI. The model validates `pmi` first, while `views/api.py` skips raw `pmi` for VA.
  - Conventional loans with explicit `pmi > 0` at `>= 20%` down charge monthly PMI with `request_80_month == 0` and `estimated_total_pmi == 0`. `auto_78_month` stays positive below `22%`.
  - Reverse percent mode at `100%` down with `0%` tax and insurance raises `ValueError` when `budget >= hoa` and returns `0` when `budget < hoa`.

## Frontend, design, and accessibility

Treat `affordable/views/static/styles.css` as the single source of truth for `:root` tokens, typography, layout, and breakpoints (`899px`, `639px`, `559px`, `419px`). Follow these rules:

- Use existing `:root` custom properties and never hardcode hex colors in new CSS. Read JS theme colors via `readTheme()` in `affordable/views/static/js/utils.js` and keep its fallback hex values synced.
- Keep the UI light-mode only with system fonts (`--font-sans`, `--font-mono`), `tabular-nums lining-nums` on numbers, `scrollbar-gutter: stable`, and zero `z-index`. Restrict `box-shadow` to `.field-control:focus-within:not(.field-control-disabled)` and `.stacked-segment` dividers.
- Never add `<dialog>`, `showModal`, or modal overlays. Swap notices inside `.status-slot` Grid layers. `.summary-footer-slot` priority is `#saleNotice`, then `#pmiNotice`, then `#summaryEmptyState`.
- Keep form and chart contracts: suffix units only, form-level errors, `#homeSalePanel` draft retention, VA locking `#pmi` to `"No PMI"`, and line-only SVG `#amortizationChart` with docked `#amortReadout`. Lock `#downPayment` only when `#sellingHomeSwitch` and `#useSaleProceedsCheckbox` are both active.
- Use `16x16` `stroke-width="1.75"` `currentColor` inline SVGs for UI icons. Respect `prefers-reduced-motion` in CSS and JS `scrollIntoView`. Keep `Arrow`, `Home`, and `End` navigation on tabs, `bindRadioGroup`, and `#amortizationChart`.
- Never use `<style>`, `style="..."`, `on*=`, `innerHTML`, `outerHTML`, `insertAdjacentHTML`, or `document.write` in HTML or `affordable/views/static/js/*.js`. Build DOM nodes via `textContent`, `createElement`, `createElementNS`, and `replaceChildren`.
- Move focus to a visible fallback control before setting `inert` or `disabled` on a region containing `document.activeElement`.
