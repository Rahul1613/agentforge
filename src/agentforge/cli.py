"""Command-line interface for AgentForge."""

import asyncio
import json
import os
import sys
from pathlib import Path

import httpx
import typer
from rich.console import Console
from rich.table import Table

from agentforge.agent import build_agent_from_config
from agentforge.config import (
    AgentConfig,
    LimitsConfig,
    ProviderConfig,
    load_agent_config,
    load_workflow_config,
)
from agentforge.errors import AgentForgeError, ConfigError
from agentforge.events import EventBus, JsonlTracer, format_trace_markdown
from agentforge.memory.long_term import MemoryStore, default_memory_db_path
from agentforge.memory.short_term import ConversationBuffer
from agentforge.multi import build_workflow_from_config
from agentforge.planner import Executor
from agentforge.tools.builtin import build_builtin_registry

app = typer.Typer(name="agentforge", no_args_is_help=True)
config_app = typer.Typer(help="Validate YAML configuration without starting a run.")
workflow_app = typer.Typer(help="Run multi-agent workflows.")
agents_app = typer.Typer(help="Inspect example agents.")
tools_app = typer.Typer(help="Inspect built-in tools.")
memory_app = typer.Typer(help="Search and manage long-term memory.")
trace_app = typer.Typer(help="Inspect recorded JSONL run traces.")

app.add_typer(config_app, name="config")
app.add_typer(workflow_app, name="workflow")
app.add_typer(agents_app, name="agents")
app.add_typer(tools_app, name="tools")
app.add_typer(memory_app, name="memory")
app.add_typer(trace_app, name="trace")

console = Console()


def _examples_dir() -> Path:
    cwd_examples = Path.cwd() / "examples"
    if cwd_examples.is_dir():
        return cwd_examples
    return Path(__file__).resolve().parents[2] / "examples"


def _resolve_agent_config(target: str) -> AgentConfig:
    path = Path(target)
    if path.is_file():
        return load_agent_config(path)
    builtin = _examples_dir() / target / "agent.yaml"
    if builtin.is_file():
        return load_agent_config(builtin)
    raise ConfigError(
        f"Agent config '{target}' not found. Pass a path to an agent YAML file "
        "or an example name (research, coder, organizer)."
    )


def _apply_overrides(
    config: AgentConfig,
    *,
    provider: str | None,
    model: str | None,
    workspace: str | None,
    max_steps: int | None,
    planned: bool,
    apply_changes: bool,
) -> AgentConfig:
    updates: dict[str, object] = {}
    if provider is not None:
        if isinstance(config.provider, ProviderConfig):
            updates["provider"] = config.provider.model_copy(update={"name": provider})
        else:
            updates["provider"] = provider
    if model is not None:
        updates["model"] = model
    if workspace is not None:
        updates["workspace"] = workspace
    if max_steps is not None:
        limits: LimitsConfig = config.limits.model_copy(update={"max_steps": max_steps})
        updates["limits"] = limits
    if planned:
        updates["mode"] = "planned"
    if apply_changes:
        updates["apply_changes"] = True
        updates["allow_write"] = True
    return config.model_copy(update=updates)


@app.command()
def run(
    agent_target: str = typer.Argument(..., help="Agent YAML path or built-in name."),
    task: str = typer.Argument(..., help="Task prompt for the agent."),
    provider: str | None = typer.Option(None, "--provider", help="Override provider name."),
    model: str | None = typer.Option(None, "--model", help="Override model name."),
    workspace: str | None = typer.Option(None, "--workspace", help="Override workspace root."),
    max_steps: int | None = typer.Option(None, "--max-steps", help="Override max steps."),
    planned: bool = typer.Option(False, "--planned", help="Run in planner-executor mode."),
    apply_changes: bool = typer.Option(False, "--apply", help="Enable writes for apply mode."),
    trace: bool = typer.Option(True, "--trace/--no-trace", help="Write JSONL run trace."),
    as_json: bool = typer.Option(False, "--json", help="Print RunResult as JSON."),
) -> None:
    """Run a single agent on a task."""
    try:
        config = _resolve_agent_config(agent_target)
        config = _apply_overrides(
            config,
            provider=provider,
            model=model,
            workspace=workspace,
            max_steps=max_steps,
            planned=planned,
            apply_changes=apply_changes,
        )
    except ConfigError as exc:
        console.print(f"[red]Config error:[/red] {exc}")
        raise typer.Exit(code=2) from exc

    bus = EventBus()
    if trace:
        bus.subscribe(JsonlTracer())

    try:
        agent = build_agent_from_config(config, event_bus=bus)
        if config.mode == "planned":
            executor = Executor(
                agent,
                max_replans=config.max_replans,
                max_parallel_steps=config.max_parallel_steps,
                event_bus=bus,
            )
            result = asyncio.run(executor.run(task))
        else:
            result = asyncio.run(agent.run(task))
    except AgentForgeError as exc:
        console.print(f"[red]Runtime error:[/red] {exc}")
        raise typer.Exit(code=1) from exc

    if as_json:
        typer.echo(json.dumps(result.model_dump(), indent=2))
        return

    console.print(result.output)
    console.print(
        f"\n[dim]stop_reason={result.stop_reason} steps={result.steps} "
        f"tokens={result.usage.total_tokens} trace={result.trace_id}[/dim]"
    )


@app.command()
def chat(
    agent_target: str = typer.Argument(..., help="Agent YAML path or built-in name."),
    trace: bool = typer.Option(True, "--trace/--no-trace", help="Write JSONL run trace."),
) -> None:
    """Start an interactive chat session with an agent."""
    try:
        config = _resolve_agent_config(agent_target)
    except ConfigError as exc:
        console.print(f"[red]Config error:[/red] {exc}")
        raise typer.Exit(code=2) from exc

    bus = EventBus()
    if trace:
        bus.subscribe(JsonlTracer())
    agent = build_agent_from_config(config, event_bus=bus)
    buffer = ConversationBuffer(
        token_budget=config.memory.short_term_budget,
        keep_last_turns=config.memory.keep_last_turns,
    )
    console.print(f"Chatting with '{agent.name}'. Commands: /exit, /memory, /tools")

    while True:
        try:
            prompt = typer.prompt("you").strip()
        except (EOFError, KeyboardInterrupt):
            break
        if not prompt:
            continue
        if prompt == "/exit":
            break
        if prompt == "/tools":
            names = ", ".join(t.name for t in agent.tools.list()) or "(none)"
            console.print(f"Tools: {names}")
            continue
        if prompt == "/memory":
            if agent.memory_store is None:
                console.print("Long-term memory is disabled for this agent.")
            else:
                records = agent.memory_store.list(agent=agent.name, limit=10)
                if not records:
                    console.print("No stored memories.")
                for rec in records:
                    console.print(f"#{rec.id} {rec.text}")
            continue
        try:
            result = asyncio.run(agent.run(prompt, buffer=buffer))
        except AgentForgeError as exc:
            console.print(f"[red]Error:[/red] {exc}")
            continue
        console.print(result.output)


@config_app.command("validate")
def validate_config(
    path: Path,
    workflow: bool = typer.Option(False, "--workflow", help="Validate a workflow YAML file."),
) -> None:
    """Check configuration, including raw secrets, without invoking any providers."""
    try:
        if workflow:
            flow = load_workflow_config(path)
            typer.echo(f"Valid workflow: {flow.name} ({len(flow.agents)} agents)")
        else:
            agent = load_agent_config(path)
            typer.echo(f"Valid agent: {agent.name}")
    except ConfigError as exc:
        typer.echo(f"Config error: {exc}", err=True)
        raise typer.Exit(code=2) from exc


@workflow_app.command("run")
def workflow_run(
    workflow_yaml: str = typer.Argument(..., help="Path to workflow YAML file."),
    task: str = typer.Argument(..., help="Task prompt for the workflow."),
    trace: bool = typer.Option(True, "--trace/--no-trace", help="Write JSONL run trace."),
    as_json: bool = typer.Option(False, "--json", help="Print RunResult as JSON."),
) -> None:
    """Execute a multi-agent workflow YAML file."""
    try:
        config = load_workflow_config(workflow_yaml)
    except ConfigError as exc:
        console.print(f"[red]Config error:[/red] {exc}")
        raise typer.Exit(code=2) from exc

    bus = EventBus()
    if trace:
        bus.subscribe(JsonlTracer())

    try:
        workflow = build_workflow_from_config(config, event_bus=bus)
        result = asyncio.run(workflow.run(task))
    except AgentForgeError as exc:
        console.print(f"[red]Runtime error:[/red] {exc}")
        raise typer.Exit(code=1) from exc

    if as_json:
        typer.echo(json.dumps(result.model_dump(), indent=2))
        return

    console.print(result.output)
    console.print(
        f"\n[dim]stop_reason={result.stop_reason} steps={result.steps} "
        f"tokens={result.usage.total_tokens} trace={result.trace_id}[/dim]"
    )


@agents_app.command("list")
def agents_list() -> None:
    """List bundled example agent configurations."""
    root = _examples_dir()
    table = Table(title="Available Agents")
    table.add_column("Name")
    table.add_column("Mode")
    table.add_column("Description")
    if root.is_dir():
        for path in sorted(root.glob("*/agent.yaml")):
            cfg = load_agent_config(path)
            table.add_row(cfg.name, cfg.mode, cfg.description)
    console.print(table)


@tools_app.command("list")
def tools_list(
    verbose: bool = typer.Option(False, "--verbose", help="Print JSON schemas."),
) -> None:
    """List built-in tools."""
    store = MemoryStore(":memory:")
    try:
        registry = build_builtin_registry(
            workspace=Path.cwd(),
            allow_write=True,
            allowed_commands=["python"],
            memory_store=store,
        )
        for item in registry.list():
            console.print(f"[bold]{item.name}[/bold]: {item.description}")
            if verbose:
                console.print(json.dumps(item.parameters, indent=2))
    finally:
        store.close()


@memory_app.command("search")
def memory_search(
    query: str = typer.Argument(..., help="Search query."),
    agent: str | None = typer.Option(None, "--agent", help="Filter by agent name."),
    limit: int = typer.Option(5, "--limit", help="Max results."),
) -> None:
    """Search long-term memory with FTS5 ranking."""
    store = MemoryStore()
    try:
        records = store.search(query, agent=agent, limit=limit)
        if not records:
            console.print("No matching memories.")
            return
        for rec in records:
            tags = f" [{', '.join(rec.tags)}]" if rec.tags else ""
            console.print(f"#{rec.id} ({rec.agent}){tags}: {rec.text}")
    finally:
        store.close()


@memory_app.command("list")
def memory_list(
    agent: str | None = typer.Option(None, "--agent", help="Filter by agent name."),
    limit: int = typer.Option(20, "--limit", help="Max results."),
) -> None:
    """List recent long-term memory records."""
    store = MemoryStore()
    try:
        records = store.list(agent=agent, limit=limit)
        if not records:
            console.print("No stored memories.")
            return
        for rec in records:
            tags = f" [{', '.join(rec.tags)}]" if rec.tags else ""
            console.print(f"#{rec.id} ({rec.agent}){tags}: {rec.text}")
    finally:
        store.close()


@memory_app.command("add")
def memory_add(
    text: str = typer.Argument(..., help="Text to store."),
    agent: str = typer.Option("default", "--agent", help="Agent name."),
    tags: str = typer.Option("", "--tags", help="Comma-separated tags."),
) -> None:
    """Add a note to long-term memory."""
    tag_list = [t.strip() for t in tags.split(",") if t.strip()]
    store = MemoryStore()
    try:
        rec = store.add(text, agent=agent, tags=tag_list)
        console.print(f"Saved memory #{rec.id}.")
    finally:
        store.close()


@memory_app.command("delete")
def memory_delete(
    memory_id: int = typer.Argument(..., help="ID of the memory to delete."),
) -> None:
    """Delete a single long-term memory record by ID."""
    store = MemoryStore()
    try:
        if not store.delete(memory_id):
            console.print(f"Memory #{memory_id} not found.")
            raise typer.Exit(code=1)
        console.print(f"Deleted memory #{memory_id}.")
    finally:
        store.close()


@memory_app.command("clear")
def memory_clear(
    agent: str | None = typer.Option(None, "--agent", help="Clear only this agent's memories."),
    yes: bool = typer.Option(False, "--yes", help="Confirm deletion."),
) -> None:
    """Clear stored memories."""
    if not yes:
        console.print("Pass --yes to confirm clearing memories.")
        raise typer.Exit(code=2)
    store = MemoryStore()
    try:
        count = store.clear(agent=agent)
        console.print(f"Deleted {count} memory record(s).")
    finally:
        store.close()


@trace_app.command("list")
def trace_list() -> None:
    """List recorded run trace IDs."""
    tracer = JsonlTracer()
    traces = tracer.list_traces()
    if not traces:
        console.print("No traces found.")
        return
    for run_id in traces:
        console.print(run_id)


@trace_app.command("show")
def trace_show(
    run_id: str = typer.Argument(..., help="Trace run ID."),
) -> None:
    """Render a recorded JSONL trace as a timeline table."""
    tracer = JsonlTracer()
    try:
        events = tracer.load_trace(run_id)
    except FileNotFoundError as exc:
        console.print(f"[red]{exc}[/red]")
        raise typer.Exit(code=1) from exc

    table = Table(title=f"Trace {run_id}")
    table.add_column("Time")
    table.add_column("Event")
    table.add_column("Agent")
    table.add_column("Details")
    for event in events:
        short_time = event.timestamp.split("T")[-1][:12]
        detail = json.dumps(event.payload, ensure_ascii=False)
        table.add_row(short_time, event.event_type, event.agent, detail[:140])
    console.print(table)


@trace_app.command("export")
def trace_export(
    run_id: str = typer.Argument(..., help="Trace run ID."),
    output: Path | None = typer.Option(None, "--output", help="Write Markdown to this file."),
) -> None:
    """Export a recorded trace as a Markdown table."""
    tracer = JsonlTracer()
    try:
        events = tracer.load_trace(run_id)
        markdown = format_trace_markdown(events)
        if output is None:
            typer.echo(markdown, nl=False)
        elif output.exists() and output.samefile(tracer.trace_path(run_id)):
            typer.echo("Choose a different file from the source trace.", err=True)
            raise typer.Exit(code=1)
        else:
            output.write_text(markdown, encoding="utf-8")
    except OSError as exc:
        typer.echo(str(exc), err=True)
        raise typer.Exit(code=1) from exc


@trace_app.command("delete")
def trace_delete(
    run_id: str = typer.Argument(..., help="Trace run ID to delete."),
) -> None:
    """Delete a recorded JSONL trace file."""
    tracer = JsonlTracer()
    if not tracer.delete_trace(run_id):
        console.print(f"[red]Trace '{run_id}' not found.[/red]")
        raise typer.Exit(code=1)
    console.print(f"Deleted trace '{run_id}'.")


@app.command()
def doctor() -> None:
    """Check Python version, provider keys, Ollama reachability, and memory DB."""
    ok = True
    py_ver = f"{sys.version_info.major}.{sys.version_info.minor}.{sys.version_info.micro}"
    console.print(f"[green]OK[/green] Python {py_ver}")

    for var in ("OPENAI_API_KEY", "ANTHROPIC_API_KEY", "OPENROUTER_API_KEY"):
        if os.environ.get(var, "").strip():
            console.print(f"[green]OK[/green] {var} is set")
        else:
            console.print(f"[yellow]MISSING[/yellow] {var} is not set")

    ollama_host = os.environ.get("OLLAMA_HOST", "http://localhost:11434").rstrip("/")
    try:
        resp = httpx.get(f"{ollama_host}/api/tags", timeout=2.0)
        if resp.status_code == 200:
            console.print(f"[green]OK[/green] Ollama reachable at {ollama_host}")
        else:
            console.print(
                f"[yellow]WARN[/yellow] Ollama at {ollama_host} returned HTTP {resp.status_code}"
            )
    except httpx.RequestError:
        console.print(f"[yellow]WARN[/yellow] Ollama not reachable at {ollama_host}")

    db_path = default_memory_db_path()
    try:
        store = MemoryStore(db_path)
        store.close()
        console.print(f"[green]OK[/green] Memory DB writable at {db_path}")
    except AgentForgeError as exc:
        console.print(f"[red]FAIL[/red] Memory DB not writable at {db_path}: {exc}")
        ok = False

    if not ok:
        raise typer.Exit(code=1)
