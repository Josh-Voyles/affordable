# Affordable

Affordable is a dual-mode mortgage calculator built with the Python standard library. Estimate the maximum home price that fits a monthly housing budget (**Find Home Price**) or the monthly payment for a purchase price (**Find Monthly Payment**), including optional current-home sale proceeds, a monthly cost breakdown, lifetime totals, and an interactive loan amortization schedule.

## Requirements

- Python 3.11 or later (tested in CI on Python 3.11 and 3.12; standard library only, no third-party runtime packages required)

## Run Affordable

From the repository root, start the web server:

```bash
python3 affordable/main.py
```

Affordable listens at `http://127.0.0.1:8000/`. Open that URL in a web browser, and press `Ctrl+C` in the terminal to stop the server.

Optional flags:

- `--host <address>` binds a specific host address (default `127.0.0.1`).
- `--port <number>` binds a specific port (default `8000`).

## Run tests and lint

From the repository root, run the standard-library test suite:

```bash
python3 -m unittest discover -s affordable/tests -t affordable -v
```

Run the same `flake8` checks that CI enforces:

```bash
flake8 affordable --count --select=E9,F63,F7,F82 --show-source --statistics
flake8 affordable --count --max-complexity=10 --max-line-length=127 --statistics
```

## Key features

- **Dual-mode mortgage calculation.** Switch between **Find Home Price** and **Find Monthly Payment** while preserving shared loan assumptions, unit toggles, loan type, and current-home sale inputs.
- **Estimated cash to close and buyer closing costs.** Estimate upfront cash needed (down payment, editable buyer closing costs with a 3% default, and any upfront VA funding fee) for both buy-only and sell-and-buy scenarios without distorting monthly payments.
- **Sell-and-buy transition planning.** Toggle **Selling a current home?** to calculate net sale proceeds, cash to close, cash left over or shortfall, reserve shortfall, and monthly payment delta, or apply a custom down payment target.
- **Conventional, VA, and FHA purchases.** Conventional loans offer PMI guidance below 20% down. VA loans exclude PMI and let you [finance the VA funding fee, pay at closing, or select an exemption](affordable/docs/user_guide.md#how-does-affordable-calculate-the-va-funding-fee). FHA estimates default to 3.5% down, finance the whole-dollar upfront mortgage insurance premium, and include first-year monthly MIP in both modes. See the [user guide](affordable/docs/user_guide.md#how-does-affordable-estimate-an-fha-purchase) for eligibility assumptions and HUD sources.
- **Flexible input units.** Enter down payments in dollars (`$`) or percent (`%`), and enter property tax and homeowner's insurance in dollars per year (`$/yr`) or percent per year (`%/yr`) in either mode.
- **Monthly cost breakdown and lifetime totals.** Inspect principal and interest (P&I), property tax, homeowner's insurance, HOA fees, and mortgage insurance as whole-dollar amounts and percentage shares. The amortization section shows scheduled FHA premiums separately from total P&I.
- **Interactive loan amortization and extra principal simulator.** Explore balance, equity, and cumulative interest by year, view conventional 80% and 78% LTV PMI drop-off milestones, simulate extra monthly principal savings, and expand yearly or monthly schedules.
- **Built-in user guide.** Read mortgage term explanations and step-by-step instructions directly in the application.
- **Zero external runtime dependencies.** Uses Python's built-in `http.server` and `unittest` modules with static CSS and native ES modules served under a strict Content Security Policy.

## File structure

```text
.
├── CONTRIBUTING.md
├── LICENSE
├── README.md
└── affordable
    ├── docs
    │   └── user_guide.md
    ├── main.py
    ├── models
    │   ├── __init__.py
    │   ├── amortization.py
    │   ├── fha.py
    │   ├── mortgage.py
    │   ├── scenario.py
    │   ├── sell_and_buy.py
    │   └── va.py
    ├── tests
    │   ├── __init__.py
    │   ├── test_models
    │   │   ├── __init__.py
    │   │   ├── test_amortization.py
    │   │   ├── test_cash_to_close.py
    │   │   ├── test_fha.py
    │   │   ├── test_mortgage.py
    │   │   ├── test_scenario.py
    │   │   └── test_sell_and_buy.py
    │   └── test_views
    │       ├── __init__.py
    │       ├── test_api.py
    │       ├── test_closing_costs_api.py
    │       ├── test_markdown_renderer.py
    │       ├── test_page.py
    │       ├── test_recalculation.js
    │       └── test_web_app.py
    └── views
        ├── __init__.py
        ├── api.py
        ├── markdown_renderer.py
        ├── page.py
        ├── static
        │   ├── js
        │   │   ├── amortization.js
        │   │   ├── amortization_chart.js
        │   │   ├── app.js
        │   │   ├── form.js
        │   │   ├── summary.js
        │   │   └── utils.js
        │   └── styles.css
        ├── templates
        │   └── index.html
        └── web_app.py
```

## Contributing

Read [CONTRIBUTING.md](CONTRIBUTING.md) for local setup, testing, linting, and pull request steps.

## Contributors

- [Randy Shreeves](https://github.com/randy-shreeves)
- [Josh Voyles](https://github.com/Josh-Voyles)
- [Joey Garcia](https://github.com/YouKnowJoey)
- [Zaria Gibbs](https://github.com/princesszz)

## License

This project is licensed under the GPL-3.0 license. Read [LICENSE](LICENSE) for full terms.
