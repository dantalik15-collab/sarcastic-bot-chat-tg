"""Application configuration loaded from environment variables."""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path

from dotenv import load_dotenv

# Load .env from project root (if exists)
_env_path = Path(__file__).resolve().parent / ".env"
load_dotenv(_env_path)


def _require_env(key: str) -> str:
    """Return an env-var value or raise with a clear message."""
    value = os.getenv(key)
    if not value:
        raise RuntimeError(f"Missing required environment variable: {key}")
    return value


@dataclass(frozen=True, slots=True)
class Config:
    """Immutable application settings."""

    # Telegram
    bot_token: str = field(default_factory=lambda: _require_env("BOT_TOKEN"))

    # OpenRouter
    openrouter_api_key: str = field(
        default_factory=lambda: _require_env("OPENROUTER_API_KEY")
    )
    openrouter_model: str = field(
        default_factory=lambda: os.getenv(
            "OPENROUTER_MODEL", "meta-llama/llama-3.3-70b-instruct:free"
        )
    )
    openrouter_base_url: str = field(
        default_factory=lambda: os.getenv(
            "OPENROUTER_BASE_URL", "https://openrouter.ai/api/v1/chat/completions"
        )
    )
    max_tokens: int = field(default_factory=lambda: int(os.getenv("MAX_TOKENS", "256")))
    temperature: float = field(
        default_factory=lambda: float(os.getenv("TEMPERATURE", "0.9"))
    )

    # PostgreSQL (separate fields)
    db_user: str = field(default_factory=lambda: os.getenv("DB_USER", "postgres"))
    db_pass: str = field(default_factory=lambda: os.getenv("DB_PASS", "postgres"))
    db_host: str = field(default_factory=lambda: os.getenv("DB_HOST", "localhost"))
    db_port: int = field(default_factory=lambda: int(os.getenv("DB_PORT", "5432")))
    db_name: str = field(default_factory=lambda: os.getenv("DB_NAME", "sarcastic_bot"))

    # Bot behaviour
    messages_before_reply: int = field(
        default_factory=lambda: int(os.getenv("MESSAGES_BEFORE_REPLY", "3"))
    )
    silence_timeout_seconds: int = field(
        default_factory=lambda: int(os.getenv("SILENCE_TIMEOUT_SECONDS", "300"))
    )
    silence_check_interval_seconds: int = field(
        default_factory=lambda: int(os.getenv("SILENCE_CHECK_INTERVAL", "60"))
    )
    max_messages_per_chat: int = field(
        default_factory=lambda: int(os.getenv("MAX_MESSAGES_PER_CHAT", "100"))
    )

    @property
    def database_url(self) -> str:
        """Build a PostgreSQL DSN from individual fields."""
        return (
            f"postgresql://{self.db_user}:{self.db_pass}"
            f"@{self.db_host}:{self.db_port}/{self.db_name}"
        )


config = Config()
