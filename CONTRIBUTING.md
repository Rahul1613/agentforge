# Contributing

## Development Setup

```bash
git clone https://github.com/Rahul1613/agentforge.git
cd agentforge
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

Live provider tests under `tests/live/` are skipped unless `AGENTFORGE_LIVE=1` and the required API key are set.

## Branch and Commit Conventions

- Branch from `main` using a short descriptive name (`feat/trace-markdown`, `fix/retry-header`).
- Use conventional commits: `feat:`, `fix:`, `test:`, `docs:`, `chore:`, `ci:`.
- Keep changes focused; one logical change per pull request.

## Adding a Feature

1. Open an issue or Discussion describing the problem and expected API or CLI behavior.
2. Add the minimal implementation following existing module boundaries (`providers/`, `tools/`, `memory/`).
3. Add deterministic tests (use `ScriptedProvider` or `httpx.MockTransport` instead of real network calls).
4. Update the relevant page under `docs/` and `README.md` if user-facing behavior changed.

## Reporting a Bug

Use the Bug Report issue form and include the `agentforge` version, Python version, OS, reproduction steps, and expected versus actual output. Report security issues privately via [SECURITY.md](SECURITY.md).

## PR Checklist

- [ ] `ruff check src tests` passes
- [ ] `ruff format --check src tests` passes
- [ ] `mypy src` passes
- [ ] `pytest --cov=src/agentforge --cov-report=term-missing` passes (>= 85% coverage)
- [ ] Docs updated if public API, config, or CLI changed
- [ ] No emojis, TODOs, or secret-like strings added

## Response Times

Maintainers aim to respond to new issues and pull requests within 3 to 5 days. Security reports follow the timeline in [SECURITY.md](SECURITY.md).
