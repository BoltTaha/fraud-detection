from __future__ import annotations

from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import Field
from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    """Application configuration loaded from environment variables."""

    # General
    env: Literal["dev", "test", "prod"] = Field(default="dev")
    base_dir: Path = Field(default=Path(__file__).resolve().parents[1])

    # Database
    sqlite_path: Path = Field(default_factory=lambda: Path("data/fraud_state.db"))
    persistence_backend: Literal["sqlite", "memory"] = Field(default="sqlite")

    # Risk scoring weights
    w_ela: float = 0.4
    w_time_decay: float = 0.2
    w_duplicate_flag: float = 0.3
    w_amount_mismatch: float = 0.1

    # Time freshness window in minutes
    freshness_minutes: int = 5

    # Tamper CNN model path (optional)
    tamper_model_path: Path = Field(
        default_factory=lambda: Path("models/tamper_cnn.pt")
    )

    # Logging
    log_level: str = "INFO"

    # V1: set to False to skip image forensics (ELA, edge, noise, CNN) for speed.
    # Enable for V2 when tackling fake receipt generators. Env: FRAUD_ENABLE_FORENSICS.
    enable_forensics: bool = Field(default=False)

    class Config:
        env_prefix = "FRAUD_"
        env_file = ".env"
        case_sensitive = False


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return Settings()

