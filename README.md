# Affordable

Affordable is a dual-mode mortgage calculator built with Python's standard library. Estimate either the maximum house price that fits your monthly budget (**Find Home Price**) or the monthly payment for a given house price (**Find Monthly Payment**), along with a monthly cost breakdown, total loan cost, principal, and interest.

## Requirements

- Python 3.9 or later (standard library only, no third-party packages required)

## Run Affordable

From the repository root, run:

```bash
python3 affordable/main.py
```

Affordable starts a local loopback server on `127.0.0.1` and opens the calculator in your default web browser. Select **Quit** in the sidebar or press `Ctrl+C` in the terminal to stop the server.

Optional flags:

- `--port <number>`: Bind a specific local port instead of choosing an available port automatically.
- `--no-browser`: Print the local URL without opening a browser window.

## Run Tests

From the repository root, run the standard-library test suite:

```bash
python3 -m unittest discover -s affordable/tests -t affordable
```

## Key Features

- **Dual-mode mortgage calculation**: Toggle between **Find Home Price** (reverse affordability from a target monthly payment) and **Find Monthly Payment** (standard payment from a home price) while keeping shared loan inputs.
- **Conventional and VA loan types**: Select **VA** to disable PMI and suppress the inline PMI notice, or stay on **Conventional** with non-blocking PMI guidance when putting less than 20% down.
- **Flexible down payment units**: Enter your down payment in dollars (`$`) or as a percentage of the home price (`%`) in both modes.
- **Full monthly cost breakdown**: Include and display principal and interest, property taxes, homeowner's insurance, HOA fees, and PMI.
- **Built-in user guide**: Read mortgage term explanations and step-by-step instructions inside the app.
- **Zero external dependencies**: Runs using Python's built-in `http.server`, `webbrowser`, and `unittest` modules.

## File Structure

```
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
    │   └── affordability_calculator.py
    ├── tests
    │   ├── __init__.py
    │   ├── test_models
    │   │   ├── __init__.py
    │   │   └── test_affordability_calculator.py
    │   └── test_views
    │       ├── __init__.py
    │       └── test_web_app.py
    └── views
        ├── __init__.py
        ├── controller.py
        ├── markdown_renderer.py
        └── web_app.py
```

## Contributing

See [CONTRIBUTING.md](CONTRIBUTING.md) for development workflow instructions.

## Contributors

- [Randy Shreeves](https://github.com/randy-shreeves)
- [Josh Voyles](https://github.com/Josh-Voyles)
- [Joey Garcia](https://github.com/YouKnowJoey)
- [Zaria Gibbs](https://github.com/princesszz)

## License

This project is licensed under the GPL-3.0 license. See [LICENSE](LICENSE) for details.
