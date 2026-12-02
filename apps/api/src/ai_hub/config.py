"""Configuração da aplicação.

Credenciais são lidas do ambiente e nunca persistidas no banco (ADR-0007).
As URLs de conexão são montadas a partir das partes, para que a senha exista
em um único lugar.
"""

from functools import lru_cache
from typing import Literal

from pydantic import Field, SecretStr, computed_field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env", env_file_encoding="utf-8", extra="ignore", case_sensitive=False
    )

    # ─── Aplicação ──────────────────────────────────────────────────────────
    app_env: Literal["development", "staging", "production"] = "development"
    app_name: str = "AI Hub"
    app_secret_key: SecretStr = SecretStr("dev-only-nao-use-em-producao")
    app_base_url: str = "http://localhost:3000"
    api_base_url: str = "http://localhost:8000"
    log_level: str = "INFO"

    # ─── Postgres ───────────────────────────────────────────────────────────
    postgres_host: str = "localhost"
    postgres_port: int = 5432
    postgres_user: str = "ai_hub"
    postgres_password: SecretStr = SecretStr("")
    postgres_db: str = "ai_hub"
    db_pool_size: int = 10
    db_max_overflow: int = 5

    # ─── Redis ──────────────────────────────────────────────────────────────
    redis_host: str = "localhost"
    redis_port: int = 6379
    redis_password: SecretStr = SecretStr("")
    redis_db: int = 0

    # ─── Weaviate ───────────────────────────────────────────────────────────
    weaviate_host: str = "localhost"
    weaviate_http_port: int = 8088
    weaviate_grpc_port: int = 50051
    weaviate_api_key: SecretStr = SecretStr("")

    # ─── Armazenamento de arquivos brutos (ADR-0023) ────────────────────────
    storage_backend: Literal["local", "s3"] = "local"
    storage_local_path: str = "/var/lib/ai-hub/objects"

    # ─── Tetos padrão do workspace (ADR-0009: sem "ilimitado") ──────────────
    default_max_iterations: int = Field(default=8, ge=1, le=100)
    default_timeout_s: int = Field(default=60, ge=1, le=3600)
    default_max_cost_usd: float = Field(default=0.50, gt=0)

    # ─── Scheduler ──────────────────────────────────────────────────────────
    scheduler_poll_interval_s: int = Field(default=10, ge=1)
    scheduler_lock_key: int = 827_364_501

    @computed_field  # type: ignore[prop-decorator]
    @property
    def database_url(self) -> str:
        pwd = self.postgres_password.get_secret_value()
        return (
            f"postgresql+asyncpg://{self.postgres_user}:{pwd}"
            f"@{self.postgres_host}:{self.postgres_port}/{self.postgres_db}"
        )

    @computed_field  # type: ignore[prop-decorator]
    @property
    def alembic_url(self) -> str:
        """Alembic roda síncrono; usa o mesmo banco com driver psycopg/asyncpg."""
        return self.database_url

    @computed_field  # type: ignore[prop-decorator]
    @property
    def redis_url(self) -> str:
        pwd = self.redis_password.get_secret_value()
        auth = f":{pwd}@" if pwd else ""
        return f"redis://{auth}{self.redis_host}:{self.redis_port}/{self.redis_db}"

    @computed_field  # type: ignore[prop-decorator]
    @property
    def weaviate_url(self) -> str:
        return f"http://{self.weaviate_host}:{self.weaviate_http_port}"

    @property
    def is_production(self) -> bool:
        return self.app_env == "production"


@lru_cache
def get_settings() -> Settings:
    return Settings()
