"""Ollama native /api/chat provider using direct HTTP calls."""

import os
from typing import Any

import httpx

from agentforge.errors import ProviderError
from agentforge.providers.base import parse_tool_arguments, post_json_with_retry
from agentforge.types import LLMResponse, Message, ToolCall, ToolSpec, Usage


def _to_wire_messages(messages: list[Message]) -> list[dict[str, Any]]:
    wire: list[dict[str, Any]] = []
    for msg in messages:
        entry: dict[str, Any] = {"role": msg.role, "content": msg.content}
        if msg.role == "assistant" and msg.tool_calls:
            entry["tool_calls"] = [
                {
                    "function": {
                        "name": call.name,
                        "arguments": call.arguments,
                    }
                }
                for call in msg.tool_calls
            ]
        wire.append(entry)
    return wire


def _to_wire_tools(tools: list[ToolSpec]) -> list[dict[str, Any]]:
    return [
        {
            "type": "function",
            "function": {
                "name": spec.name,
                "description": spec.description,
                "parameters": spec.parameters,
            },
        }
        for spec in tools
    ]


class OllamaProvider:
    """Provider for a local or remote Ollama server."""

    name = "ollama"

    def __init__(
        self,
        *,
        host: str | None = None,
        timeout_seconds: float = 120.0,
        max_retries: int = 3,
        base_delay: float = 0.5,
        transport: httpx.AsyncBaseTransport | None = None,
    ) -> None:
        resolved = host or os.environ.get("OLLAMA_HOST") or "http://localhost:11434"
        self.host = resolved.rstrip("/")
        self._max_retries = max_retries
        self._base_delay = base_delay
        self._client = httpx.AsyncClient(timeout=timeout_seconds, transport=transport)

    async def complete(
        self,
        messages: list[Message],
        *,
        model: str,
        tools: list[ToolSpec] | None = None,
        temperature: float = 0.0,
    ) -> LLMResponse:
        body: dict[str, Any] = {
            "model": model,
            "messages": _to_wire_messages(messages),
            "stream": False,
            "options": {"temperature": temperature},
        }
        if tools:
            body["tools"] = _to_wire_tools(tools)

        payload = await post_json_with_retry(
            self._client,
            f"{self.host}/api/chat",
            json_body=body,
            headers={"Content-Type": "application/json"},
            max_attempts=self._max_retries,
            base_delay=self._base_delay,
            provider_name=self.name,
        )

        raw_message = payload.get("message")
        if not isinstance(raw_message, dict):
            raise ProviderError(f"{self.name} response is missing message.")

        raw_calls = raw_message.get("tool_calls") or []
        tool_calls: list[ToolCall] = []
        for idx, item in enumerate(raw_calls):
            fn = item.get("function") or {}
            tool_name = str(fn.get("name") or "")
            raw_args = fn.get("arguments", {})
            tool_calls.append(
                parse_tool_arguments(raw_args, tool_name=tool_name, call_id=f"ollama_{idx}")
            )

        usage = Usage(
            input_tokens=int(payload.get("prompt_eval_count") or 0),
            output_tokens=int(payload.get("eval_count") or 0),
        )
        return LLMResponse(
            message=Message(
                role="assistant",
                content=str(raw_message.get("content") or ""),
                tool_calls=tool_calls,
            ),
            usage=usage,
            stop_reason=str(payload.get("done_reason") or "stop"),
            raw_model=str(payload.get("model") or model),
        )

    async def aclose(self) -> None:
        await self._client.aclose()
