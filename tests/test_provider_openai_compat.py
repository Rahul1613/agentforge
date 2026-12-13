"""Tests for OpenAICompatProvider using httpx.MockTransport."""

import asyncio
import json

import httpx
import pytest

from agentforge.errors import ProviderError
from agentforge.providers.openai_compat import OpenAICompatProvider
from agentforge.providers.registry import create_provider
from agentforge.types import Message, ToolCall, ToolSpec


def test_openai_compat_success_and_tool_calls() -> None:
    seen_body: dict[str, object] = {}

    def handler(request: httpx.Request) -> httpx.Response:
        seen_body.update(json.loads(request.content.decode()))
        assert request.headers["Authorization"] == "Bearer test-key"
        return httpx.Response(
            200,
            json={
                "model": "gpt-4o-mini",
                "choices": [
                    {
                        "finish_reason": "tool_calls",
                        "message": {
                            "role": "assistant",
                            "content": "",
                            "tool_calls": [
                                {
                                    "id": "call_1",
                                    "type": "function",
                                    "function": {
                                        "name": "calc",
                                        "arguments": '{"expression": "2+2"}',
                                    },
                                }
                            ],
                        },
                    }
                ],
                "usage": {"prompt_tokens": 12, "completion_tokens": 8},
            },
        )

    provider = OpenAICompatProvider(
        api_key="test-key",
        transport=httpx.MockTransport(handler),
        base_delay=0.0,
    )
    resp = asyncio.run(
        provider.complete(
            [
                Message(role="user", content="2+2?"),
                Message(
                    role="assistant",
                    content="",
                    tool_calls=[ToolCall(id="c0", name="calc", arguments={"expression": "1+1"})],
                ),
                Message(role="tool", tool_call_id="c0", name="calc", content="2"),
            ],
            model="gpt-4o-mini",
            tools=[
                ToolSpec(
                    name="calc",
                    description="Math",
                    parameters={"type": "object", "properties": {}},
                )
            ],
        )
    )
    assert "tools" in seen_body
    assert resp.usage.input_tokens == 12
    assert resp.usage.output_tokens == 8
    assert resp.message.tool_calls[0].arguments == {"expression": "2+2"}
    asyncio.run(provider.aclose())


def test_openai_compat_retry_429_and_500_and_invalid_json_args() -> None:
    attempts = 0

    def handler(_request: httpx.Request) -> httpx.Response:
        nonlocal attempts
        attempts += 1
        if attempts == 1:
            return httpx.Response(429, headers={"Retry-After": "0"}, text="rate limited")
        if attempts == 2:
            return httpx.Response(500, text="server error")
        return httpx.Response(
            200,
            json={
                "model": "gpt-4o-mini",
                "choices": [
                    {
                        "finish_reason": "tool_calls",
                        "message": {
                            "role": "assistant",
                            "content": "",
                            "tool_calls": [
                                {
                                    "id": "call_bad",
                                    "type": "function",
                                    "function": {"name": "calc", "arguments": "{bad json"},
                                }
                            ],
                        },
                    }
                ],
                "usage": {"prompt_tokens": 5, "completion_tokens": 3},
            },
        )

    provider = OpenAICompatProvider(
        api_key="test-key",
        transport=httpx.MockTransport(handler),
        max_retries=3,
        base_delay=0.0,
    )
    resp = asyncio.run(provider.complete([Message(role="user", content="hi")], model="m"))
    assert attempts == 3
    assert resp.message.tool_calls[0].parse_error is not None
    asyncio.run(provider.aclose())


def test_openai_compat_timeout_and_http_error() -> None:
    def timeout_handler(_request: httpx.Request) -> httpx.Response:
        raise httpx.ReadTimeout("timed out")

    provider = OpenAICompatProvider(
        api_key="test-key",
        transport=httpx.MockTransport(timeout_handler),
        max_retries=2,
        base_delay=0.0,
    )
    with pytest.raises(ProviderError, match="timed out"):
        asyncio.run(provider.complete([Message(role="user", content="hi")], model="m"))
    asyncio.run(provider.aclose())

    def bad_request(_request: httpx.Request) -> httpx.Response:
        return httpx.Response(400, text="bad request body")

    provider2 = OpenAICompatProvider(
        api_key="test-key",
        transport=httpx.MockTransport(bad_request),
        max_retries=2,
        base_delay=0.0,
    )
    with pytest.raises(ProviderError, match="400"):
        asyncio.run(provider2.complete([Message(role="user", content="hi")], model="m"))
    asyncio.run(provider2.aclose())


def test_create_provider_registry() -> None:
    p = create_provider("ollama")
    assert p.name == "ollama"
    p2 = create_provider("anthropic")
    assert p2.name == "anthropic"
    with pytest.raises(Exception, match="Unknown provider"):
        create_provider("unknown_vendor")


def test_retry_after_http_date_parsing() -> None:
    from datetime import UTC, datetime, timedelta
    from email.utils import format_datetime

    from agentforge.providers.base import _retry_delay

    past = format_datetime(datetime.now(UTC) - timedelta(seconds=10), usegmt=True)
    resp_past = httpx.Response(429, headers={"Retry-After": past})
    assert _retry_delay(resp_past, attempt=0, base_delay=5.0) == 0.0

    future = format_datetime(datetime.now(UTC) + timedelta(seconds=120), usegmt=True)
    resp_future = httpx.Response(429, headers={"Retry-After": future})
    assert _retry_delay(resp_future, attempt=0, base_delay=1.0) == 60.0

    bad = httpx.Response(429, headers={"Retry-After": "not-a-date"})
    assert _retry_delay(bad, attempt=1, base_delay=1.0) == 2.0
