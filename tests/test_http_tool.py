"""Tests for the guarded http_get tool."""

import asyncio

import httpx

from agentforge.tools.builtin.http import make_http_tools
from agentforge.types import ToolCall


def test_http_get_blocks_loopback_and_binary() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        if "binary" in str(request.url):
            return httpx.Response(200, headers={"content-type": "image/png"}, content=b"\x89PNG")
        return httpx.Response(200, headers={"content-type": "text/plain"}, content=b"abcdef")

    tools = {t.name: t for t in make_http_tools(transport=httpx.MockTransport(handler))}
    blocked = asyncio.run(
        tools["http_get"].execute(
            ToolCall(id="1", name="http_get", arguments={"url": "http://127.0.0.1/admin"})
        )
    )
    assert blocked.is_error is True
    assert "blocked" in blocked.content

    allowed_tools = {
        t.name: t
        for t in make_http_tools(
            allow_private=True,
            max_bytes=4,
            transport=httpx.MockTransport(handler),
        )
    }
    truncated = asyncio.run(
        allowed_tools["http_get"].execute(
            ToolCall(id="2", name="http_get", arguments={"url": "http://127.0.0.1/doc"})
        )
    )
    assert truncated.is_error is False
    assert "abcd" in truncated.content
    assert "truncated at 4 bytes" in truncated.content

    binary = asyncio.run(
        allowed_tools["http_get"].execute(
            ToolCall(id="3", name="http_get", arguments={"url": "http://127.0.0.1/binary"})
        )
    )
    assert binary.is_error is True
    assert "non-text content-type" in binary.content
