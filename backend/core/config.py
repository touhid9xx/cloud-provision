"""Twelve-factor configuration for the backend.

Every environment variable the backend reads is declared in this module, and
only here, before anything uses it. Resolution order, highest priority first:
explicit keyword argument, real environment variable, then the repo-root
``.env`` file.

Validation is deliberately strict. A missing secret or an unusable key stops
the process at startup instead of failing on first use.
"""

from __future__ import annotations

from pathlib import Path
from typing import Literal, Self
from uuid import UUID

from cryptography.fernet import Fernet
from pydantic import Field, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict
from sqlalchemy.engine import URL

REPO_ROOT = Path(__file__).resolve().parents[2]

#: Resource types the self-service provisioning portal may ever create.
RESOURCE_TYPES: frozenset[str] = frozenset({"vpc", "eks", "msk", "elasticache", "iam", "kms", "s3"})


class Settings(BaseSettings):
    """All backend configuration. Field names are the exact environment variable names."""

    model_config = SettingsConfigDict(
        env_file=REPO_ROOT / ".env",
        env_file_encoding="utf-8",
        case_sensitive=True,
        extra="ignore",
    )

    # APP_*
    APP_ENV: Literal["dev", "test", "staging", "prod"] = "dev"
    APP_NAME: str = "observability-accelerator"
    APP_VERSION: str = "0.1.0"
    APP_LOG_LEVEL: Literal["DEBUG", "INFO", "WARNING", "ERROR"] = "INFO"

    # API_*
    API_HOST: str = "127.0.0.1"
    API_PORT: int = Field(default=8000, ge=1, le=65535)
    API_PREFIX: str = "/api/v1"

    # JWT_*
    JWT_SECRET_KEY: str = Field(min_length=32)
    JWT_ALGORITHM: Literal["HS256"] = "HS256"
    JWT_ACCESS_TOKEN_TTL_MINUTES: int = Field(default=15, ge=1)
    JWT_REFRESH_TOKEN_TTL_DAYS: int = Field(default=7, ge=1)

    # DATABASE_*
    DATABASE_HOST: str = "localhost"
    DATABASE_PORT: int = Field(default=5432, ge=1, le=65535)
    DATABASE_USER: str = "accelerator"
    DATABASE_PASSWORD: str = Field(min_length=1)
    DATABASE_NAME: str = "accelerator"
    DATABASE_POOL_SIZE: int = Field(default=5, ge=1)
    DATABASE_MAX_OVERFLOW: int = Field(default=10, ge=0)

    # REDIS_*: broker/results are one instance, the cache is a separate one.
    REDIS_BROKER_URL: str = "redis://localhost:6379/1"
    REDIS_RESULTS_URL: str = "redis://localhost:6379/1"
    REDIS_CACHE_URL: str = "redis://localhost:6380/0"

    # KAFKA_*
    KAFKA_BOOTSTRAP_SERVERS: str = "localhost:9092"
    KAFKA_EVENTS_TOPIC: str = "security.events.raw"
    KAFKA_CONSUMER_GROUP_ID: str = "cloud-provision-ingestion"
    KAFKA_RECEIVED_TOPIC: str = "security.events.received"
    KAFKA_ENRICHMENT_GROUP_ID: str = "cloud-provision-enrichment"

    # CELERY_*
    CELERY_RESULT_EXPIRY_SECONDS: int = Field(default=3600, ge=1)

    # PROMETHEUS_*
    PROMETHEUS_PORT: int = Field(default=9090, ge=1, le=65535)
    PROMETHEUS_SCRAPE_INTERVAL: str = "15s"

    # OTEL_*
    OTEL_EXPORTER_OTLP_ENDPOINT: str = "http://localhost:4318"
    OTEL_SERVICE_NAME: str = "observability-accelerator"
    OTEL_TRACING_ENABLED: bool = False

    # CORS_*: comma-separated list of origins.
    CORS_ALLOWED_ORIGINS: str = "http://localhost:3000"
    CORS_ALLOW_CREDENTIALS: bool = True

    # Encryption at rest for PII columns (Fernet key).
    ENCRYPTION_KEY: str = Field(min_length=1)

    # TENANT_*
    TENANT_DEFAULT_ID: UUID = UUID("00000000-0000-0000-0000-000000000001")

    # RATE_LIMIT_*
    RATE_LIMIT_LOGIN: str = "5/minute"
    RATE_LIMIT_INGEST: str = "100/minute"
    RATE_LIMIT_WEBHOOK: str = "100/minute"
    RATE_LIMIT_PROVISIONING: str = "5/minute"

    # SLO_*
    SLO_TRIAGE_MINUTES: int = Field(default=30, ge=1)
    SLO_BURN_RATE_CRITICAL_THRESHOLD: float = Field(default=14.4, gt=0)

    # ALERT_*
    ALERT_WEBHOOK_URL: str | None = None
    ALERT_SMTP_HOST: str = "localhost"
    ALERT_SMTP_PORT: int = Field(default=8025, ge=1, le=65535)
    ALERT_SMTP_FROM: str = "alerts@accelerator.local"
    ALERT_SMTP_TO: str = "oncall@accelerator.local"

    # Retention: events 1 year, audit 2 years, both configurable.
    RETENTION_EVENTS_DAYS: int = Field(default=365, ge=1)
    RETENTION_AUDIT_DAYS: int = Field(default=730, ge=1)

    # Providers and cloud.
    SECRETS_PROVIDER: Literal["env"] = "env"
    TERRAFORM_ENV: Literal["dev", "staging", "prod"] = "dev"
    CLOUD_PROVIDER: Literal["aws"] = "aws"

    # OUTBOX_*
    OUTBOX_MAX_ATTEMPTS: int = Field(default=10, ge=1)
    OUTBOX_RELAY_INTERVAL_SECONDS: float = Field(default=2.0, gt=0)
    OUTBOX_BATCH_SIZE: int = Field(default=100, ge=1)
    OUTBOX_DLQ_TOPIC: str = "outbox.dlq"

    # Floci, the local AWS emulator.
    FLOCI_ENDPOINT: str = "http://localhost:4566"
    FLOCI_PORT: int = Field(default=4566, ge=1, le=65535)

    # Advisory LLM (OpenCode, OpenAI-compatible endpoint).
    OPENCODE_API_TOKEN: str | None = None
    LLM_MODEL: str = "deepseek-v4.1-flash-free"
    LLM_BASE_URL: str = "https://opencode.ai/inference/openai/v1"
    LLM_ADAPTER: Literal["opencode", "fake", "disabled"] = "opencode"

    # Observability UI host ports. Grafana is 3001 because Next.js owns 3000.
    GRAFANA_ADMIN_PASSWORD: str = Field(min_length=1)
    GRAFANA_PORT: int = Field(default=3001, ge=1, le=65535)
    JAEGER_PORT: int = Field(default=16686, ge=1, le=65535)

    # PROVISIONING_*
    PROVISIONING_TARGET: Literal["floci", "aws"] = "floci"
    PROVISIONING_AUTO_APPROVE: bool = False
    PROVISIONING_MONTHLY_COST_CAP: float = Field(default=500.0, gt=0)
    PROVISIONING_MAX_CONCURRENT: int = Field(default=1, ge=1)
    PROVISIONING_TERRAFORM_TIMEOUT_SECONDS: int = Field(default=1800, ge=1)
    PROVISIONING_APPROVED_MODULES: str = "vpc,eks,msk,elasticache,iam,kms,s3"
    TERRAFORM_BINARY: str = "terraform"

    INFRACOST_API_KEY: str | None = None

    @model_validator(mode="after")
    def _llm_adapter_opencode_requires_token(self) -> Self:
        if self.LLM_ADAPTER == "opencode" and not self.OPENCODE_API_TOKEN:
            raise ValueError(
                "OPENCODE_API_TOKEN is required when LLM_ADAPTER=opencode "
                "(or set LLM_ADAPTER=fake or LLM_ADAPTER=disabled to start without it)"
            )
        return self

    @model_validator(mode="after")
    def _encryption_key_must_be_a_fernet_key(self) -> Self:
        try:
            Fernet(self.ENCRYPTION_KEY.encode("ascii"))
        except (UnicodeEncodeError, ValueError) as exc:
            raise ValueError(
                "ENCRYPTION_KEY must be a url-safe base64 Fernet key "
                "(generate one with cryptography.fernet.Fernet.generate_key())"
            ) from exc
        return self

    @model_validator(mode="after")
    def _cors_must_not_be_wildcard_outside_dev(self) -> Self:
        if self.APP_ENV != "dev" and "*" in self.cors_origins:
            raise ValueError('CORS_ALLOWED_ORIGINS may not contain "*" outside APP_ENV=dev')
        return self

    @model_validator(mode="after")
    def _approved_modules_must_be_known_resource_types(self) -> Self:
        unknown = self.approved_modules - RESOURCE_TYPES
        if unknown:
            raise ValueError(
                f"PROVISIONING_APPROVED_MODULES contains unknown resource types: {sorted(unknown)}; "
                f"allowed: {sorted(RESOURCE_TYPES)}"
            )
        return self

    @property
    def database_url(self) -> URL:
        """SQLAlchemy URL built from the DATABASE_* parts. str() masks the password."""
        return URL.create(
            "postgresql+psycopg",
            username=self.DATABASE_USER,
            password=self.DATABASE_PASSWORD,
            host=self.DATABASE_HOST,
            port=self.DATABASE_PORT,
            database=self.DATABASE_NAME,
        )

    @property
    def cors_origins(self) -> list[str]:
        return [origin.strip() for origin in self.CORS_ALLOWED_ORIGINS.split(",") if origin.strip()]

    @property
    def approved_modules(self) -> frozenset[str]:
        return frozenset(
            module.strip()
            for module in self.PROVISIONING_APPROVED_MODULES.split(",")
            if module.strip()
        )

    @property
    def floci_console_url(self) -> str:
        """Floci's built-in web console. First visit starts a console sidecar container."""
        return f"{self.FLOCI_ENDPOINT.rstrip('/')}/_floci/ui"
