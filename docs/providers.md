# Providers

AgentForge calls provider HTTP APIs directly with `httpx`. No vendor SDKs are installed.

## Shared Retry Policy

All providers call `post_json_with_retry`:

- Retries on HTTP `429`, `500`, `502`, `503`, `504`, timeouts, and network errors.
- Respects numeric `Retry-After` headers when present (capped at 60 seconds).
- Uses exponential backoff otherwise.
- Raises `ProviderError` containing status code and a trimmed response body.

## Invalid Tool Arguments

If a model returns malformed JSON for tool arguments, `parse_tool_arguments` stores the message in `ToolCall.parse_error` instead of raising. `Tool.execute` returns it as an `is_error=True` `ToolResult` so the model can correct itself on the next step.

## Supported Providers

### `openai_compat`

Posts to `{base_url}/chat/completions`. Works with OpenAI, OpenRouter, Groq, Together, LM Studio, and vLLM by setting `base_url` and `api_key_env`.

### `anthropic`

Posts to `{base_url}/v1/messages` with the `anthropic-version` header. System messages are joined into the top-level `system` field, and `tool` messages are grouped into `tool_result` blocks inside user turns.

### `ollama`

Posts to `{host}/api/chat` with `stream: false`. Defaults to `OLLAMA_HOST` or `http://localhost:11434`. No API key required.
