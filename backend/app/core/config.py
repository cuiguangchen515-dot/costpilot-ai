"""Application configuration via environment variables (pydantic-settings)."""
from __future__ import annotations

from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_prefix="COSTPILOT_",
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_name: str = "CostPilot AI"
    version: str = "0.1.0"
    debug: bool = False
    log_level: str = "INFO"

    # Where project JSON files and the SQLite index live.
    # Tests override this to a temp directory.
    data_dir: Path = Path("data")

    # CORS — the Vite dev server origin.
    cors_origins: list[str] = [
        "http://localhost:5173",
        "http://127.0.0.1:5173",
    ]

    # EasyEDA bridge (local HTTP). The bridge is optional at this stage; the
    # adapter degrades gracefully when it is unreachable.
    easyeda_bridge_url: str = "http://127.0.0.1:49620"
    easyeda_bridge_timeout_s: float = 28.0


@lru_cache
def get_settings() -> Settings:
    return Settings()
