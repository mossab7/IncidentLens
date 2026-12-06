import re
from functools import lru_cache
from typing import Literal

from pydantic import SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    database_url: str = "postgresql+asyncpg://incidentlens:incidentlens@db:5432/incidentlens"
    security_mode: Literal["development", "production"] = "development"
    # Destructive demo reset behavior is opt-in and development-only.
    demo_mode: bool = False
    demo_workspace_slug: str = "demo"
    # The interactive local demo publishes its frontend on a per-run loopback
    # port. This exact origin is demo-only and never inferred from requests.
    demo_frontend_origin: str = ""
    # Production credentials are set independently of the development-only map.
    workspace_tokens: SecretStr = SecretStr("")
    # Development-only credential maps.  Workspace identity is derived from the
    # credential, never accepted from a request header or JSON payload.
    dev_workspace_tokens: SecretStr = SecretStr(
        "dev-owner-token:demo,dev-secondary-token:secondary"
    )
    workspace_role_tokens: SecretStr = SecretStr("")
    dev_workspace_role_tokens: SecretStr = SecretStr(
        "dev-viewer-token:demo:viewer,dev-responder-token:demo:responder,"
        "dev-other-viewer-token:secondary:viewer"
    )
    webhook_workspace_tokens: SecretStr = SecretStr("change-me-in-production:demo")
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
    def _secret_value(value: str | SecretStr) -> str:
        return value.get_secret_value() if isinstance(value, SecretStr) else value

    @classmethod
    def token_map(cls, value: str | SecretStr) -> dict[str, str]:
        result: dict[str, str] = {}
        for part in cls._secret_value(value).split(","):
            entry = part.strip()
            if not entry:
                continue
            if entry.count(":") != 1:
                raise ValueError("credential map is malformed")
            token, workspace = entry.split(":", 1)
            if (
                not token
                or not re.fullmatch(r"[a-z0-9]+(?:-[a-z0-9]+)*", workspace)
                or len(workspace) > 80
                or token in result
            ):
                raise ValueError("credential map is invalid")
            result[token] = workspace
        return result

    @staticmethod
    def _looks_like_low_entropy_hex(token: str) -> bool:
        if len(set(token)) < 12:
            return True

        longest_run = 1
        current_run = 1
        for previous, current in zip(token, token[1:], strict=False):
            current_run = current_run + 1 if current == previous else 1
            longest_run = max(longest_run, current_run)
        if longest_run >= 10:
            return True

        for period in range(1, 33):
            compared = len(token) - period
            matches = sum(
                token[index] == token[index - period] for index in range(period, len(token))
            )
            if matches * 10 >= compared * 9:
                return True

        steps = [
            (int(token[index + 1], 16) - int(token[index], 16)) % 16
            for index in range(len(token) - 1)
        ]
        return max(steps.count(step) for step in range(16)) >= 60

    @classmethod
    def _validated_token_map(cls, value: str | SecretStr) -> dict[str, str]:
        raw = cls._secret_value(value)
        if not raw:
            raise ValueError("production credential map must be configured")
        result: dict[str, str] = {}
        for part in raw.split(","):
            pair = part.strip()
            if pair.count(":") != 1:
                raise ValueError("production credential map is malformed")
            token, workspace = pair.split(":", 1)
            if (
                not re.fullmatch(r"[0-9a-f]{64}", token)
                or cls._looks_like_low_entropy_hex(token)
                or not re.fullmatch(r"[a-z0-9]+(?:-[a-z0-9]+)*", workspace)
                or len(workspace) > 80
                or token in result
            ):
                raise ValueError("production credential map is invalid")
            result[token] = workspace
        return result

    @classmethod
    def _role_token_map(
        cls, value: str | SecretStr, *, production: bool
    ) -> dict[str, tuple[str, str]]:
        raw = cls._secret_value(value)
        result: dict[str, tuple[str, str]] = {}
        if not raw.strip():
            return result
        for part in raw.split(","):
            entry = part.strip()
            if entry.count(":") != 2:
                raise ValueError("role credential map is malformed")
            token, workspace, role = entry.split(":", 2)
            valid_token = bool(token) and (
                not production
                or (
                    re.fullmatch(r"[0-9a-f]{64}", token) is not None
                    and not cls._looks_like_low_entropy_hex(token)
                )
            )
            if (
                not valid_token
                or not re.fullmatch(r"[a-z0-9]+(?:-[a-z0-9]+)*", workspace)
                or len(workspace) > 80
                or role not in {"viewer", "responder", "owner"}
                or token in result
            ):
                raise ValueError("role credential map is invalid")
            result[token] = (workspace, role)
        return result

    def validate_security_configuration(self) -> None:
        if self.demo_frontend_origin:
            match = re.fullmatch(
                r"http://127\.0\.0\.1:([1-9][0-9]{0,4})", self.demo_frontend_origin
            )
            port = int(match.group(1)) if match else 0
            if (
                self.security_mode != "development"
                or not self.demo_mode
                or match is None
                or port > 65535
                or str(port) != match.group(1)
            ):
                raise ValueError(
                    "demo frontend origin requires development demo mode and an exact "
                    "loopback origin"
                )
        if self.demo_mode and (
            not re.fullmatch(r"[a-z0-9]+(?:-[a-z0-9]+)*", self.demo_workspace_slug)
            or len(self.demo_workspace_slug) > 80
        ):
            raise ValueError("demo workspace slug is invalid")
        if self.security_mode == "development":
            user_tokens = self.token_map(self.dev_workspace_tokens)
            role_tokens = self._role_token_map(self.dev_workspace_role_tokens, production=False)
            webhook_tokens = self.token_map(self.webhook_workspace_tokens)
            if user_tokens.keys() & role_tokens.keys():
                raise ValueError("legacy and role-aware user credential maps must be distinct")
            if (user_tokens.keys() | role_tokens.keys()) & webhook_tokens.keys():
                raise ValueError("user and Alertmanager credential maps must be distinct")
            return
        if self.demo_mode:
            raise ValueError("demo mode must be disabled in production")
        if (
            self._secret_value(self.dev_workspace_tokens).strip()
            or self._secret_value(self.dev_workspace_role_tokens).strip()
        ):
            raise ValueError("development authentication must be disabled in production")
        user_tokens = self._validated_token_map(self.workspace_tokens)
        webhook_tokens = self._validated_token_map(self.webhook_workspace_tokens)
        role_tokens = self._role_token_map(self.workspace_role_tokens, production=True)
        if user_tokens.keys() & role_tokens.keys():
            raise ValueError("legacy and role-aware user credential maps must be distinct")
        if user_tokens.keys() & webhook_tokens.keys():
            raise ValueError("user and Alertmanager credential maps must be distinct")
        if role_tokens.keys() & webhook_tokens.keys():
            raise ValueError("user and Alertmanager credential maps must be distinct")

    def user_workspace_tokens(self) -> dict[str, str]:
        if self.security_mode == "production":
            return self._validated_token_map(self.workspace_tokens)
        return self.token_map(self.dev_workspace_tokens)

    def user_identity_tokens(self) -> dict[str, tuple[str, str]]:
        if self.security_mode == "production":
            identities = {
                token: (workspace, "owner")
                for token, workspace in self._validated_token_map(self.workspace_tokens).items()
            }
            role_tokens = self._role_token_map(self.workspace_role_tokens, production=True)
        else:
            identities = {
                token: (workspace, "owner")
                for token, workspace in self.token_map(self.dev_workspace_tokens).items()
            }
            role_tokens = self._role_token_map(self.dev_workspace_role_tokens, production=False)
        if identities.keys() & role_tokens.keys():
            raise ValueError("legacy and role-aware user credential maps must be distinct")
        identities.update(role_tokens)
        return identities

    def alertmanager_workspace_tokens(self) -> dict[str, str]:
        if self.security_mode == "production":
            return self._validated_token_map(self.webhook_workspace_tokens)
        return self.token_map(self.webhook_workspace_tokens)


def cors_allowed_origins(settings: Settings) -> list[str]:
    origins = ["http://localhost:5173", "http://localhost:15173", "http://frontend:5173"]
    if settings.demo_frontend_origin:
        settings.validate_security_configuration()
        origins.append(settings.demo_frontend_origin)
    return origins


@lru_cache
def get_settings() -> Settings:
    return Settings()
