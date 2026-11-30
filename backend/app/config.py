from functools import lru_cache

from pydantic import SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    database_url: str = "postgresql+asyncpg://incidentlens:incidentlens@db:5432/incidentlens"
    webhook_token: str = "change-me-in-production"
    # Development-only credential maps.  Workspace identity is derived from the
    # credential, never accepted from a request header or JSON payload.
    dev_workspace_tokens: str = "dev-owner-token:demo,dev-secondary-token:secondary"
    webhook_workspace_tokens: str = "change-me-in-production:demo"
    investigation_poll_seconds: float = 1.0
    max_investigation_seconds: int = 60
    max_tool_calls: int = 8
    prometheus_url: str = ""
    prometheus_allowed_cidrs: str = ""
    loki_url: str = ""
    loki_allowed_cidrs: str = ""
    grafana_url: str = ""
    grafana_public_url: str = ""
    grafana_allowed_cidrs: str = ""
    grafana_api_key: SecretStr = SecretStr("")
    grafana_workspace_dashboards: str = ""
    grafana_variable_labels: str = ""
    ollama_url: str = ""
    ollama_allowed_cidrs: str = ""
    embedding_model: str = "nomic-embed-text"
    embedding_version: str = "nomic-embed-text-v1.5"
    embedding_dimensions: int = 768
    max_knowledge_bytes: int = 1_000_000
    decision_provider_mode: str = "deterministic"
    decision_model: str = ""
    decision_endpoint_url: str = ""
    decision_api_key: SecretStr = SecretStr("")
    decision_allowed_cidrs: str = ""
    decision_timeout_seconds: float = 20.0
    decision_max_retries: int = 1
    decision_max_response_bytes: int = 256_000
    decision_max_context_bytes: int = 48_000
    decision_max_tokens: int = 1200
    decision_max_tool_rounds: int = 3
    chat_timeout_seconds: float = 45.0
    chat_max_active_workspace: int = 8
    chat_max_turns_per_investigation: int = 50
    chat_max_output_bytes: int = 16_000
    chat_provider_mode: str = "deterministic"
    chat_deterministic_chunk_delay_seconds: float = 0.2

    @staticmethod
    def cidr_list(value: str) -> tuple[str, ...]:
        return tuple(item.strip() for item in value.split(",") if item.strip())

    @staticmethod
    def token_map(value: str) -> dict[str, str]:
        pairs = (part.strip().split(":", 1) for part in value.split(",") if part.strip())
        return {token: workspace for token, workspace in pairs if token and workspace}


@lru_cache
def get_settings() -> Settings:
    return Settings()
