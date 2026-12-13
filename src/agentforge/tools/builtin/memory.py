"""Long-term memory tools bound to a MemoryStore instance."""

from agentforge.memory.long_term import MemoryStore
from agentforge.tools.decorator import Tool, tool


def make_memory_tools(store: MemoryStore, *, agent_name: str) -> list[Tool]:
    """Create remember and recall tools bound to the given store and agent."""

    @tool
    def remember(text: str, tags: list[str] | None = None) -> str:
        """Save a note to long-term SQLite memory.

        Args:
            text: Fact or note to store for future runs.
            tags: Optional tags for categorizing the memory.
        """
        record = store.add(text, agent=agent_name, tags=tags or ())
        return f"Saved memory #{record.id}."

    @tool
    def recall(query: str, limit: int = 5) -> list[dict[str, object]]:
        """Search long-term memory for notes matching a query.

        Args:
            query: Search keywords.
            limit: Maximum number of notes to return.
        """
        records = store.search(query, agent=agent_name, limit=max(1, min(limit, 20)))
        return [
            {
                "id": rec.id,
                "text": rec.text,
                "tags": rec.tags,
                "created_at": rec.created_at,
            }
            for rec in records
        ]

    return [remember, recall]
