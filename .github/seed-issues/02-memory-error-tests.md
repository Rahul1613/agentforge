# Add unit tests for `MemoryStore` error paths

## Context

`src/agentforge/memory/long_term.py` is currently at 83% coverage. Error branches for empty text, invalid DB paths, and SQLite failures are uncovered.

## Files to Touch

- `tests/test_memory_long_term.py`

## Acceptance Criteria

- Test that `MemoryStore.add("")` raises `MemoryError`.
- Test that `MemoryStore.search("...")` with punctuation-only input returns `[]`.
- Test that opening a directory path as a SQLite DB raises `MemoryError`.

## Hint

Use `tmp_path` from pytest to test directory-as-DB failure cleanly.
