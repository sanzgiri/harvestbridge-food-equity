"""Configuration settings for HarvestBridge AI."""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path
from pydantic_settings import BaseSettings, SettingsConfigDict


PROJECT_ROOT = Path(__file__).resolve().parents[2]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=str(PROJECT_ROOT / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    # Gemini / ADK
    google_api_key: str = ""
    google_genai_use_vertexai: bool = False
    google_cloud_project: str = ""
    google_cloud_location: str = "us-central1"
    gemini_model: str = "gemini-3.5-flash-lite"

    # Data backend ("auto", "bigquery", "local")
    data_backend: str = "auto"
    bigquery_project: str = ""
    bigquery_dataset: str = "food_equity"
    local_db_path: str = "data/food_equity.db"

    # Server
    host: str = "0.0.0.0"
    port: int = 8080

    @property
    def resolved_local_db_path(self) -> Path:
        p = Path(self.local_db_path)
        if not p.is_absolute():
            p = PROJECT_ROOT / p
        return p

    @property
    def effective_bq_project(self) -> str:
        return self.bigquery_project or self.google_cloud_project

    @property
    def llm_configured(self) -> bool:
        if self.google_genai_use_vertexai and self.google_cloud_project:
            return True
        key = self.google_api_key.strip()
        return bool(key) and key != "your-gemini-api-key-here"


@lru_cache
def get_settings() -> Settings:
    return Settings()
