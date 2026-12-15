"""Smoke tests for the agentforge Typer CLI."""

from pathlib import Path

import pytest
from typer.testing import CliRunner

from agentforge.cli import app
from agentforge.memory.long_term import MemoryStore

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


def test_cli_memory_delete(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    db_path = tmp_path / "cli_memory.db"
    monkeypatch.setenv("AGENTFORGE_MEMORY_DB", str(db_path))
    store = MemoryStore(db_path)
    try:
        removed = store.add("Obsolete SQLite note", agent="research")
        kept = store.add("Keep this note", agent="coder")
    finally:
        store.close()

    result = runner.invoke(app, ["memory", "delete", str(removed.id)])
    assert result.exit_code == 0, result.output
    assert f"Deleted memory #{removed.id}." in result.output

    store = MemoryStore(db_path)
    try:
        assert [record.id for record in store.list()] == [kept.id]
        assert store.search("Obsolete") == []
    finally:
        store.close()


def test_cli_memory_delete_missing_id(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    db_path = tmp_path / "cli_memory.db"
    monkeypatch.setenv("AGENTFORGE_MEMORY_DB", str(db_path))
    store = MemoryStore(db_path)
    try:
        kept = store.add("Keep this note")
    finally:
        store.close()
    missing_id = kept.id + 1

    result = runner.invoke(app, ["memory", "delete", str(missing_id)])
    assert result.exit_code == 1, result.output
    assert f"Memory #{missing_id} not found." in result.output

    store = MemoryStore(db_path)
    try:
        assert [record.id for record in store.list()] == [kept.id]
    finally:
        store.close()


def test_cli_trace_delete(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    traces_dir = tmp_path / "traces"
    monkeypatch.setenv("AGENTFORGE_TRACES_DIR", str(traces_dir))
    traces_dir.mkdir(parents=True)
    trace_file = traces_dir / "run-abc.jsonl"
    trace_file.write_text("", encoding="utf-8")

    ok_res = runner.invoke(app, ["trace", "delete", "run-abc"])
    assert ok_res.exit_code == 0, ok_res.output
    assert "Deleted trace 'run-abc'." in ok_res.output
    assert not trace_file.exists()

    miss_res = runner.invoke(app, ["trace", "delete", "missing-run"])
    assert miss_res.exit_code == 1
    assert "not found" in miss_res.output


def test_trace_export_markdown(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    from agentforge.events import Event

    monkeypatch.setenv("AGENTFORGE_TRACES_DIR", str(tmp_path))
    event = Event(
        run_id="sample",
        timestamp="2026-01-01T00:00:00Z",
        event_type="run_started",
        agent="writer | reviewer",
        payload={"message": "line 1\nline 2", "token": "private fixture"},
    )
    (tmp_path / "sample.jsonl").write_text(event.model_dump_json() + "\n", encoding="utf-8")

    result = runner.invoke(app, ["trace", "export", "sample"])

    assert result.exit_code == 0, result.output
    assert result.output.startswith("| Timestamp | Event | Agent |")
    assert len(result.output.splitlines()) == 3
    assert event.timestamp in result.output
    assert "run_started" in result.output
    assert r"writer \| reviewer" in result.output
    assert "private fixture" not in result.output


def test_trace_export_file(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    from agentforge.events import Event

    monkeypatch.setenv("AGENTFORGE_TRACES_DIR", str(tmp_path))
    event = Event(run_id="example", agent="編集", event_type="run_finished")
    (tmp_path / "example.jsonl").write_text(event.model_dump_json(), encoding="utf-8")
    output = tmp_path / "table.md"
    args = ["trace", "export", "example"]
    result = runner.invoke(app, [*args, "--output", str(output)])
    assert result.exit_code == 0, result.output
    assert output.read_text(encoding="utf-8") == runner.invoke(app, args).output
    assert "編集" in output.read_text(encoding="utf-8")

    assert runner.invoke(app, [*args, "--output", str(tmp_path)]).exit_code == 1
    missing = runner.invoke(app, ["trace", "export", "absent", "--output", str(output)])
    assert missing.exit_code == 1
    assert "not found" in missing.output
    assert "編集" in output.read_text(encoding="utf-8")

    source = tmp_path / "example.jsonl"
    assert runner.invoke(app, [*args, "--output", str(source)]).exit_code == 1
    assert source.read_text(encoding="utf-8") == event.model_dump_json()


def test_config_validate_agent(tmp_path: Path) -> None:
    path = tmp_path / "agent.yaml"
    path.write_text("name: demo\nmodel: test\nsystem_prompt: hello\n", encoding="utf-8")

    result = runner.invoke(app, ["config", "validate", str(path)])

    assert result.exit_code == 0, result.output
    assert "demo" in result.output


def test_config_validate_workflow(tmp_path: Path) -> None:
    path = tmp_path / "flow.yaml"
    source = (
        "name: handoff\nentry: writer\nagents:\n"
        "  writer: {name: writer, model: test, system_prompt: hello}\n"
    )
    path.write_text(source, encoding="utf-8")
    args = ["config", "validate", str(path), "--workflow"]
    result = runner.invoke(app, args)
    assert result.exit_code == 0, result.output
    assert "handoff" in result.output

    path.write_text(source.replace("entry: writer", "entry: absent"), encoding="utf-8")
    result = runner.invoke(app, args)
    assert result.exit_code == 2
    assert "entry agent 'absent'" in result.output


@pytest.mark.parametrize(
    ("source", "message"),
    [("name: [", "Invalid YAML"), ("name: demo", "system_prompt")],
)
def test_config_validate_errors(tmp_path: Path, source: str, message: str) -> None:
    path = tmp_path / "invalid.yaml"
    path.write_text(source, encoding="utf-8")
    result = runner.invoke(app, ["config", "validate", str(path)])
    assert result.exit_code == 2
    assert message in result.output
