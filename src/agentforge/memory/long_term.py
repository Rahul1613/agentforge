"""SQLite + FTS5 long-term memory store with bm25 ranking."""

import json
import os
import re
import sqlite3
from collections.abc import Sequence
from datetime import UTC, datetime
from pathlib import Path

from pydantic import BaseModel

from agentforge.errors import MemoryError

_SCHEMA_VERSION = 1

_MIGRATION_V1 = """
CREATE TABLE IF NOT EXISTS memories (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    agent      TEXT NOT NULL,
    text       TEXT NOT NULL,
    tags       TEXT NOT NULL DEFAULT '[]',
    created_at TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_memories_agent_created
    ON memories(agent, created_at DESC);

CREATE VIRTUAL TABLE IF NOT EXISTS memories_fts USING fts5(
    text,
    tags,
    content='memories',
    content_rowid='id',
    tokenize='porter unicode61'
);

CREATE TRIGGER IF NOT EXISTS memories_ai AFTER INSERT ON memories BEGIN
    INSERT INTO memories_fts(rowid, text, tags)
    VALUES (new.id, new.text, new.tags);
END;

CREATE TRIGGER IF NOT EXISTS memories_ad AFTER DELETE ON memories BEGIN
    INSERT INTO memories_fts(memories_fts, rowid, text, tags)
    VALUES ('delete', old.id, old.text, old.tags);
END;

CREATE TRIGGER IF NOT EXISTS memories_au AFTER UPDATE ON memories BEGIN
    INSERT INTO memories_fts(memories_fts, rowid, text, tags)
    VALUES ('delete', old.id, old.text, old.tags);
    INSERT INTO memories_fts(rowid, text, tags)
    VALUES (new.id, new.text, new.tags);
END;
"""

_TOKEN_RE = re.compile(r"[A-Za-z0-9_]+")


class MemoryRecord(BaseModel):
    """A single note stored in long-term SQLite memory."""

    id: int
    agent: str
    text: str
    tags: list[str]
    created_at: str
    score: float | None = None


def default_memory_db_path() -> Path:
    """Return the default SQLite path for long-term memory."""
    override = os.environ.get("AGENTFORGE_MEMORY_DB", "").strip()
    if override:
        return Path(override).expanduser()
    return Path.home() / ".agentforge" / "memory.db"


def _to_fts_query(query: str) -> str:
    tokens = _TOKEN_RE.findall(query)
    if not tokens:
        return ""
    return " OR ".join(f'"{tok}"' for tok in tokens)


class MemoryStore:
    """Persistent SQLite + FTS5 memory store scoped by agent name."""

    def __init__(self, db_path: str | Path | None = None) -> None:
        resolved = Path(db_path).expanduser() if db_path is not None else default_memory_db_path()
        self.db_path = resolved
        try:
            if str(resolved) != ":memory:":
                resolved.parent.mkdir(parents=True, exist_ok=True)
            self._conn = sqlite3.connect(str(resolved))
            self._conn.row_factory = sqlite3.Row
            self._migrate()
        except (OSError, sqlite3.Error) as exc:
            raise MemoryError(f"Failed to open memory database at {resolved}: {exc}") from exc

    def _migrate(self) -> None:
        row = self._conn.execute("PRAGMA user_version").fetchone()
        version = int(row[0]) if row else 0
        if version < _SCHEMA_VERSION:
            self._conn.executescript(_MIGRATION_V1)
            self._conn.execute(f"PRAGMA user_version = {_SCHEMA_VERSION}")
            self._conn.commit()

    def _row_to_record(self, row: sqlite3.Row, *, include_score: bool = False) -> MemoryRecord:
        tags = json.loads(str(row["tags"]))
        score = float(row["score"]) if include_score else None
        return MemoryRecord(
            id=int(row["id"]),
            agent=str(row["agent"]),
            text=str(row["text"]),
            tags=[str(t) for t in tags],
            created_at=str(row["created_at"]),
            score=score,
        )

    def add(
        self,
        text: str,
        *,
        agent: str = "default",
        tags: Sequence[str] = (),
    ) -> MemoryRecord:
        """Insert a memory record and return the stored entry."""
        cleaned = text.strip()
        if not cleaned:
            raise MemoryError("Memory text must not be empty.")
        created_at = datetime.now(UTC).isoformat()
        tags_json = json.dumps([str(t).strip() for t in tags if str(t).strip()])
        try:
            cur = self._conn.execute(
                "INSERT INTO memories (agent, text, tags, created_at) VALUES (?, ?, ?, ?)",
                (agent, cleaned, tags_json, created_at),
            )
            self._conn.commit()
            record_id = int(cur.lastrowid or 0)
        except sqlite3.Error as exc:
            raise MemoryError(f"Failed to save memory: {exc}") from exc
        return MemoryRecord(
            id=record_id,
            agent=agent,
            text=cleaned,
            tags=json.loads(tags_json),
            created_at=created_at,
        )

    def search(
        self,
        query: str,
        *,
        agent: str | None = None,
        limit: int = 5,
    ) -> list[MemoryRecord]:
        """Search memories with FTS5 bm25 ranking (lower score is more relevant)."""
        fts_query = _to_fts_query(query)
        if not fts_query:
            return []
        try:
            if agent is not None:
                rows = self._conn.execute(
                    """
                    SELECT m.id, m.agent, m.text, m.tags, m.created_at,
                           bm25(memories_fts) AS score
                    FROM memories_fts
                    JOIN memories m ON m.id = memories_fts.rowid
                    WHERE memories_fts MATCH ? AND m.agent = ?
                    ORDER BY score ASC
                    LIMIT ?
                    """,
                    (fts_query, agent, limit),
                ).fetchall()
            else:
                rows = self._conn.execute(
                    """
                    SELECT m.id, m.agent, m.text, m.tags, m.created_at,
                           bm25(memories_fts) AS score
                    FROM memories_fts
                    JOIN memories m ON m.id = memories_fts.rowid
                    WHERE memories_fts MATCH ?
                    ORDER BY score ASC
                    LIMIT ?
                    """,
                    (fts_query, limit),
                ).fetchall()
        except sqlite3.Error as exc:
            raise MemoryError(f"Memory search failed for '{query}': {exc}") from exc
        return [self._row_to_record(row, include_score=True) for row in rows]

    def list(self, *, agent: str | None = None, limit: int = 50) -> list[MemoryRecord]:
        """Return the most recent memory records."""
        try:
            if agent is not None:
                rows = self._conn.execute(
                    """
                    SELECT id, agent, text, tags, created_at
                    FROM memories
                    WHERE agent = ?
                    ORDER BY id DESC
                    LIMIT ?
                    """,
                    (agent, limit),
                ).fetchall()
            else:
                rows = self._conn.execute(
                    """
                    SELECT id, agent, text, tags, created_at
                    FROM memories
                    ORDER BY id DESC
                    LIMIT ?
                    """,
                    (limit,),
                ).fetchall()
        except sqlite3.Error as exc:
            raise MemoryError(f"Failed to list memories: {exc}") from exc
        return [self._row_to_record(row) for row in rows]

    def delete(self, memory_id: int) -> bool:
        """Delete a single memory by id, returning True if a row was removed."""
        try:
            cur = self._conn.execute("DELETE FROM memories WHERE id = ?", (memory_id,))
            self._conn.commit()
            return cur.rowcount > 0
        except sqlite3.Error as exc:
            raise MemoryError(f"Failed to delete memory {memory_id}: {exc}") from exc

    def clear(self, *, agent: str | None = None) -> int:
        """Delete memories (all or for one agent) and return removed count."""
        try:
            if agent is not None:
                cur = self._conn.execute("DELETE FROM memories WHERE agent = ?", (agent,))
            else:
                cur = self._conn.execute("DELETE FROM memories")
            self._conn.commit()
            return cur.rowcount
        except sqlite3.Error as exc:
            raise MemoryError(f"Failed to clear memories: {exc}") from exc

    def close(self) -> None:
        self._conn.close()
