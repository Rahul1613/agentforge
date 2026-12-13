# Add `agentforge config validate <path>` CLI command

## Context

Users writing new agent or workflow YAML files currently have to start a run to verify their YAML passes Pydantic and secret checks.

## Files to Touch

- `src/agentforge/cli.py`
- `tests/test_cli.py`

## Acceptance Criteria

- Add `agentforge config validate <path>` supporting both agent and workflow YAML files (or a `--workflow` flag).
- Exit `0` with a short summary on valid configs and exit `2` with the formatted `ConfigError` on invalid configs.
- Add CLI tests for valid and invalid YAML files.

## Hint

Call `load_agent_config` or `load_workflow_config` from `src/agentforge/config.py`.
