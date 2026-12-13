"""Windowed conversation buffer with LLM summarization and tool-pair safety."""

from agentforge.providers.base import Provider
from agentforge.types import Message, Usage


def estimate_tokens(messages: list[Message]) -> int:
    """Estimate token count using a simple 4-characters-per-token heuristic."""
    total_chars = 0
    for msg in messages:
        total_chars += len(msg.content)
        for call in msg.tool_calls:
            total_chars += len(call.name) + len(str(call.arguments))
    return max(0, total_chars // 4)


def _group_turns(messages: list[Message]) -> list[list[Message]]:
    """Group messages into indivisible chunks so tool_calls stay with tool results."""
    groups: list[list[Message]] = []
    idx = 0
    while idx < len(messages):
        msg = messages[idx]
        if msg.role == "assistant" and msg.tool_calls:
            chunk = [msg]
            idx += 1
            while idx < len(messages) and messages[idx].role == "tool":
                chunk.append(messages[idx])
                idx += 1
            groups.append(chunk)
        else:
            groups.append([msg])
            idx += 1
    return groups


def _format_for_summary(messages: list[Message]) -> str:
    lines: list[str] = []
    for msg in messages:
        if msg.role == "assistant" and msg.tool_calls:
            calls = ", ".join(c.name for c in msg.tool_calls)
            lines.append(f"assistant (tools: {calls}): {msg.content}")
        elif msg.role == "tool":
            lines.append(f"tool[{msg.name or msg.tool_call_id}]: {msg.content[:400]}")
        else:
            lines.append(f"{msg.role}: {msg.content}")
    return "\n".join(lines)


class ConversationBuffer:
    """Holds conversation messages and summarizes older turns when over budget."""

    def __init__(
        self,
        *,
        token_budget: int = 12_000,
        keep_last_turns: int = 4,
    ) -> None:
        self.token_budget = token_budget
        self.keep_last_turns = keep_last_turns
        self._messages: list[Message] = []
        self._last_reported_tokens: int | None = None
        self._messages_len_at_report: int = 0

    @property
    def messages(self) -> list[Message]:
        return list(self._messages)

    def append(self, message: Message) -> None:
        self._messages.append(message)

    def extend(self, messages: list[Message]) -> None:
        self._messages.extend(messages)

    def record_usage(self, usage: Usage) -> None:
        if usage.input_tokens > 0:
            self._last_reported_tokens = usage.total_tokens
            self._messages_len_at_report = len(self._messages)

    def current_tokens(self) -> int:
        if (
            self._last_reported_tokens is not None
            and self._messages_len_at_report <= len(self._messages)
        ):
            extra = estimate_tokens(self._messages[self._messages_len_at_report :])
            return self._last_reported_tokens + extra
        return estimate_tokens(self._messages)

    def needs_compaction(self) -> bool:
        return self.current_tokens() > self.token_budget

    async def compact(self, provider: Provider, *, model: str) -> bool:
        """Summarize oldest non-system groups when over budget."""
        if not self.needs_compaction():
            return False

        system_msgs: list[Message] = []
        body_msgs: list[Message] = []
        for msg in self._messages:
            if msg.role == "system" and not msg.content.startswith("Conversation summary:"):
                system_msgs.append(msg)
            else:
                body_msgs.append(msg)

        groups = _group_turns(body_msgs)
        if len(groups) <= self.keep_last_turns:
            return False

        split = len(groups) - self.keep_last_turns
        to_summarize = [m for group in groups[:split] for m in group]
        kept = [m for group in groups[split:] for m in group]

        prompt = [
            Message(
                role="system",
                content=(
                    "Summarize the earlier conversation concisely. Preserve facts, decisions, "
                    "file paths, URLs, and tool outputs needed to continue the task."
                ),
            ),
            Message(role="user", content=_format_for_summary(to_summarize)),
        ]
        response = await provider.complete(prompt, model=model, temperature=0.0)
        summary_msg = Message(
            role="system",
            content=f"Conversation summary:\n{response.message.content.strip()}",
        )
        self._messages = [*system_msgs, summary_msg, *kept]
        self._last_reported_tokens = None
        self._messages_len_at_report = 0
        return True
