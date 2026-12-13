"""Tests for short-term ConversationBuffer summarization and tool-pair safety."""

import asyncio

from tests.fakes import ScriptedProvider, text_response

from agentforge.memory.short_term import ConversationBuffer
from agentforge.types import Message, ToolCall


def test_short_term_compaction_preserves_system_and_tool_pairs() -> None:
    buf = ConversationBuffer(token_budget=60, keep_last_turns=2)
    buf.append(Message(role="system", content="System instructions."))
    buf.append(Message(role="user", content="First long question " * 10))
    buf.append(Message(role="assistant", content="First long answer " * 10))
    buf.append(
        Message(
            role="assistant",
            content="",
            tool_calls=[ToolCall(id="c1", name="calc", arguments={"expression": "2+2"})],
        )
    )
    buf.append(Message(role="tool", tool_call_id="c1", name="calc", content="4"))
    buf.append(Message(role="user", content="Follow up"))

    provider = ScriptedProvider([text_response("Earlier turns discussed math.")])
    assert buf.needs_compaction() is True
    changed = asyncio.run(buf.compact(provider, model="scripted"))
    assert changed is True

    msgs = buf.messages
    assert msgs[0].role == "system"
    assert msgs[0].content == "System instructions."
    assert msgs[1].content.startswith("Conversation summary:")
    assert msgs[2].role == "assistant" and msgs[2].tool_calls
    assert msgs[3].role == "tool" and msgs[3].tool_call_id == "c1"
    assert msgs[4].role == "user" and msgs[4].content == "Follow up"
