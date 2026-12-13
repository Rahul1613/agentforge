"""Registry for storing, filtering, merging, and exporting tools."""

import builtins
from collections.abc import Iterable

from agentforge.errors import ToolError
from agentforge.tools.decorator import Tool
from agentforge.types import ToolSpec


class ToolRegistry:
    """In-memory collection of named Tool objects."""

    def __init__(self, tools: Iterable[Tool] = ()) -> None:
        self._tools: dict[str, Tool] = {}
        for item in tools:
            self.register(item)

    def register(self, item: Tool) -> None:
        self._tools[item.name] = item

    def get(self, name: str) -> Tool:
        if name not in self._tools:
            available = ", ".join(sorted(self._tools)) or "(none)"
            raise ToolError(f"Unknown tool '{name}'. Available tools: {available}.")
        return self._tools[name]

    def has(self, name: str) -> bool:
        return name in self._tools

    def list(self) -> list[Tool]:
        return [self._tools[name] for name in sorted(self._tools)]

    def merge(self, other: "ToolRegistry") -> "ToolRegistry":
        combined = ToolRegistry(self._tools.values())
        for item in other._tools.values():
            combined.register(item)
        return combined

    def filter(self, allowed: Iterable[str]) -> "ToolRegistry":
        allowed_set = set(allowed)
        return ToolRegistry(item for name, item in self._tools.items() if name in allowed_set)

    def specs(self) -> builtins.list[ToolSpec]:
        return [item.to_spec() for item in self.list()]

    def __len__(self) -> int:
        return len(self._tools)
