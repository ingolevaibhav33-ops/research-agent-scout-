from functools import lru_cache

from pydantic import Field, SecretStr, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    database_url: str = "postgresql+psycopg://scout:scout@localhost:5432/mivra_scout"
    llm_base_url: str = "https://api.openai.com/v1"
    llm_api_key: SecretStr = SecretStr("")
    llm_model: str = "gpt-4o-mini"
    tavily_api_key: SecretStr = SecretStr("")
    research_topic: str = ""
    research_interval_hours: int = Field(default=24, ge=1, le=720)
    max_search_queries: int = Field(default=5, ge=1, le=12)
    max_sources_per_run: int = Field(default=10, ge=1, le=30)
    max_run_seconds: int = Field(default=240, ge=30, le=1800)
    log_level: str = "INFO"
    worker_poll_seconds: float = Field(default=2, ge=0.2, le=60)

    @field_validator("llm_base_url")
    @classmethod
    def normalize_base_url(cls, value: str) -> str:
        return value.rstrip("/")


@lru_cache
def get_settings() -> Settings:
    return Settings()
