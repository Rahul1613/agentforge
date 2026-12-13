"""Provider protocol and shared HTTP retry and argument parsing helpers."""

import asyncio
import json
from datetime import UTC, datetime
from email.utils import parsedate_to_datetime
from typing import Any, Protocol

import httpx

from agentforge.errors import ProviderError
from agentforge.types import LLMResponse, Message, ToolCall, ToolSpec

_RETRYABLE_STATUS_CODES = frozenset({429, 500, 502, 503, 504})
_MAX_ERROR_BODY_CHARS = 500


class Provider(Protocol):
    """Protocol implemented by every LLM HTTP provider."""

    name: str

    async def complete(
        self,
        messages: list[Message],
        *,
        model: str,
        tools: list[ToolSpec] | None = None,
        temperature: float = 0.0,
    ) -> LLMResponse: ...


def _trim_body(text: str) -> str:
    cleaned = " ".join(text.split())
    if len(cleaned) <= _MAX_ERROR_BODY_CHARS:
        return cleaned
    return cleaned[:_MAX_ERROR_BODY_CHARS] + "..."


def _retry_delay(response: httpx.Response, attempt: int, base_delay: float) -> float:
    retry_after = response.headers.get("Retry-After")
    if retry_after:
        try:
            return max(0.0, min(float(retry_after), 60.0))
        except ValueError:
            try:
                target = parsedate_to_datetime(retry_after)
                if target.tzinfo is None:
                    target = target.replace(tzinfo=UTC)
                delta = (target - datetime.now(UTC)).total_seconds()
                return max(0.0, min(delta, 60.0))
            except (TypeError, ValueError):
                pass
    delay: float = base_delay * (2**attempt)
    return min(delay, 30.0)


async def post_json_with_retry(
    client: httpx.AsyncClient,
    url: str,
    *,
    json_body: dict[str, Any],
    headers: dict[str, str],
    max_attempts: int = 3,
    base_delay: float = 0.5,
    provider_name: str = "provider",
) -> dict[str, Any]:
    """POST JSON with exponential backoff on 429/5xx and Retry-After handling."""
    last_error: ProviderError | None = None
    attempts = max(1, max_attempts)

    for attempt in range(attempts):
        try:
            response = await client.post(url, json=json_body, headers=headers)
        except httpx.TimeoutException as exc:
            last_error = ProviderError(
                f"{provider_name} request timed out calling {url}. "
                "Increase timeout_seconds or check network connectivity."
            )
            if attempt + 1 < attempts:
                await asyncio.sleep(min(base_delay * (2**attempt), 30.0))
                continue
            raise last_error from exc
        except httpx.RequestError as exc:
            last_error = ProviderError(f"{provider_name} network error calling {url}: {exc}")
            if attempt + 1 < attempts:
                await asyncio.sleep(min(base_delay * (2**attempt), 30.0))
                continue
            raise last_error from exc

        if response.status_code in _RETRYABLE_STATUS_CODES:
            body = _trim_body(response.text)
            last_error = ProviderError(
                f"{provider_name} returned retryable HTTP error",
                status_code=response.status_code,
                body=body,
            )
            if attempt + 1 < attempts:
                await asyncio.sleep(_retry_delay(response, attempt, base_delay))
                continue
            raise last_error

        if response.status_code >= 400:
            raise ProviderError(
                f"{provider_name} request failed",
                status_code=response.status_code,
                body=_trim_body(response.text),
            )

        try:
            payload = response.json()
        except ValueError as exc:
            raise ProviderError(
                f"{provider_name} returned invalid JSON",
                status_code=response.status_code,
                body=_trim_body(response.text),
            ) from exc

        if not isinstance(payload, dict):
            raise ProviderError(
                f"{provider_name} returned unexpected JSON type {type(payload).__name__}",
                status_code=response.status_code,
            )
        return payload

    raise last_error or ProviderError(f"{provider_name} request failed without a response.")


def parse_tool_arguments(
    raw: str | dict[str, Any],
    *,
    tool_name: str,
    call_id: str,
) -> ToolCall:
    """Parse tool call arguments, preserving parse errors for model self-correction."""
    if isinstance(raw, dict):
        return ToolCall(id=call_id, name=tool_name, arguments=raw)
    if not raw.strip():
        return ToolCall(id=call_id, name=tool_name, arguments={}, raw_arguments=raw)
    try:
        parsed = json.loads(raw)
    except json.JSONDecodeError as exc:
        return ToolCall(
            id=call_id,
            name=tool_name,
            arguments={},
            raw_arguments=raw,
            parse_error=f"Invalid JSON arguments for tool '{tool_name}': {exc.msg}",
        )
    if not isinstance(parsed, dict):
        return ToolCall(
            id=call_id,
            name=tool_name,
            arguments={},
            raw_arguments=raw,
            parse_error=f"Tool '{tool_name}' arguments must be a JSON object.",
        )
    return ToolCall(id=call_id, name=tool_name, arguments=parsed, raw_arguments=raw)
