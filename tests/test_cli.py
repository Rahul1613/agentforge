"""Smoke tests for the agentforge Typer CLI."""

from pathlib import Path

import pytest
from typer.testing import CliRunner

from agentforge.cli import app

runner = CliRunner()


def test_cli_help_agents_tools_memory_and_trace(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    db_path = tmp_path / "cli_memory.db"
    traces_dir = tmp_path / "traces"
    monkeypatch.setenv("AGENTFORGE_MEMORY_DB", str(db_path))
    monkeypatch.setenv("AGENTFORGE_TRACES_DIR", str(traces_dir))

    assert runner.invoke(app, ["--help"]).exit_code == 0
    agents_res = runner.invoke(app, ["agents", "list"])
    assert agents_res.exit_code == 0
    assert "research" in agents_res.output

    tools_res = runner.invoke(app, ["tools", "list"])
    assert tools_res.exit_code == 0
    assert "calc" in tools_res.output

    add_res = runner.invoke(app, ["memory", "add", "CLI memory test", "--tags", "cli"])
    assert add_res.exit_code == 0
    search_res = runner.invoke(app, ["memory", "search", "CLI"])
    assert search_res.exit_code == 0
    assert "CLI memory test" in search_res.output

    clear_no_yes = runner.invoke(app, ["memory", "clear"])
    assert clear_no_yes.exit_code == 2
    clear_ok = runner.invoke(app, ["memory", "clear", "--yes"])
    assert clear_ok.exit_code == 0

    missing_agent = runner.invoke(app, ["run", "does-not-exist", "hi"])
    assert missing_agent.exit_code == 2

    trace_list = runner.invoke(app, ["trace", "list"])
    assert trace_list.exit_code == 0
