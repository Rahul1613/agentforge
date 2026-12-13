"""Workspace-sandboxed filesystem tools."""

import shutil
from datetime import UTC, datetime
from pathlib import Path

from agentforge.errors import SandboxError
from agentforge.tools.decorator import Tool, tool


def _resolve_in_workspace(root: Path, raw_path: str) -> Path:
    base = root.resolve()
    candidate = Path(raw_path)
    target = (candidate if candidate.is_absolute() else base / candidate).resolve()
    try:
        target.relative_to(base)
    except ValueError as exc:
        raise SandboxError(
            f"Path '{raw_path}' escapes workspace root '{base}'. "
            "Use a relative path inside the workspace."
        ) from exc
    return target


def make_filesystem_tools(root: Path, *, allow_write: bool = False) -> list[Tool]:
    """Create filesystem tools bound to a resolved workspace root."""
    workspace = root.resolve()

    @tool
    def read_file(path: str) -> str:
        """Read a UTF-8 text file inside the workspace.

        Args:
            path: File path relative to the workspace root.
        """
        target = _resolve_in_workspace(workspace, path)
        if not target.is_file():
            raise FileNotFoundError(f"File not found: {path}")
        return target.read_text(encoding="utf-8")

    @tool
    def list_dir(path: str = ".") -> str:
        """List files and directories inside a workspace directory.

        Args:
            path: Directory path relative to the workspace root.
        """
        target = _resolve_in_workspace(workspace, path)
        if not target.is_dir():
            raise NotADirectoryError(f"Not a directory: {path}")
        entries = sorted(target.iterdir(), key=lambda p: (not p.is_dir(), p.name.lower()))
        lines = [f"{entry.name}/" if entry.is_dir() else entry.name for entry in entries]
        return "\n".join(lines) if lines else "(empty directory)"

    @tool
    def file_info(path: str) -> dict[str, object]:
        """Return metadata for a file or directory inside the workspace.

        Args:
            path: Path relative to the workspace root.
        """
        target = _resolve_in_workspace(workspace, path)
        if not target.exists():
            raise FileNotFoundError(f"Path not found: {path}")
        stat = target.stat()
        rel = str(target.relative_to(workspace))
        kind = "directory" if target.is_dir() else "file"
        return {
            "path": rel,
            "type": kind,
            "size_bytes": stat.st_size,
            "modified_at": datetime.fromtimestamp(stat.st_mtime, tz=UTC).isoformat(),
        }

    tools: list[Tool] = [read_file, list_dir, file_info]

    if allow_write:

        @tool
        def write_file(path: str, content: str) -> str:
            """Write UTF-8 text to a file inside the workspace, creating parent dirs.

            Args:
                path: Destination file path relative to the workspace root.
                content: Text content to write.
            """
            target = _resolve_in_workspace(workspace, path)
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(content, encoding="utf-8")
            return f"Wrote {len(content)} characters to {target.relative_to(workspace)}"

        @tool
        def move_file(source: str, destination: str) -> str:
            """Move or rename a file or directory inside the workspace.

            Args:
                source: Existing path relative to the workspace root.
                destination: Target path relative to the workspace root.
            """
            src = _resolve_in_workspace(workspace, source)
            dst = _resolve_in_workspace(workspace, destination)
            if not src.exists():
                raise FileNotFoundError(f"Source path not found: {source}")
            dst.parent.mkdir(parents=True, exist_ok=True)
            shutil.move(str(src), str(dst))
            return f"Moved {src.relative_to(workspace)} to {dst.relative_to(workspace)}"

        @tool
        def make_dir(path: str) -> str:
            """Create a directory (and missing parents) inside the workspace.

            Args:
                path: Directory path relative to the workspace root.
            """
            target = _resolve_in_workspace(workspace, path)
            target.mkdir(parents=True, exist_ok=True)
            return f"Created directory {target.relative_to(workspace)}"

        tools.extend([write_file, move_file, make_dir])

    return tools
