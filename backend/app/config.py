"""Settings, read from environment variables or the .env file at the project root."""

from functools import lru_cache
from pathlib import Path

from pydantic import SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict

ENV_FILE = Path(__file__).resolve().parents[2] / ".env"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=ENV_FILE, extra="ignore", env_ignore_empty=True)

    gemini_api_key: SecretStr = SecretStr("")
    groq_api_key: SecretStr = SecretStr("")
    database_url: SecretStr = SecretStr("")
    cron_secret: SecretStr = SecretStr("")
    visitor_hash_salt: SecretStr = SecretStr("")

    embedding_model: str = "gemini-embedding-2"
    embedding_dimensions: int = 768
    gemini_model: str = "gemini-3.5-flash-lite"
    groq_model: str = "openai/gpt-oss-120b"

    # Gemini's free plan gave 500 requests a day when checked on 27 Dec 2026, and a question
    # uses two. 200 questions leave room for retries.
    daily_cap: int = 200
    visitor_daily_cap: int = 25
    request_seconds: float = 75


@lru_cache
def get_settings() -> Settings:
    return Settings()
