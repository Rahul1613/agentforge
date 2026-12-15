# Changelog

Format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/) and Semantic Versioning.

## [0.1.2] - 2026-12-15

### Added

- `agentforge memory delete <id>` CLI subcommand (`#13`, closes `#8`).
- `agentforge trace delete <run_id>` CLI subcommand and `JsonlTracer.delete_trace` (`#16`, closes `#7`).
- `agentforge config validate <path>` CLI subcommand for agent and workflow YAML files (`#18`, closes `#5`).
- `agentforge trace export <run_id>` Markdown table exporter (`#19`, closes `#1`).
- RFC 7231 HTTP-date parsing for `Retry-After` headers (`#15`, closes `#3`).
- Unit tests for `MemoryStore` error paths (`#14`, closes `#2`) and `build_agent_from_config` (`#17`, closes `#6`).

### Changed

- Marked trace Markdown export complete in the README roadmap (`#20`).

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
