# FAQ

## Why does AgentForge not use the `openai` or `anthropic` Python SDKs?

Calling the HTTP endpoints directly with `httpx` keeps runtime dependencies to five packages (`httpx`, `pydantic`, `pyyaml`, `rich`, `typer`), puts retry and timeout behavior in one helper, and keeps vendor wire formats isolated inside `src/agentforge/providers/`.

## Why did `agentforge doctor` show `WARN Ollama not reachable`?

If you are not running Ollama locally, that warning is expected and does not cause `doctor` to fail. To use Ollama, start the server or set `OLLAMA_HOST` to your server URL.

## Why did `agentforge run` reject my YAML file with "raw secret"?

Config loading rejects fields named `api_key`, `apikey`, `secret`, or `password` with non-empty values, and rejects strings matching common key prefixes. Pass the environment variable name via `api_key_env` instead.

## How do I allow file writes or moves?

By default `allow_write` is `false`, so `write_file`, `move_file`, and `make_dir` are not registered. Set `allow_write: true` in the agent YAML or pass `--apply` to `agentforge run`. All paths are still restricted to the configured `workspace` directory.

## How do I allow a shell command?

Add the command prefix to `allowed_commands` in the agent YAML (for example, `python -m pytest`). Commands run with `shell=False` and an explicit argument list; anything outside the allowlist raises `SandboxError`.

## Where are memory and trace files stored?

- Memory database: `~/.agentforge/memory.db` (override with `AGENTFORGE_MEMORY_DB` or `memory.db_path`).
- Run traces: `~/.agentforge/traces/<run_id>.jsonl` (override with `AGENTFORGE_TRACES_DIR`).

## What happens if a model loops or hits `max_steps`?

The loop injects a corrective tool message on the third identical tool call and stops with `stop_reason="loop_detected"` on the fourth. Hitting `max_steps`, `max_total_tokens`, or `timeout_seconds` returns a `RunResult` with the corresponding `stop_reason` rather than raising.
