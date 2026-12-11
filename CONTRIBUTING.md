# Contributing

Issues and focused pull requests are welcome.

## Development

Use Python 3.11 or newer. After cloning the complete application source, create a virtual environment and install development dependencies:

```bash
python -m venv .venv
python -m pip install -r requirements.txt -r requirements-dev.txt
python -m pytest -q
```

Activate the virtual environment before installing dependencies (see README).

## Changes

- Keep domain calculations independent of HTTP and persistence.
- Add regression tests for changes to ranking, constraints, validation or data access.
- Preserve the source and snapshot date of catalog entries.
- Document changes to public behavior and avoid unrelated refactoring.
- Never commit local databases, secrets, credentials or virtual environments.
- Do not introduce third-party media or datasets without verifying redistribution rights.

Describe the purpose of the pull request, the test results and any known limitations.
