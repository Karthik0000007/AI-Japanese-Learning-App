"""
config.py — Application settings loaded from .env via Pydantic BaseSettings.
All downstream modules import `settings` directly; never read os.environ manually.
"""
from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",  # an old .env with removed keys (e.g. PIPER_BINARY) still loads
    )

    # Database
    database_url: str = "postgresql+asyncpg://postgres:postgres@localhost:5432/jlpt_trainer"

    # Ollama
    ollama_base_url: str = "http://localhost:11434"
    ollama_model: str = "qwen2.5:3b"  # CPU-friendly; qwen2.5:7b is better if you have ~8 GB free RAM

    # Whisper STT
    whisper_model: str = "base"
    whisper_device: str = "cpu"

    # SRS defaults
    new_cards_per_day: int = 20

    # The learner's time zone: decides when "today" starts for due cards, the
    # daily new-card limit and the streak. IANA name, e.g. Asia/Tokyo.
    app_timezone: str = "Asia/Tokyo"

    # App
    app_host: str = "127.0.0.1"
    app_port: int = 8000
    log_level: str = "INFO"


@lru_cache
def get_settings() -> Settings:
    return Settings()


# Module-level singleton used by routers and core modules
settings: Settings = get_settings()
