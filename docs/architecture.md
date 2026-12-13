# Architecture

AgentForge separates vendor wire formats, tool execution, memory, and orchestration behind small Pydantic v2 models.

## Layers

1. **Core types (`types.py`, `errors.py`)**: `Message`, `ToolCall`, `ToolResult`, `Usage`, `LLMResponse`, `ToolSpec`, and `RunResult`. All errors inherit from `AgentForgeError`.
2. **Providers (`providers/`)**: `OpenAICompatProvider`, `AnthropicProvider`, and `OllamaProvider` implement the `Provider` protocol using `httpx` directly. Only `providers/` knows vendor JSON formats.
3. **Tools (`tools/`)**: `@tool` builds a JSON Schema and Pydantic validation model from type hints and Google-style docstrings. Sync functions execute via `asyncio.to_thread` with timeouts and output capping.
4. **Memory (`memory/`)**: `ConversationBuffer` tracks token usage and summarizes older message groups without splitting `tool_calls` from their `tool` results. `MemoryStore` persists notes in SQLite with FTS5 and `bm25` ranking.
5. **Orchestration (`agent.py`, `planner.py`, `multi.py`)**:
   - `Agent.run` executes the bounded tool-use loop with concurrent tool calls and repeated-call detection.
   - `Executor.run` runs a validated DAG plan with bounded parallelism, replanning, and synthesis.
   - `Workflow.run` routes control across peer agents using `handoff` and scratchpad tools.
6. **Observability (`events.py`)**: `EventBus` dispatches structured `Event` objects to subscribers. `JsonlTracer` writes redacted JSONL files to `~/.agentforge/traces/<run_id>.jsonl`.
7. **CLI (`cli.py`)**: Typer commands wrapping config loading, runners, memory management, trace inspection, and `doctor`.
