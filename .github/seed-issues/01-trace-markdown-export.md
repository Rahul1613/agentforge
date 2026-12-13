# Add `agentforge trace export <run_id>` Markdown exporter

## Context

`agentforge trace show <run_id>` prints a Rich table to the terminal, which is hard to paste into bug reports or pull requests.

## Files to Touch

- `src/agentforge/cli.py`
- `src/agentforge/events.py`
- `tests/test_cli.py`

## Acceptance Criteria

- Add a helper to format a list of `Event` objects as a Markdown table.
- Add `agentforge trace export <run_id> [--output path]` that prints to stdout or writes to the given file.
- Add a unit test verifying output contains timestamps, event types, and agent names.

## Hint

Reuse `JsonlTracer().load_trace(run_id)` from `src/agentforge/events.py`.
