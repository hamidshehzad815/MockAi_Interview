"""App settings, read from environment variables and the repo-root `.env` file."""

import sys
from enum import StrEnum
from functools import lru_cache
from pathlib import Path

from pydantic import SecretStr, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

# backend/app/core/config.py -> repo root is three folders up from this file's folder.
REPO_ROOT = Path(__file__).resolve().parents[3]


class LLMProviderName(StrEnum):
    GEMINI = "gemini"
    OPENAI_COMPATIBLE = "openai_compatible"  # Ollama, LM Studio, OpenAI and others


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        # A packaged desktop app uses the Settings screen, never a stray .env file.
        env_file=None if getattr(sys, "frozen", False) else REPO_ROOT / ".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    # Optional at startup: the app runs without a key and reports that it is missing.
    # SecretStr keeps the value out of repr(), str() and logs.
    llm_provider: LLMProviderName = LLMProviderName.GEMINI

    gemini_api_key: SecretStr | None = None
    gemini_model: str = "gemini-3.8-flash"

    # Any server with the OpenAI /chat/completions API. The default is a local Ollama.
    openai_base_url: str = "http://localhost:11434/v1"
    openai_api_key: SecretStr | None = None  # local servers don't need one
    openai_model: str = ""

    data_dir: Path = REPO_ROOT / "data"

    # 127.0.0.1 = reachable only from this computer, not from the local network.
    host: str = "127.0.0.1"
    port: int = 8000

    @field_validator("gemini_api_key", "openai_api_key", mode="before")
    @classmethod
    def _blank_key_is_none(cls, value: object) -> object:
        if isinstance(value, str) and not value.strip():
            return None
        return value

    @field_validator("data_dir", mode="after")
    @classmethod
    def _resolve_data_dir(cls, value: Path) -> Path:
        # Relative paths are relative to the repo root, not to wherever the server was started.
        return value if value.is_absolute() else (REPO_ROOT / value).resolve()

    @property
    def llm_configured(self) -> bool:
        if self.llm_provider is LLMProviderName.OPENAI_COMPATIBLE:
            return bool(self.openai_base_url.strip() and self.openai_model.strip())
        return self.gemini_api_key is not None

    @property
    def llm_model(self) -> str:
        if self.llm_provider is LLMProviderName.OPENAI_COMPATIBLE:
            return self.openai_model
        return self.gemini_model


@lru_cache
def get_settings() -> Settings:
    return Settings()
