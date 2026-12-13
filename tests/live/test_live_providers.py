"""Live provider tests; skipped unless AGENTFORGE_LIVE=1 and keys are set."""

import asyncio
import os

import pytest

from agentforge.providers.openai_compat import OpenAICompatProvider
from agentforge.types import Message

pytestmark = pytest.mark.live


@pytest.mark.skipif(
    os.environ.get("AGENTFORGE_LIVE") != "1" or not os.environ.get("OPENAI_API_KEY"),
    reason="Set AGENTFORGE_LIVE=1 and OPENAI_API_KEY to run live provider tests.",
)
def test_live_openai_compat_smoke() -> None:
    provider = OpenAICompatProvider()
    try:
        resp = asyncio.run(
            provider.complete(
                [Message(role="user", content="Reply with the single word ok.")],
                model="gpt-4o-mini",
            )
        )
        assert resp.message.content.strip()
    finally:
        asyncio.run(provider.aclose())
