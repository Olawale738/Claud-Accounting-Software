"""Database access helpers — single place that knows about the ocean_stream schema."""
from __future__ import annotations

from typing import Any, Iterable, Sequence
from contextlib import contextmanager

from django.db import connections

SCHEMA = "ocean_stream"


@contextmanager
def cursor(alias: str = "default"):
    conn = connections[alias]
    with conn.cursor() as c:
        c.execute(f"SET search_path TO {SCHEMA};")
        yield c


def query(sql: str, params: Sequence[Any] = ()) -> list[tuple]:
    """Run a SELECT and return all rows. Never raises — returns [] on failure."""
    try:
        with cursor() as c:
            c.execute(sql, params)
            return c.fetchall()
    except Exception:
        return []


def execute(sql: str, params: Sequence[Any] = ()) -> None:
    """Run an INSERT/UPDATE/DELETE."""
    with cursor() as c:
        c.execute(sql, params)


def scalar(sql: str, params: Sequence[Any] = (), default: Any = 0) -> Any:
    """Return the first column of the first row, with a typed default."""
    try:
        rows = query(sql, params)
        if not rows or rows[0][0] is None:
            return default
        val = rows[0][0]
        if isinstance(default, (int, float)):
            try:
                return float(val) if isinstance(default, float) else int(val)
            except (TypeError, ValueError):
                return default
        return val
    except Exception:
        return default


def next_id(table: str, id_col: str) -> int:
    """Return MAX(id)+1 for legacy schema tables without sequences."""
    return int(scalar(f"SELECT COALESCE(MAX({id_col}), 0) + 1 FROM {table}"))
