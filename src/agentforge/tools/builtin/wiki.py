"""Wikipedia search and summary tools using the public MediaWiki APIs."""

from urllib.parse import quote

import httpx

from agentforge.errors import ToolError
from agentforge.tools.decorator import Tool, tool

_ACTION_API = "https://en.wikipedia.org/w/api.php"
_REST_SUMMARY_API = "https://en.wikipedia.org/api/rest_v1/page/summary"


def make_wiki_tools(
    *,
    user_agent: str = "agentforge/0.1.0 (https://github.com/agentforge/agentforge)",
    timeout_seconds: float = 15.0,
    transport: httpx.AsyncBaseTransport | None = None,
) -> list[Tool]:
    """Create wikipedia_search and wikipedia_summary tools."""
    headers = {"User-Agent": user_agent}

    @tool
    async def wikipedia_search(query: str, limit: int = 5) -> list[dict[str, str]]:
        """Search English Wikipedia articles by keyword.

        Args:
            query: Search query string.
            limit: Maximum number of results to return (1 to 10).
        """
        capped = max(1, min(limit, 10))
        params: dict[str, str | int] = {
            "action": "query",
            "list": "search",
            "srsearch": query,
            "srlimit": capped,
            "format": "json",
        }
        async with httpx.AsyncClient(
            timeout=timeout_seconds,
            headers=headers,
            transport=transport,
        ) as client:
            response = await client.get(_ACTION_API, params=params)
            response.raise_for_status()
            payload = response.json()

        items = payload.get("query", {}).get("search", [])
        results: list[dict[str, str]] = []
        for item in items:
            title = str(item.get("title") or "")
            snippet = str(item.get("snippet") or "")
            url = f"https://en.wikipedia.org/wiki/{quote(title.replace(' ', '_'))}"
            results.append({"title": title, "snippet": snippet, "url": url})
        return results

    @tool
    async def wikipedia_summary(title: str) -> dict[str, str]:
        """Fetch the summary extract and canonical URL for a Wikipedia article.

        Args:
            title: Exact or approximate Wikipedia article title.
        """
        encoded = quote(title.replace(" ", "_"), safe="")
        url = f"{_REST_SUMMARY_API}/{encoded}"
        async with httpx.AsyncClient(
            timeout=timeout_seconds,
            headers=headers,
            follow_redirects=True,
            transport=transport,
        ) as client:
            response = await client.get(url)
            if response.status_code == 404:
                raise ToolError(f"Wikipedia article not found: '{title}'.")
            response.raise_for_status()
            payload = response.json()

        page_url = str(
            payload.get("content_urls", {}).get("desktop", {}).get("page")
            or f"https://en.wikipedia.org/wiki/{encoded}"
        )
        return {
            "title": str(payload.get("title") or title),
            "description": str(payload.get("description") or ""),
            "extract": str(payload.get("extract") or ""),
            "url": page_url,
        }

    return [wikipedia_search, wikipedia_summary]
