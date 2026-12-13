"""Factory for assembling built-in AgentForge tools."""

from collections.abc import Sequence
from pathlib import Path

from agentforge.memory.long_term import MemoryStore
from agentforge.tools.builtin.calc import make_calc_tools
from agentforge.tools.builtin.filesystem import make_filesystem_tools
from agentforge.tools.builtin.http import make_http_tools
from agentforge.tools.builtin.memory import make_memory_tools
from agentforge.tools.builtin.shell import make_shell_tools
from agentforge.tools.builtin.wiki import make_wiki_tools
from agentforge.tools.registry import ToolRegistry


def build_builtin_registry(
    *,
    workspace: Path | None = None,
    allow_write: bool = False,
    allowed_commands: Sequence[str] = (),
    allow_private_http: bool = False,
    memory_store: MemoryStore | None = None,
    agent_name: str = "default",
) -> ToolRegistry:
    """Register all built-in tools permitted by the provided options."""
    registry = ToolRegistry()
    for item in make_calc_tools():
        registry.register(item)
    for item in make_wiki_tools():
        registry.register(item)
    for item in make_http_tools(allow_private=allow_private_http):
        registry.register(item)
    if workspace is not None:
        for item in make_filesystem_tools(workspace, allow_write=allow_write):
            registry.register(item)
        if allowed_commands:
            for item in make_shell_tools(workspace=workspace, allowed_commands=allowed_commands):
                registry.register(item)
    if memory_store is not None:
        for item in make_memory_tools(memory_store, agent_name=agent_name):
            registry.register(item)
    return registry


__all__ = [
    "build_builtin_registry",
    "make_calc_tools",
    "make_filesystem_tools",
    "make_http_tools",
    "make_memory_tools",
    "make_shell_tools",
    "make_wiki_tools",
]
