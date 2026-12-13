# Changelog

Format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/) and Semantic Versioning.

## [0.1.1] - 2026-12-13

### Added

- `degrees` and `radians` functions in `calc` (`#12`, closes `#4`).
- Terminal demo GIF (`assets/demo.gif`) and social preview image (`assets/social-preview.png`).

### Fixed

- CI `pip-audit` now skips the editable local package cleanly (`--skip-editable`).
- Link Check excludes the 404 upstream Mozilla reference URL in `CODE_OF_CONDUCT.md`.

## [0.1.0] - 2026-12-13

### Added

- Core Pydantic v2 types (`Message`, `ToolCall`, `ToolResult`, `Usage`, `LLMResponse`, `ToolSpec`, `RunResult`).
- Direct `httpx` providers for OpenAI-compatible chat completions, Anthropic Messages API, and Ollama `/api/chat` with shared retry/backoff logic.
- `@tool` decorator with JSON Schema generation from type hints and Google-style docstrings, plus `ToolRegistry`.
- Built-in tools: workspace-sandboxed filesystem, guarded `http_get`, AST-based `calc`, MediaWiki Wikipedia search/summary, allowlisted `run_command`, and memory `remember`/`recall`.
- Short-term windowed `ConversationBuffer` with LLM summarization and tool-call pairing preservation.
- Long-term SQLite + FTS5 memory store with `bm25` ranking and `user_version` migrations.
- `Agent` tool-use loop with limits, concurrent tool calls, and repeated-call detection.
- `Planner` and `Executor` with DAG validation, parallel step execution, replanning, and synthesis.
- Multi-agent `Workflow` with peer handoffs, shared scratchpad, ping-pong detection, and `max_handoffs`.
- Async `EventBus` and `JsonlTracer` with recursive secret redaction.
- Typer CLI (`agentforge`) with `run`, `chat`, `workflow run`, `agents list`, `tools list`, `memory`, `trace`, and `doctor`.
- Example configs for `research`, `coder`, `organizer`, and `workflow`.
