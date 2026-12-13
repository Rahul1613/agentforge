# Add unit test coverage for `build_agent_from_config`

## Context

`build_agent_from_config` in `src/agentforge/agent.py` is currently uncovered by unit tests.

## Files to Touch

- `tests/test_agent.py`

## Acceptance Criteria

- Test constructing an `Agent` from an `AgentConfig` using a `ScriptedProvider`.
- Verify tool filtering obeys `config.tools` and `allow_write=False` omits write tools.
- Verify `memory.long_term=True` initializes a `MemoryStore` at `memory.db_path`.

## Hint

Pass `provider=ScriptedProvider(...)` directly to `build_agent_from_config`.
