"""Application configuration (SQLite + ChromaDB + OpenAI/Gemini compatible)."""

from __future__ import annotations

import re
from functools import lru_cache
from pathlib import Path

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

PROJECT_ROOT = Path(__file__).resolve().parents[2]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    app_name: str = "FlowPilot RAG & HITL Assistant"
    app_version: str = "2.0.0"
    app_env: str = "development"
    log_level: str = "INFO"

    # SQLite persistence & optional Neon clone
    sqlite_db_path: str = "data/flowpilot.db"
    auto_init_db: bool = True
    neon_database_url: str | None = None

    # Auth
    jwt_secret: str = Field(min_length=32)
    jwt_algorithm: str = "HS256"
    access_token_expire_minutes: int = 12 * 60
    dev_header_auth: bool = False

    # LLM mode & providers (Gemini takes precedence when GEMINI_API_KEY is set)
    planner_mode: str = "auto"  # auto | rules | llm

    openai_api_key: str | None = None
    openai_base_url: str = "https://api.openai.com/v1"
    openai_model: str = "gpt-4o-mini"

    gemini_api_key: str | None = None
    gemini_base_url: str = "https://generativelanguage.googleapis.com/v1beta/openai"
    gemini_model: str = "gemini-3.5-flash-lite"

    embedding_mode: str = "auto"  # auto | hashing | gemini | openai
    gemini_embedding_model: str = "gemini-embedding-2"
    openai_embedding_model: str = "text-embedding-3-small"
    embedding_dimensions: int | None = None

    openai_timeout_seconds: float = 30.0

    # Human-in-the-loop expiry (1 day by default)
    approval_expiry_hours: int = 24
    it_team_default_email: str = "it-team@company.com"

    # Documents / RAG (ChromaDB)
    chroma_dir: str = "data/chroma"
    document_storage_dir: str = "data/documents"
    document_max_bytes: int = 10 * 1024 * 1024
    document_chunk_size: int = 900
    document_chunk_overlap: int = 150
    rag_top_k: int = 5

    @field_validator("planner_mode")
    @classmethod
    def _validate_planner_mode(cls, value: str) -> str:
        value = value.lower()
        if value not in {"auto", "rules", "llm"}:
            raise ValueError("PLANNER_MODE must be one of auto, rules or llm")
        return value

    @field_validator("embedding_mode")
    @classmethod
    def _validate_embedding_mode(cls, value: str) -> str:
        value = value.lower()
        if value not in {"auto", "hashing", "gemini", "openai"}:
            raise ValueError("EMBEDDING_MODE must be one of auto, hashing, gemini or openai")
        return value

    @field_validator("embedding_dimensions", mode="before")
    @classmethod
    def _validate_embedding_dimensions(cls, value: int | str | None) -> int | None:
        if value is None or value == "":
            return None
        parsed = int(value)
        if parsed <= 0:
            raise ValueError("EMBEDDING_DIMENSIONS must be positive")
        return parsed

    @field_validator("it_team_default_email")
    @classmethod
    def _validate_it_team_default_email(cls, value: str) -> str:
        cleaned = value.strip().lower()
        if not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", cleaned):
            raise ValueError("IT_TEAM_DEFAULT_EMAIL must be a valid email address")
        return cleaned

    @property
    def is_production(self) -> bool:
        return self.app_env.lower() in {"production", "prod"}

    @property
    def resolved_sqlite_path(self) -> Path:
        path = Path(self.sqlite_db_path).expanduser()
        return path if path.is_absolute() else PROJECT_ROOT / path

    @property
    def llm_api_key(self) -> str | None:
        return self.gemini_api_key or self.openai_api_key

    @property
    def llm_base_url(self) -> str:
        return self.gemini_base_url if self.gemini_api_key else self.openai_base_url

    @property
    def llm_model(self) -> str:
        return self.gemini_model if self.gemini_api_key else self.openai_model

    @property
    def use_llm(self) -> bool:
        if self.planner_mode == "rules":
            return False
        if self.planner_mode == "llm":
            return True
        return bool(self.llm_api_key)

    @property
    def embedding_provider(self) -> str:
        if self.embedding_mode in {"hashing", "gemini", "openai"}:
            return self.embedding_mode
        if self.planner_mode == "rules":
            return "hashing"
        if self.gemini_api_key:
            return "gemini"
        if self.openai_api_key:
            return "openai"
        return "hashing"

    @property
    def embedding_api_key(self) -> str | None:
        if self.embedding_provider == "gemini":
            return self.gemini_api_key
        if self.embedding_provider == "openai":
            return self.openai_api_key
        return None

    @property
    def embedding_base_url(self) -> str | None:
        if self.embedding_provider == "gemini":
            return self.gemini_base_url
        if self.embedding_provider == "openai":
            return self.openai_base_url
        return None

    @property
    def embedding_model(self) -> str:
        if self.embedding_provider == "gemini":
            return self.gemini_embedding_model
        if self.embedding_provider == "openai":
            return self.openai_embedding_model
        return "flowpilot_hashing"


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return Settings()  # type: ignore[call-arg]
