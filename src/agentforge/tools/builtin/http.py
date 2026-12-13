"""Guarded HTTP GET tool with size, content-type, and SSRF protections."""

import ipaddress
import socket
from urllib.parse import urlparse

import httpx

from agentforge.errors import SandboxError, ToolError
from agentforge.tools.decorator import Tool, tool

_ALLOWED_CONTENT_PREFIXES = ("text/",)
_ALLOWED_CONTENT_TYPES = frozenset(
    {
        "application/json",
        "application/xml",
        "application/javascript",
        "application/xhtml+xml",
    }
)


def _check_host_allowed(url: str, *, allow_private: bool) -> None:
    parsed = urlparse(url)
    if parsed.scheme not in {"http", "https"}:
        raise SandboxError(f"Unsupported URL scheme '{parsed.scheme}'. Use http or https.")
    host = parsed.hostname
    if not host:
        raise ToolError(f"URL is missing a hostname: {url}")
    if allow_private:
        return

    try:
        ip = ipaddress.ip_address(host)
        addresses = [ip]
    except ValueError:
        try:
            infos = socket.getaddrinfo(host, None)
        except socket.gaierror as exc:
            raise ToolError(f"Failed to resolve host '{host}': {exc}") from exc
        addresses = [ipaddress.ip_address(info[4][0]) for info in infos]

    for addr in addresses:
        if (
            addr.is_private
            or addr.is_loopback
            or addr.is_link_local
            or addr.is_multicast
            or addr.is_reserved
        ):
            raise SandboxError(
                f"Access to private or loopback address '{addr}' ({host}) is blocked."
            )


def _is_text_content_type(content_type: str) -> bool:
    mime = content_type.split(";", 1)[0].strip().lower()
    if not mime:
        return False
    return mime.startswith(_ALLOWED_CONTENT_PREFIXES) or mime in _ALLOWED_CONTENT_TYPES


def make_http_tools(
    *,
    timeout_seconds: float = 15.0,
    max_bytes: int = 200_000,
    allow_private: bool = False,
    transport: httpx.AsyncBaseTransport | None = None,
) -> list[Tool]:
    """Create the http_get tool with network and payload limits."""

    @tool
    async def http_get(url: str) -> str:
        """Fetch a text document over HTTP or HTTPS.

        Args:
            url: Absolute http:// or https:// URL to fetch.
        """
        _check_host_allowed(url, allow_private=allow_private)
        async with httpx.AsyncClient(
            timeout=timeout_seconds,
            follow_redirects=True,
            transport=transport,
            headers={"User-Agent": "agentforge/0.1.0"},
        ) as client:
            async with client.stream("GET", url) as response:
                _check_host_allowed(str(response.url), allow_private=allow_private)
                response.raise_for_status()
                content_type = response.headers.get("content-type", "")
                if not _is_text_content_type(content_type):
                    raise ToolError(
                        f"Refused non-text content-type '{content_type or 'unknown'}' from {url}."
                    )
                chunks: list[bytes] = []
                total = 0
                async for chunk in response.aiter_bytes():
                    total += len(chunk)
                    if total > max_bytes:
                        keep = max_bytes - (total - len(chunk))
                        if keep > 0:
                            chunks.append(chunk[:keep])
                        body = b"".join(chunks).decode("utf-8", errors="replace")
                        return f"{body}\n[response truncated at {max_bytes} bytes]"
                    chunks.append(chunk)
                return b"".join(chunks).decode("utf-8", errors="replace")

    return [http_get]
