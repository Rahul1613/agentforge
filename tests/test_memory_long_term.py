"""Tests for SQLite + FTS5 long-term memory store."""

from pathlib import Path

import pytest

from agentforge.errors import MemoryError
from agentforge.memory.long_term import MemoryStore


def test_long_term_memory_migration_fts_and_crud(tmp_path: Path) -> None:
    db_file = tmp_path / "mem.db"
    store = MemoryStore(db_file)
    r1 = store.add("SQLite FTS5 supports bm25 ranking", agent="research", tags=["sqlite", "search"])
    r2 = store.add("Use pytest for running unit tests", agent="coder", tags=["python"])
    r3 = store.add("SQLite WAL mode improves concurrency", agent="research", tags=["sqlite"])

    hits = store.search("SQLite bm25", agent="research", limit=5)
    assert len(hits) == 2
    assert hits[0].id == r1.id
    assert hits[0].score is not None

    # Punctuation should not trigger FTS5 syntax errors.
    assert store.search("sqlite: (bm25)?", agent="research")

    listed = store.list(agent="coder")
    assert [r.id for r in listed] == [r2.id]

    assert store.delete(r3.id) is True
    assert store.delete(99999) is False
    assert store.clear(agent="research") == 1
    assert store.clear() == 1
    store.close()


def test_long_term_memory_error_paths(tmp_path: Path) -> None:
    store = MemoryStore(":memory:")
    try:
        with pytest.raises(MemoryError, match="empty"):
            store.add("   ")
        assert store.search("...!?") == []
    finally:
        store.close()

    dir_path = tmp_path / "not_a_db_file"
    dir_path.mkdir()
    with pytest.raises(MemoryError, match="Failed to open memory database"):
        MemoryStore(dir_path)
