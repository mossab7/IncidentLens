from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    database_url: str = "postgresql+asyncpg://incidentlens:incidentlens@db:5432/incidentlens"
    webhook_token: str = "change-me-in-production"
    dev_owner_token: str = "dev-owner-token"
    workspace_slug: str = "demo"
    investigation_poll_seconds: float = 1.0
    max_investigation_seconds: int = 60
    max_tool_calls: int = 8


@lru_cache
def get_settings() -> Settings:
    return Settings()
