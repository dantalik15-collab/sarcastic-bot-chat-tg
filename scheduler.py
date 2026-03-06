"""Background scheduler that breaks the silence in idle chats."""

from __future__ import annotations

import logging

from aiogram import Bot
from apscheduler.schedulers.asyncio import AsyncIOScheduler
from apscheduler.triggers.interval import IntervalTrigger

import db
import groq_client
from config import config
from prompts import SYSTEM_PROMPT, build_silence_prompt

logger = logging.getLogger(__name__)

_scheduler: AsyncIOScheduler | None = None


async def _check_silence(bot: Bot) -> None:
    """Find silent chats and post a sarcastic nudge."""
    try:
        silent_chats = await db.get_silent_chats(config.silence_timeout_seconds)
    except Exception:
        logger.exception("Error fetching silent chats")
        return

    for chat in silent_chats:
        chat_id: int = chat["chat_id"]
        try:
            last_msgs = await db.get_last_messages(chat_id, limit=3)
            if not last_msgs:
                continue

            user_prompt = build_silence_prompt(last_msgs)
            reply = await groq_client.generate_response(SYSTEM_PROMPT, user_prompt)

            if reply:
                await bot.send_message(chat_id, reply)
                logger.info("Broke silence in chat %d", chat_id)

            # Mark as responded so we don't spam.
            await db.mark_bot_responded(chat_id)

        except Exception:
            logger.exception("Error breaking silence in chat %d", chat_id)


def start(bot: Bot) -> AsyncIOScheduler:
    """Create and start the background scheduler."""
    global _scheduler
    _scheduler = AsyncIOScheduler(timezone="UTC")
    _scheduler.add_job(
        _check_silence,
        trigger=IntervalTrigger(seconds=config.silence_check_interval_seconds),
        args=[bot],
        id="silence_checker",
        replace_existing=True,
    )
    _scheduler.start()
    logger.info(
        "Silence checker started (interval=%ds, timeout=%ds)",
        config.silence_check_interval_seconds,
        config.silence_timeout_seconds,
    )
    return _scheduler


def stop() -> None:
    """Shut down the scheduler gracefully."""
    global _scheduler
    if _scheduler and _scheduler.running:
        _scheduler.shutdown(wait=False)
        _scheduler = None
        logger.info("Scheduler stopped.")
