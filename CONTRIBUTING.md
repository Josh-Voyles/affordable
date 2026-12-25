# Contributing to Affordable

## Local setup

Affordable uses only the Python standard library. You do not need to install external packages to run the application or its test suite.

1. Clone the repository:

```bash
git clone https://github.com/Josh-Voyles/affordable
cd affordable
```

2. Pull the latest `develop` branch before starting work:

```bash
git pull origin develop
```

3. Create a branch for your change:

```bash
git checkout -b feature-or-bugfix-name
```

## Running locally

Start the application:

```bash
python3 affordable/main.py
```

Run the test suite:

```bash
python3 -m unittest discover -s affordable/tests -t affordable -v
```

To check automatic recalculation, open a fresh local calculator tab and run [test_recalculation.js](affordable/tests/test_views/test_recalculation.js) in the browser console.

Run the `flake8` lint and complexity checks enforced by CI:

```bash
flake8 affordable --count --select=E9,F63,F7,F82 --show-source --statistics
flake8 affordable --count --max-complexity=10 --max-line-length=127 --statistics
```

## Submitting changes

1. Stage and commit your changes:

```bash
git add <files>
git commit -m "See: #<issue_number> <your_commit_message>"
```

2. Push your branch to GitHub:

```bash
git push origin feature-or-bugfix-name
```

3. Open a pull request targeting the `develop` branch.

4. After your pull request merges, delete your local branch:

```bash
git checkout develop
git branch -D feature-or-bugfix-name
```
