"""Leaderboard storage.

Production uses Supabase PostgreSQL through DATABASE_URL.
Local development keeps using the existing SQLite database when DATABASE_URL
is not set, so the current local workflow remains unchanged.
"""
from __future__ import annotations

import os
from typing import Any
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

import aiosqlite
import asyncpg

from .config import DB_PATH

_pg_pool: asyncpg.Pool | None = None


def _postgres_connection_settings(database_url: str) -> tuple[str, str | None]:
    """Normalize Supabase URLs and enable TLS for remote PostgreSQL hosts."""
    parsed = urlsplit(database_url)
    query_items = parse_qsl(parsed.query, keep_blank_values=True)
    sslmode = next((value for key, value in query_items if key == "sslmode"), None)
    remaining_query = urlencode(
        [(key, value) for key, value in query_items if key != "sslmode"]
    )
    dsn = urlunsplit(
        (parsed.scheme, parsed.netloc, parsed.path, remaining_query, parsed.fragment)
    )

    is_local = parsed.hostname in {"localhost", "127.0.0.1"}
    ssl = None if is_local else "require"
    if sslmode in {"require", "verify-ca", "verify-full"}:
        ssl = "require"

    return dsn, ssl


async def init_db() -> None:
    """Create the leaderboard table and connection pool."""
    global _pg_pool

    database_url = os.getenv("DATABASE_URL", "").strip()
    if database_url:
        dsn, ssl = _postgres_connection_settings(database_url)
        _pg_pool = await asyncpg.create_pool(
            dsn=dsn,
            min_size=1,
            max_size=5,
            ssl=ssl,
            # Supabase transaction poolers do not support prepared statement
            # caching in the same way as a direct PostgreSQL connection.
            statement_cache_size=0,
        )
        async with _pg_pool.acquire() as connection:
            await connection.execute(
                """
                CREATE TABLE IF NOT EXISTS scores (
                    id BIGSERIAL PRIMARY KEY,
                    nickname VARCHAR(32) NOT NULL,
                    difficulty TEXT NOT NULL,
                    score INTEGER NOT NULL,
                    time_seconds DOUBLE PRECISION NOT NULL,
                    created_at TIMESTAMPTZ DEFAULT CURRENT_TIMESTAMP
                )
                """
            )
            await connection.execute(
                """
                CREATE INDEX IF NOT EXISTS idx_scores_score
                ON scores(score DESC)
                """
            )
        return

    # SQLite fallback for local development.
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute(
            """
            CREATE TABLE IF NOT EXISTS scores (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                nickname TEXT NOT NULL,
                difficulty TEXT NOT NULL,
                score INTEGER NOT NULL,
                time_seconds REAL NOT NULL,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
            """
        )
        await db.execute(
            """
            CREATE INDEX IF NOT EXISTS idx_scores_score
            ON scores(score DESC)
            """
        )
        await db.commit()


async def close_db() -> None:
    """Close the PostgreSQL pool during application shutdown."""
    global _pg_pool
    if _pg_pool is not None:
        await _pg_pool.close()
        _pg_pool = None


async def add_score(
    nickname: str, difficulty: str, score: int, time_seconds: float
) -> int:
    clean_nickname = nickname.strip()[:32]

    if _pg_pool is not None:
        async with _pg_pool.acquire() as connection:
            row = await connection.fetchrow(
                """
                INSERT INTO scores (nickname, difficulty, score, time_seconds)
                VALUES ($1, $2, $3, $4)
                RETURNING id
                """,
                clean_nickname,
                difficulty,
                score,
                time_seconds,
            )
            return int(row["id"])

    async with aiosqlite.connect(DB_PATH) as db:
        cursor = await db.execute(
            """
            INSERT INTO scores (nickname, difficulty, score, time_seconds)
            VALUES (?, ?, ?, ?)
            """,
            (clean_nickname, difficulty, score, time_seconds),
        )
        await db.commit()
        return cursor.lastrowid or 0


async def get_top_scores(limit: int = 5) -> list[dict[str, Any]]:
    if _pg_pool is not None:
        async with _pg_pool.acquire() as connection:
            rows = await connection.fetch(
                """
                SELECT nickname, difficulty, score, time_seconds, created_at
                FROM scores
                ORDER BY score DESC, time_seconds ASC
                LIMIT $1
                """,
                limit,
            )
            return [dict(row) for row in rows]

    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        cursor = await db.execute(
            """
            SELECT nickname, difficulty, score, time_seconds, created_at
            FROM scores
            ORDER BY score DESC, time_seconds ASC
            LIMIT ?
            """,
            (limit,),
        )
        rows = await cursor.fetchall()
        return [dict(row) for row in rows]


async def clear_scores() -> None:
    """Utility for testing."""
    if _pg_pool is not None:
        async with _pg_pool.acquire() as connection:
            await connection.execute("DELETE FROM scores")
        return

    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute("DELETE FROM scores")
        await db.commit()
