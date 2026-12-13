# Add `memory_delete` CLI subcommand

## Context

`MemoryStore.delete(memory_id)` exists in `src/agentforge/memory/long_term.py`, but the CLI only exposes `add`, `search`, `list`, and `clear`.

## Files to Touch

- `src/agentforge/cli.py`
- `tests/test_cli.py`

## Acceptance Criteria

- Add `agentforge memory delete <id>` calling `MemoryStore.delete`.
- Print confirmation on deletion and exit `1` if the ID does not exist.
- Add a CLI test covering delete and missing ID behavior.

## Hint

Follow the pattern of `memory_add` and `memory_list` in `src/agentforge/cli.py`.
