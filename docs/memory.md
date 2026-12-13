# Memory

## Short-Term Memory

`ConversationBuffer` holds the active message list. It estimates tokens using `len / 4` until a provider reports actual `Usage`, then tracks reported tokens plus newly appended messages.

When usage exceeds `short_term_budget`, `compact()` asks the provider to summarize the oldest non-system groups into a single `Conversation summary:` system message while keeping:

- The initial system prompt
- The last `keep_last_turns` groups
- Every assistant `tool_calls` message paired with its following `tool` result messages

## Long-Term Memory

`MemoryStore` uses SQLite (`~/.agentforge/memory.db` by default, overridable via `AGENTFORGE_MEMORY_DB` or `memory.db_path`).

- Schema migrations are tracked with `PRAGMA user_version`.
- `memories` stores `id`, `agent`, `text`, `tags` (JSON array), and `created_at`.
- `memories_fts` is an FTS5 virtual table kept in sync via triggers and queried with `bm25` ranking.
- All queries are parameterized, and user search text is tokenized and quoted to prevent FTS syntax errors.

When `memory.auto_recall: true`, `Agent.run` searches `MemoryStore` with the task text before the first model call and injects matching notes as a system message.

### CLI

Run `agentforge memory list` to find a record's numeric ID, then delete it:

```bash
agentforge memory delete 42
```

The command uses the default database or `AGENTFORGE_MEMORY_DB`. It prints `Deleted memory #42.` on success. If the ID does not exist, it prints `Memory #42 not found.` and exits with code `1`.
