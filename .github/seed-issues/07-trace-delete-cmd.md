# Add `agentforge trace delete <run_id>` CLI command

## Context

Traces accumulate under `~/.agentforge/traces/` and can only be deleted manually on disk today.

## Files to Touch

- `src/agentforge/events.py`
- `src/agentforge/cli.py`
- `tests/test_events.py`
- `tests/test_cli.py`

## Acceptance Criteria

- Add `JsonlTracer.delete_trace(run_id) -> bool`.
- Add `agentforge trace delete <run_id>` returning exit code `0` when deleted and `1` when missing.
- Add unit tests for both existing and missing trace IDs.

## Hint

Reuse `JsonlTracer.trace_path(run_id)` so path sanitization stays consistent.
