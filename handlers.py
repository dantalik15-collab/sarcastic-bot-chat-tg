"""Aiogram message handlers."""

from __future__ import annotations

import logging

from aiogram import Router, types, F

import db
import groq_client
from config import config
from prompts import SYSTEM_PROMPT, build_reaction_prompt

logger = logging.getLogger(__name__)

router = Router(name="group_messages")


@router.message(F.text, F.chat.type.in_({"group", "supergroup"}))
async def on_group_text(message: types.Message) -> None:
    """Handle every text message in a group chat."""
    # Ignore messages from bots (including ourselves).
    if message.from_user is None or message.from_user.is_bot:
        return

    chat_id = message.chat.id
    user_name = message.from_user.full_name or message.from_user.username or "Аноним"
    text = message.text or ""

    if not text.strip():
        return

    # Persist ---------------------------------------------------------
    await db.ensure_chat(chat_id)
    count = await db.save_message(chat_id, user_name, text)
    await db.trim_messages(chat_id, config.max_messages_per_chat)

    logger.info(
        "Chat %d | message #%d from %s: %s",
        chat_id,
        count,
        user_name,
        text[:80],
    )

    # React every N messages ------------------------------------------
    if count >= config.messages_before_reply:
        logger.info(
            "Chat %d | counter reached %d, generating response...", chat_id, count
        )
        await _generate_and_send(message, chat_id)
    else:
        logger.info(
            "Chat %d | counter at %d/%d, waiting...",
            chat_id,
            count,
            config.messages_before_reply,
        )


async def _generate_and_send(
    message: types.Message,
    chat_id: int,
) -> None:
    """Fetch context, call Groq, send the reply, reset the counter."""
    last_msgs = await db.get_last_messages(chat_id, limit=config.messages_before_reply)
    if not last_msgs:
        return

    user_prompt = build_reaction_prompt(last_msgs)
    reply = await groq_client.generate_response(SYSTEM_PROMPT, user_prompt)

    logger.info(
        "Chat %d | Groq reply: %s", chat_id, repr(reply[:200]) if reply else "None"
    )

    if reply:
        try:
            await message.answer(reply)
            logger.info("Chat %d | Reply sent successfully", chat_id)
        except Exception:
            logger.exception("Failed to send reply to chat %d", chat_id)
    else:
        logger.warning("Chat %d | No reply generated, skipping", chat_id)

    # Reset counter regardless — avoid spamming on repeated failures.
    await db.reset_counter(chat_id)
