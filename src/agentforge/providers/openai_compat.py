"""OpenAI-compatible chat completions provider using direct HTTP calls."""

import json
from typing import Any

import httpx

from agentforge.config import resolve_env_key
from agentforge.errors import ProviderError
from agentforge.providers.base import parse_tool_arguments, post_json_with_retry
from agentforge.types import LLMResponse, Message, ToolSpec, Usage


def _to_wire_messages(messages: list[Message]) -> list[dict[str, Any]]:
    wire: list[dict[str, Any]] = []
    for msg in messages:
        entry: dict[str, Any] = {"role": msg.role, "content": msg.content}
        if msg.role == "assistant" and msg.tool_calls:
            entry["tool_calls"] = [
                {
                    "id": call.id,
                    "type": "function",
                    "function": {
                        "name": call.name,
                        "arguments": json.dumps(call.arguments),
                    },
                }
                for call in msg.tool_calls
            ]
        if msg.role == "tool":
            if msg.tool_call_id:
                entry["tool_call_id"] = msg.tool_call_id
            if msg.name:
                entry["name"] = msg.name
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


class OpenAICompatProvider:
    """Provider for OpenAI, OpenRouter, Groq, Together, LM Studio, and vLLM endpoints."""

    name = "openai_compat"

    def __init__(
        self,
        *,
        base_url: str = "https://api.openai.com/v1",
        api_key: str | None = None,
        api_key_env: str = "OPENAI_API_KEY",
        timeout_seconds: float = 60.0,
        max_retries: int = 3,
        base_delay: float = 0.5,
        transport: httpx.AsyncBaseTransport | None = None,
    ) -> None:
        self.base_url = base_url.rstrip("/")
        self._api_key = api_key
        self._api_key_env = api_key_env
        self._max_retries = max_retries
        self._base_delay = base_delay
        self._client = httpx.AsyncClient(timeout=timeout_seconds, transport=transport)

    def _headers(self) -> dict[str, str]:
        headers = {"Content-Type": "application/json"}
        key = self._api_key if self._api_key is not None else resolve_env_key(self._api_key_env)
        if key:
            headers["Authorization"] = f"Bearer {key}"
        return headers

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
            "temperature": temperature,
        }
        if tools:
            body["tools"] = _to_wire_tools(tools)

        payload = await post_json_with_retry(
            self._client,
            f"{self.base_url}/chat/completions",
            json_body=body,
            headers=self._headers(),
            max_attempts=self._max_retries,
            base_delay=self._base_delay,
            provider_name=self.name,
        )

        choices = payload.get("choices")
        if not isinstance(choices, list) or not choices:
            raise ProviderError(f"{self.name} response is missing choices.")
        choice = choices[0]
        raw_message = choice.get("message")
        if not isinstance(raw_message, dict):
            raise ProviderError(f"{self.name} response choice is missing message.")

        raw_calls = raw_message.get("tool_calls") or []
        tool_calls = []
        for idx, item in enumerate(raw_calls):
            fn = item.get("function") or {}
            tool_name = str(fn.get("name") or "")
            call_id = str(item.get("id") or f"call_{idx}")
            raw_args = fn.get("arguments", "{}")
            tool_calls.append(
                parse_tool_arguments(raw_args, tool_name=tool_name, call_id=call_id)
            )

        content = raw_message.get("content") or ""
        usage_raw = payload.get("usage") or {}
        usage = Usage(
            input_tokens=int(usage_raw.get("prompt_tokens") or 0),
            output_tokens=int(usage_raw.get("completion_tokens") or 0),
        )
        return LLMResponse(
            message=Message(role="assistant", content=str(content), tool_calls=tool_calls),
            usage=usage,
            stop_reason=str(choice.get("finish_reason") or "stop"),
            raw_model=str(payload.get("model") or model),
        )

    async def aclose(self) -> None:
        await self._client.aclose()
