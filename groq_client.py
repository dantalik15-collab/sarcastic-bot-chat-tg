"""Async client for the OpenRouter chat-completion API."""

from __future__ import annotations

import asyncio
import logging
from typing import Any

import aiohttp

from config import config

logger = logging.getLogger(__name__)

_MAX_RETRIES = 3
_RETRY_DELAYS = (2, 5, 10)  # seconds between retries


async def generate_response(
    system_prompt: str,
    user_prompt: str,
    *,
    timeout: float = 30.0,
) -> str | None:
    """Send a chat-completion request to OpenRouter and return the reply text.

    Retries up to 3 times on rate-limit (429) errors with increasing delays.
    Returns ``None`` when the request fails so the caller can silently skip.
    """
    headers = {
        "Authorization": f"Bearer {config.openrouter_api_key}",
        "Content-Type": "application/json",
    }
    payload: dict[str, Any] = {
        "model": config.openrouter_model,
        "messages": [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_prompt},
        ],
        "max_tokens": config.max_tokens,
        "temperature": config.temperature,
    }

    for attempt in range(_MAX_RETRIES):
        try:
            async with aiohttp.ClientSession() as session:
                async with session.post(
                    config.openrouter_base_url,
                    json=payload,
                    headers=headers,
                    timeout=aiohttp.ClientTimeout(total=timeout),
                ) as resp:
                    if resp.status == 429:
                        delay = _RETRY_DELAYS[attempt]
                        logger.warning(
                            "OpenRouter rate-limited (429), retry %d/%d in %ds",
                            attempt + 1,
                            _MAX_RETRIES,
                            delay,
                        )
                        await asyncio.sleep(delay)
                        continue

                    if resp.status != 200:
                        body = await resp.text()
                        logger.error(
                            "OpenRouter API error %d: %s",
                            resp.status,
                            body[:500],
                        )
                        return None

                    data = await resp.json()
                    return data["choices"][0]["message"]["content"]

        except aiohttp.ClientError as exc:
            logger.error("OpenRouter network error: %s", exc)
            return None
        except (KeyError, IndexError) as exc:
            logger.error("Unexpected OpenRouter response structure: %s", exc)
            return None
        except Exception:
            logger.exception("Unhandled error while calling OpenRouter")
            return None

    logger.error("OpenRouter: all %d retries exhausted", _MAX_RETRIES)
    return None
