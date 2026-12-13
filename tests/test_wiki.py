"""Tests for Wikipedia search and summary tools."""

import asyncio

import httpx

from agentforge.tools.builtin.wiki import make_wiki_tools
from agentforge.types import ToolCall


def test_wiki_search_and_summary() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        assert "agentforge" in request.headers["user-agent"].lower()
        if "api.php" in str(request.url):
            return httpx.Response(
                200,
                json={"query": {"search": [{"title": "SQLite", "snippet": "C-language library"}]}},
            )
        if "Missing" in str(request.url):
            return httpx.Response(404)
        return httpx.Response(
            200,
            json={
                "title": "SQLite",
                "description": "Database engine",
                "extract": "SQLite is an in-process database.",
                "content_urls": {"desktop": {"page": "https://en.wikipedia.org/wiki/SQLite"}},
            },
        )

    tools = {t.name: t for t in make_wiki_tools(transport=httpx.MockTransport(handler))}
    search_res = asyncio.run(
        tools["wikipedia_search"].execute(
            ToolCall(id="1", name="wikipedia_search", arguments={"query": "SQLite", "limit": 2})
        )
    )
    assert search_res.is_error is False
    assert "SQLite" in search_res.content

    sum_res = asyncio.run(
        tools["wikipedia_summary"].execute(
            ToolCall(id="2", name="wikipedia_summary", arguments={"title": "SQLite"})
        )
    )
    assert sum_res.is_error is False
    assert "in-process database" in sum_res.content

    miss_res = asyncio.run(
        tools["wikipedia_summary"].execute(
            ToolCall(id="3", name="wikipedia_summary", arguments={"title": "Missing"})
        )
    )
    assert miss_res.is_error is True
    assert "not found" in miss_res.content
