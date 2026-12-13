"""Anthropic Messages API provider using direct HTTP calls."""

from typing import Any

import httpx

from agentforge.config import resolve_env_key
from agentforge.errors import ProviderError
from agentforge.providers.base import parse_tool_arguments, post_json_with_retry
from agentforge.types import LLMResponse, Message, ToolCall, ToolSpec, Usage


def _to_wire_messages(messages: list[Message]) -> tuple[str | None, list[dict[str, Any]]]:
    system_parts: list[str] = []
    wire: list[dict[str, Any]] = []

    for msg in messages:
        if msg.role == "system":
            if msg.content:
                system_parts.append(msg.content)
            continue

        if msg.role == "tool":
            # Anthropic requires tool_result blocks inside a user turn.
            block = {
                "type": "tool_result",
                "tool_use_id": msg.tool_call_id or "",
                "content": msg.content,
            }
            if wire and wire[-1]["role"] == "user" and isinstance(wire[-1]["content"], list):
                wire[-1]["content"].append(block)
            else:
                wire.append({"role": "user", "content": [block]})
            continue

        if msg.role == "assistant" and msg.tool_calls:
            blocks: list[dict[str, Any]] = []
            if msg.content:
                blocks.append({"type": "text", "text": msg.content})
            for call in msg.tool_calls:
                blocks.append(
                    {
                        "type": "tool_use",
                        "id": call.id,
                        "name": call.name,
                        "input": call.arguments,
                    }
                )
            wire.append({"role": "assistant", "content": blocks})
            continue

        wire.append({"role": msg.role, "content": msg.content})

    system_text = "\n\n".join(system_parts) if system_parts else None
    return system_text, wire


def _to_wire_tools(tools: list[ToolSpec]) -> list[dict[str, Any]]:
    return [
        {
            "name": spec.name,
            "description": spec.description,
            "input_schema": spec.parameters,
        }
        for spec in tools
    ]


class AnthropicProvider:
    """Provider for Anthropic's /v1/messages endpoint."""

    name = "anthropic"

    def __init__(
        self,
        *,
        base_url: str = "https://api.anthropic.com",
        api_key: str | None = None,
        api_key_env: str = "ANTHROPIC_API_KEY",
        anthropic_version: str = "2023-06-01",
        max_output_tokens: int = 4096,
        timeout_seconds: float = 60.0,
        max_retries: int = 3,
        base_delay: float = 0.5,
        transport: httpx.AsyncBaseTransport | None = None,
    ) -> None:
        self.base_url = base_url.rstrip("/")
        self._api_key = api_key
        self._api_key_env = api_key_env
        self._anthropic_version = anthropic_version
        self._max_output_tokens = max_output_tokens
        self._max_retries = max_retries
        self._base_delay = base_delay
        self._client = httpx.AsyncClient(timeout=timeout_seconds, transport=transport)

    def _headers(self) -> dict[str, str]:
        key = self._api_key if self._api_key is not None else resolve_env_key(self._api_key_env)
        headers = {
            "Content-Type": "application/json",
            "anthropic-version": self._anthropic_version,
        }
        if key:
            headers["x-api-key"] = key
        return headers

    async def complete(
        self,
        messages: list[Message],
        *,
        model: str,
        tools: list[ToolSpec] | None = None,
        temperature: float = 0.0,
    ) -> LLMResponse:
        system_text, wire_messages = _to_wire_messages(messages)
        body: dict[str, Any] = {
            "model": model,
            "max_tokens": self._max_output_tokens,
            "messages": wire_messages,
            "temperature": temperature,
        }
        if system_text:
            body["system"] = system_text
        if tools:
            body["tools"] = _to_wire_tools(tools)

        payload = await post_json_with_retry(
            self._client,
            f"{self.base_url}/v1/messages",
            json_body=body,
            headers=self._headers(),
            max_attempts=self._max_retries,
            base_delay=self._base_delay,
            provider_name=self.name,
        )

        blocks = payload.get("content")
        if not isinstance(blocks, list):
            raise ProviderError(f"{self.name} response is missing content blocks.")

        text_parts: list[str] = []
        tool_calls: list[ToolCall] = []
        for idx, block in enumerate(blocks):
            block_type = block.get("type")
            if block_type == "text":
                text_parts.append(str(block.get("text") or ""))
            elif block_type == "tool_use":
                call_id = str(block.get("id") or f"toolu_{idx}")
                tool_name = str(block.get("name") or "")
                raw_input = block.get("input", {})
                tool_calls.append(
                    parse_tool_arguments(raw_input, tool_name=tool_name, call_id=call_id)
                )

        usage_raw = payload.get("usage") or {}
        usage = Usage(
            input_tokens=int(usage_raw.get("input_tokens") or 0),
            output_tokens=int(usage_raw.get("output_tokens") or 0),
        )
        return LLMResponse(
            message=Message(
                role="assistant",
                content="\n".join(text_parts),
                tool_calls=tool_calls,
            ),
            usage=usage,
            stop_reason=str(payload.get("stop_reason") or "stop"),
            raw_model=str(payload.get("model") or model),
        )

    async def aclose(self) -> None:
        await self._client.aclose()
