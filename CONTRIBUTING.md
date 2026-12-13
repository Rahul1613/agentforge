# Contributing

## Setup

Create a Python 3.11+ virtual environment and install the package in editable mode with dev tools:

```bash
python3.12 -m venv .venv
source .venv/bin/activate
pip install -e ".[dev]"
```

## Checks

Run these before opening a pull request:

```bash
ruff check src tests
ruff format --check src tests
mypy src
pytest --cov=src/agentforge --cov-report=term-missing
```

Live provider tests live under `tests/live/` and are skipped unless `AGENTFORGE_LIVE=1` is set
along with the required API key.

## Style

- Python 3.11+, type hints on all public functions and methods.
- Short modules (under ~300 lines) with small functions and early returns.
- No emojis in code, docs, CLI output, or commit messages.
- Comment only the reason behind a non-obvious decision.
- Errors derive from `AgentForgeError` with messages stating what failed and what to do.
- Every README feature must work and have a test.

## Commit Format

Use conventional commits:

- `feat: ...`
- `fix: ...`
- `test: ...`
- `docs: ...`
- `chore: ...`
- `ci: ...`
