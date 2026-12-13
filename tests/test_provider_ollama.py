"""Tests for OllamaProvider using httpx.MockTransport."""

import asyncio
import json

import httpx

from agentforge.providers.ollama import OllamaProvider
from agentforge.types import Message, ToolSpec


def test_ollama_chat_and_tool_calls() -> None:
    captured: dict[str, object] = {}

    def handler(request: httpx.Request) -> httpx.Response:
        captured.update(json.loads(request.content.decode()))
        assert str(request.url) == "http://localhost:11434/api/chat"
        return httpx.Response(
            200,
            json={
                "model": "qwen2.5:7b",
                "done_reason": "stop",
                "prompt_eval_count": 15,
                "eval_count": 9,
                "message": {
                    "role": "assistant",
                    "content": "",
                    "tool_calls": [
                        {
                            "function": {
                                "name": "calc",
                                "arguments": {"expression": "10/2"},
                            }
                        }
                    ],
                },
            },
        )

    provider = OllamaProvider(
        host="http://localhost:11434",
        transport=httpx.MockTransport(handler),
        base_delay=0.0,
    )
    resp = asyncio.run(
        provider.complete(
            [Message(role="user", content="10/2")],
            model="qwen2.5:7b",
            tools=[
                ToolSpec(
                    name="calc",
                    description="Math",
                    parameters={"type": "object", "properties": {}},
                )
            ],
        )
    )
    assert captured["stream"] is False
    assert resp.message.tool_calls[0].arguments == {"expression": "10/2"}
    assert resp.usage.input_tokens == 15
    assert resp.usage.output_tokens == 9
    asyncio.run(provider.aclose())
