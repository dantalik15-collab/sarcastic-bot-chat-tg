"""PostgreSQL database layer (asyncpg)."""

from __future__ import annotations

import logging
from datetime import datetime, timezone
from typing import Any

import asyncpg

from config import config

logger = logging.getLogger(__name__)

# Module-level connection pool (initialised at startup).
_pool: asyncpg.Pool | None = None

# ---------------------------------------------------------------------------
# Lifecycle
# ---------------------------------------------------------------------------

_SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS chats (
    chat_id         BIGINT PRIMARY KEY,
    message_count   INTEGER   NOT NULL DEFAULT 0,
    last_message_at TIMESTAMPTZ,
    last_bot_response_at TIMESTAMPTZ
);

CREATE TABLE IF NOT EXISTS messages (
    id          SERIAL PRIMARY KEY,
    chat_id     BIGINT      NOT NULL REFERENCES chats(chat_id) ON DELETE CASCADE,
    user_name   TEXT        NOT NULL,
    text        TEXT        NOT NULL,
    created_at  TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE INDEX IF NOT EXISTS idx_messages_chat_created
    ON messages (chat_id, created_at DESC);
"""


async def init() -> None:
    """Create the connection pool and ensure the schema exists."""
    global _pool
    _pool = await asyncpg.create_pool(
        config.database_url,
        min_size=2,
        max_size=10,
        command_timeout=10,
    )
    async with _pool.acquire() as conn:
        await conn.execute(_SCHEMA_SQL)
    logger.info("Database pool initialised, schema ensured.")


async def close() -> None:
    """Gracefully close the pool."""
    global _pool
    if _pool:
        await _pool.close()
        _pool = None
        logger.info("Database pool closed.")


def _get_pool() -> asyncpg.Pool:
    if _pool is None:
        raise RuntimeError("Database pool is not initialised. Call db.init() first.")
    return _pool


# ---------------------------------------------------------------------------
# Chat helpers
# ---------------------------------------------------------------------------

async def ensure_chat(chat_id: int) -> None:
    """Insert a chat row if it doesn't exist yet."""
    pool = _get_pool()
    async with pool.acquire() as conn:
        await conn.execute(
            """
            INSERT INTO chats (chat_id) VALUES ($1)
            ON CONFLICT (chat_id) DO NOTHING
            """,
            chat_id,
        )


async def save_message(
    chat_id: int,
    user_name: str,
    text: str,
) -> int:
    """Persist a message and bump the counter. Returns the new message_count."""
    pool = _get_pool()
    now = datetime.now(timezone.utc)
    async with pool.acquire() as conn:
        async with conn.transaction():
            await conn.execute(
                """
                INSERT INTO messages (chat_id, user_name, text, created_at)
                VALUES ($1, $2, $3, $4)
                """,
                chat_id,
                user_name,
                text,
                now,
            )
            row = await conn.fetchrow(
                """
                UPDATE chats
                SET message_count   = message_count + 1,
                    last_message_at = $2
                WHERE chat_id = $1
                RETURNING message_count
                """,
                chat_id,
                now,
            )
            return int(row["message_count"])  # type: ignore[index]


async def get_last_messages(
    chat_id: int,
    limit: int = 3,
) -> list[dict[str, Any]]:
    """Return the last *limit* messages for a chat (oldest first)."""
    pool = _get_pool()
    async with pool.acquire() as conn:
        rows = await conn.fetch(
            """
            SELECT user_name, text, created_at
            FROM messages
            WHERE chat_id = $1
            ORDER BY created_at DESC
            LIMIT $2
            """,
            chat_id,
            limit,
        )
    # Reverse so the list is chronological.
    return [dict(r) for r in reversed(rows)]


async def reset_counter(chat_id: int) -> None:
    """Set message_count back to 0 and record bot response time."""
    pool = _get_pool()
    now = datetime.now(timezone.utc)
    async with pool.acquire() as conn:
        await conn.execute(
            """
            UPDATE chats
            SET message_count        = 0,
                last_bot_response_at = $2
            WHERE chat_id = $1
            """,
            chat_id,
            now,
        )


async def mark_bot_responded(chat_id: int) -> None:
    """Record that the bot has responded (used by silence breaker)."""
    pool = _get_pool()
    now = datetime.now(timezone.utc)
    async with pool.acquire() as conn:
        await conn.execute(
            "UPDATE chats SET last_bot_response_at = $2 WHERE chat_id = $1",
            chat_id,
            now,
        )


async def get_silent_chats(timeout_seconds: int) -> list[dict[str, Any]]:
    """Return chats where no message arrived for *timeout_seconds*
    and the bot has not already reacted to this silence.
    """
    pool = _get_pool()
    async with pool.acquire() as conn:
        rows = await conn.fetch(
            """
            SELECT chat_id, last_message_at
            FROM chats
            WHERE last_message_at IS NOT NULL
              AND last_message_at < now() - make_interval(secs => $1::double precision)
              AND (
                  last_bot_response_at IS NULL
                  OR last_bot_response_at < last_message_at
              )
            """,
            float(timeout_seconds),
        )
    return [dict(r) for r in rows]


async def trim_messages(chat_id: int, keep: int) -> int:
    """Delete the oldest messages exceeding *keep* per chat.

    Returns the number of deleted rows.
    """
    pool = _get_pool()
    async with pool.acquire() as conn:
        result = await conn.execute(
            """
            DELETE FROM messages
            WHERE id IN (
                SELECT id
                FROM messages
                WHERE chat_id = $1
                ORDER BY created_at DESC
                OFFSET $2
            )
            """,
            chat_id,
            keep,
        )
        # result looks like 'DELETE <n>'
        count = int(result.split()[-1])
        if count:
            logger.debug("Trimmed %d old messages for chat %d", count, chat_id)
        return count
