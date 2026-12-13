# AgentForge

A minimal Python AI agent framework with direct HTTP providers, sandboxed tools, SQLite memory, DAG planning, and multi-agent handoffs.

## Install

From source:

```bash
git clone https://github.com/agentforge/agentforge.git
cd agentforge
python3.12 -m venv .venv
source .venv/bin/activate
pip install -e ".[dev]"
```

From PyPI (when published):

```bash
pip install agentforge
```

## Quickstart

Check your environment and run an example agent:

```bash
agentforge doctor
export OPENAI_API_KEY=...
agentforge run research "Compare the orbital periods of Mars and Ceres"
```

With a local Ollama server:

```bash
agentforge run research --provider ollama --model qwen2.5:7b "Summarize SQLite FTS5"
```

## Features

- Provider-neutral Pydantic v2 message and tool types; no vendor SDKs required.
- Direct `httpx` providers for OpenAI-compatible chat completions, Anthropic Messages, and Ollama `/api/chat` with exponential backoff and `Retry-After` support.
- `@tool` decorator generating JSON Schema from type hints and Google-style docstrings.
- Built-in tools: workspace-sandboxed filesystem, guarded `http_get`, AST-based `calc`, MediaWiki Wikipedia search/summary, allowlisted `run_command`, and memory `remember`/`recall`.
- Short-term conversation buffer with LLM summarization that preserves tool-call/result pairs.
- Long-term SQLite + FTS5 memory store with `bm25` ranking and `user_version` migrations.
- Bounded agent loop with concurrent tool calls, step/token/time limits, and repeated-call detection.
- Planner-executor mode with DAG validation, parallel step execution, replanning, and synthesis.
- Multi-agent workflows with peer handoffs, shared scratchpad, ping-pong detection, and `max_handoffs`.
- Async event bus and JSONL tracer with recursive secret redaction.

## Architecture

```mermaid
flowchart LR
    CLI[CLI / Python API] --> CFG[YAML Config]
    CFG --> A[Agent Loop]
    CFG --> P[Planner / Executor]
    CFG --> W[Multi-Agent Workflow]
    A --> PR[Providers: OpenAI-compat / Anthropic / Ollama]
    A --> TR[ToolRegistry & Built-ins]
    A --> MEM[Short-term Buffer & SQLite FTS5]
    P --> A
    W --> A
    A --> EV[EventBus]
    EV --> JSONL[JSONL Tracer]
```

## Concepts

### Tools

Decorate any typed Python function with `@tool`:

```python
from agentforge import ToolRegistry, tool

@tool
def add(a: int, b: int) -> int:
    """Add two integers.

    Args:
        a: First integer.
        b: Second integer.
    """
    return a + b

registry = ToolRegistry([add])
```

### Memory

Long-term notes are stored in SQLite with FTS5 search (`~/.agentforge/memory.db` by default):

```python
from agentforge import MemoryStore

store = MemoryStore()
store.add("Use pytest -q for unit tests", agent="coder", tags=["testing"])
matches = store.search("pytest", agent="coder", limit=3)
store.close()
```

### Planner

Enable `mode: planned` in YAML or pass `--planned` to `agentforge run`. The planner requests a strict JSON DAG, retries once on validation failure, rejects cycles, runs independent steps in parallel, replans on failure up to `max_replans`, and synthesizes a final answer.

### Multi-Agent Workflows

Define agents, `peers`, `entry`, and `max_handoffs` in a workflow YAML file and run it with:

```bash
agentforge workflow run examples/workflow/workflow.yaml "Write a factual note on SQLite FTS5"
```

## Providers

| Provider | Config name | Endpoint | Auth env var |
| --- | --- | --- | --- |
| OpenAI-compatible | `openai_compat` | `{base_url}/chat/completions` | `OPENAI_API_KEY` (or `api_key_env`) |
| Anthropic | `anthropic` | `{base_url}/v1/messages` | `ANTHROPIC_API_KEY` (or `api_key_env`) |
| Ollama | `ollama` | `{host}/api/chat` | None |

## Safety Model

- Filesystem tools resolve every path against a configured workspace root and block traversal and symlink escapes. Write tools (`write_file`, `move_file`, `make_dir`) are only registered when `allow_write: true` (or `--apply`).
- `run_command` runs with `shell=False`, an argument list only, workspace `cwd`, timeout, output cap, and an explicit prefix allowlist.
- `http_get` allows text content types only, enforces size and timeout caps, and blocks private, loopback, and link-local IP addresses unless `allow_private_http: true`.
- Config loading rejects fields and values resembling raw API keys.
- Trace payloads redact sensitive keys and token patterns before writing JSONL.
- Agent runs enforce `max_steps`, `max_total_tokens`, `timeout_seconds`, and repeated-call detection.

## Documentation

- [Architecture](docs/architecture.md)
- [Providers](docs/providers.md)
- [Tools](docs/tools.md)
- [Memory](docs/memory.md)
- [Multi-Agent](docs/multi-agent.md)
- [Writing Agents](docs/writing-agents.md)

## Roadmap

- Streaming provider responses
- Optional MCP tool adapter
- Per-step token budgets inside planned runs

## Contributing

See [CONTRIBUTING.md](CONTRIBUTING.md). Licensed under the [MIT License](LICENSE).
