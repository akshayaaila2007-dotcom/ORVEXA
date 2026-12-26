"""SQLite connection management and initialisation."""
from __future__ import annotations

import sqlite3
from contextlib import contextmanager
from pathlib import Path
from typing import Iterator

from config import get_settings
from database.models import SCHEMA


class DatabaseError(Exception):
    """Raised for any database problem, with a readable message."""


def resolve_path(db_path: str | None = None) -> str:
    return str(db_path or get_settings().db_path)


@contextmanager
def get_connection(db_path: str | None = None) -> Iterator[sqlite3.Connection]:
    path = resolve_path(db_path)
    try:
        Path(path).parent.mkdir(parents=True, exist_ok=True)
        conn = sqlite3.connect(path, timeout=10)
    except (sqlite3.Error, OSError) as exc:
        raise DatabaseError(f"Cannot open database at {path}: {exc}") from exc
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    try:
        yield conn
        conn.commit()
    except sqlite3.Error as exc:
        conn.rollback()
        raise DatabaseError(f"Database error: {exc}") from exc
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def init_db(db_path: str | None = None) -> str:
    """Create all tables if they do not exist; returns the database path."""
    with get_connection(db_path) as conn:
        conn.executescript(SCHEMA)
    return resolve_path(db_path)
