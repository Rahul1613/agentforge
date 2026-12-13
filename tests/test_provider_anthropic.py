"""Tests for AnthropicProvider using httpx.MockTransport."""

import asyncio
import json

import httpx

from agentforge.providers.anthropic import AnthropicProvider
from agentforge.types import Message, ToolCall, ToolSpec


def test_anthropic_system_and_tool_roundtrip() -> None:
    captured: dict[str, object] = {}

    def handler(request: httpx.Request) -> httpx.Response:
        captured.update(json.loads(request.content.decode()))
        assert request.headers["x-api-key"] == "ant-test"
        assert "anthropic-version" in request.headers
        return httpx.Response(
            200,
            json={
                "model": "claude-3-5-sonnet-20241022",
                "stop_reason": "tool_use",
                "content": [
                    {"type": "text", "text": "Checking math."},
                    {
                        "type": "tool_use",
                        "id": "toolu_1",
                        "name": "calc",
                        "input": {"expression": "3*7"},
                    },
                ],
                "usage": {"input_tokens": 20, "output_tokens": 11},
            },
        )

    provider = AnthropicProvider(
        api_key="ant-test",
        transport=httpx.MockTransport(handler),
        base_delay=0.0,
    )
    resp = asyncio.run(
        provider.complete(
            [
                Message(role="system", content="Be concise."),
                Message(role="user", content="Compute 3*7"),
                Message(
                    role="assistant",
                    content="",
                    tool_calls=[ToolCall(id="t0", name="calc", arguments={"expression": "1+1"})],
                ),
                Message(role="tool", tool_call_id="t0", name="calc", content="2"),
            ],
            model="claude-3-5-sonnet-20241022",
            tools=[
                ToolSpec(
                    name="calc",
                    description="Math",
                    parameters={"type": "object", "properties": {}},
                )
            ],
        )
    )
    assert captured["system"] == "Be concise."
    assert resp.message.content == "Checking math."
    assert resp.message.tool_calls[0].name == "calc"
    assert resp.message.tool_calls[0].arguments == {"expression": "3*7"}
    assert resp.usage.total_tokens == 31
    asyncio.run(provider.aclose())
