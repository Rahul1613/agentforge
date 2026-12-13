"""Tests for workspace-sandboxed filesystem tools."""

import asyncio
from pathlib import Path

from agentforge.tools.builtin.filesystem import make_filesystem_tools
from agentforge.types import ToolCall


def test_filesystem_read_write_and_sandbox_escapes(tmp_path: Path) -> None:
    ws = tmp_path / "ws"
    ws.mkdir()
    outside = tmp_path / "outside.txt"
    outside.write_text("secret", encoding="utf-8")
    link = ws / "escape_link.txt"
    link.symlink_to(outside)

    ro_tools = {t.name: t for t in make_filesystem_tools(ws, allow_write=False)}
    assert "write_file" not in ro_tools
    assert "move_file" not in ro_tools
    assert "make_dir" not in ro_tools

    traversal = asyncio.run(
        ro_tools["read_file"].execute(
            ToolCall(id="1", name="read_file", arguments={"path": "../outside.txt"})
        )
    )
    assert traversal.is_error is True
    assert "escapes workspace root" in traversal.content

    abs_res = asyncio.run(
        ro_tools["read_file"].execute(
            ToolCall(id="2", name="read_file", arguments={"path": str(outside)})
        )
    )
    assert abs_res.is_error is True
    assert "escapes workspace root" in abs_res.content

    sym_res = asyncio.run(
        ro_tools["read_file"].execute(
            ToolCall(id="3", name="read_file", arguments={"path": "escape_link.txt"})
        )
    )
    assert sym_res.is_error is True
    assert "escapes workspace root" in sym_res.content

    rw_tools = {t.name: t for t in make_filesystem_tools(ws, allow_write=True)}
    write_res = asyncio.run(
        rw_tools["write_file"].execute(
            ToolCall(
                id="4",
                name="write_file",
                arguments={"path": "sub/hello.txt", "content": "hello world"},
            )
        )
    )
    assert write_res.is_error is False
    read_res = asyncio.run(
        rw_tools["read_file"].execute(
            ToolCall(id="5", name="read_file", arguments={"path": "sub/hello.txt"})
        )
    )
    assert read_res.content == "hello world"

    info_res = asyncio.run(
        rw_tools["file_info"].execute(
            ToolCall(id="6", name="file_info", arguments={"path": "sub/hello.txt"})
        )
    )
    assert '"size_bytes": 11' in info_res.content

    move_res = asyncio.run(
        rw_tools["move_file"].execute(
            ToolCall(
                id="7",
                name="move_file",
                arguments={"source": "sub/hello.txt", "destination": "moved.txt"},
            )
        )
    )
    assert move_res.is_error is False
    list_res = asyncio.run(
        rw_tools["list_dir"].execute(ToolCall(id="8", name="list_dir", arguments={}))
    )
    assert "moved.txt" in list_res.content
