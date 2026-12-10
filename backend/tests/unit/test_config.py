"""Settings: defaults, environment resolution and startup validation."""

from __future__ import annotations

import pytest
from pydantic import ValidationError

from backend.core.config import RESOURCE_TYPES, Settings
from backend.tests.conftest import make_settings, required_settings


def test_defaults_match_the_specification() -> None:
    settings = make_settings(LLM_ADAPTER="opencode", OPENCODE_API_TOKEN="token")

    assert settings.APP_ENV == "dev"
    assert settings.APP_NAME == "observability-accelerator"
    assert settings.API_PORT == 8000
    assert settings.API_PREFIX == "/api/v1"
    assert settings.JWT_ALGORITHM == "HS256"
    assert settings.JWT_ACCESS_TOKEN_TTL_MINUTES == 15
    assert settings.JWT_REFRESH_TOKEN_TTL_DAYS == 7
    assert settings.REDIS_CACHE_URL == "redis://localhost:6380/0"
    assert settings.REDIS_BROKER_URL == "redis://localhost:6379/1"
    assert settings.REDIS_RESULTS_URL == "redis://localhost:6379/1"
    assert settings.KAFKA_BOOTSTRAP_SERVERS == "localhost:9092"
    assert settings.GRAFANA_PORT == 3001
    assert settings.PROMETHEUS_PORT == 9090
    assert settings.JAEGER_PORT == 16686
    assert settings.FLOCI_ENDPOINT == "http://localhost:4566"
    assert settings.FLOCI_PORT == 4566
    assert settings.LLM_MODEL == "deepseek-v4.1-flash-free"
    assert settings.LLM_BASE_URL == "https://opencode.ai/inference/openai/v1"
    assert settings.SLO_TRIAGE_MINUTES == 30
    assert settings.OUTBOX_MAX_ATTEMPTS == 10
    assert settings.PROVISIONING_TARGET == "floci"
    assert settings.PROVISIONING_AUTO_APPROVE is False
    assert settings.PROVISIONING_MONTHLY_COST_CAP == 500
    assert settings.PROVISIONING_MAX_CONCURRENT == 1
    assert settings.PROVISIONING_TERRAFORM_TIMEOUT_SECONDS == 1800
    assert settings.approved_modules == RESOURCE_TYPES
    assert frozenset({"vpc", "eks", "msk", "elasticache", "iam", "kms", "s3"}) == RESOURCE_TYPES


def test_llm_adapter_defaults_to_opencode() -> None:
    values = required_settings()
    values.pop("LLM_ADAPTER")

    settings = Settings(_env_file=None, **values, OPENCODE_API_TOKEN="token")

    assert settings.LLM_ADAPTER == "opencode"


def test_environment_variables_are_read(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("APP_NAME", "accelerator-from-env")
    monkeypatch.setenv("PROVISIONING_MONTHLY_COST_CAP", "42.5")

    settings = Settings(_env_file=None, **required_settings())

    assert settings.APP_NAME == "accelerator-from-env"
    assert settings.PROVISIONING_MONTHLY_COST_CAP == 42.5


def test_missing_required_secret_fails_fast() -> None:
    with pytest.raises(ValidationError, match="DATABASE_PASSWORD"):
        Settings(
            _env_file=None,
            **{k: v for k, v in required_settings().items() if k != "DATABASE_PASSWORD"},
        )


def test_opencode_adapter_refuses_to_start_without_a_token() -> None:
    with pytest.raises(ValidationError, match="OPENCODE_API_TOKEN"):
        make_settings(LLM_ADAPTER="opencode")


@pytest.mark.parametrize("adapter", ["fake", "disabled"])
def test_other_adapters_start_without_a_token(adapter: str) -> None:
    settings = make_settings(LLM_ADAPTER=adapter)

    assert settings.OPENCODE_API_TOKEN is None


def test_encryption_key_must_be_a_fernet_key() -> None:
    with pytest.raises(ValidationError, match="ENCRYPTION_KEY"):
        make_settings(ENCRYPTION_KEY="not-a-fernet-key")


def test_jwt_secret_must_be_long_enough() -> None:
    with pytest.raises(ValidationError, match="JWT_SECRET_KEY"):
        make_settings(JWT_SECRET_KEY="too-short")


def test_wildcard_cors_is_allowed_only_in_dev() -> None:
    dev = make_settings(CORS_ALLOWED_ORIGINS="*")
    with pytest.raises(ValidationError, match="CORS_ALLOWED_ORIGINS"):
        make_settings(APP_ENV="prod", CORS_ALLOWED_ORIGINS="*")

    assert dev.cors_origins == ["*"]


def test_cors_origins_are_split_on_commas_and_trimmed() -> None:
    settings = make_settings(
        CORS_ALLOWED_ORIGINS="http://localhost:3000, https://ops.example.com ,"
    )

    assert settings.cors_origins == ["http://localhost:3000", "https://ops.example.com"]


def test_approved_modules_must_be_known_resource_types() -> None:
    with pytest.raises(ValidationError, match="PROVISIONING_APPROVED_MODULES"):
        make_settings(PROVISIONING_APPROVED_MODULES="vpc,rds")


def test_database_url_is_built_from_parts_and_hides_the_password() -> None:
    settings = make_settings(
        DATABASE_HOST="db.internal",
        DATABASE_PORT=6543,
        DATABASE_USER="accel",
        DATABASE_PASSWORD="s3cret-password",
        DATABASE_NAME="obs",
    )

    url = settings.database_url

    assert url.drivername == "postgresql+psycopg"
    assert url.host == "db.internal"
    assert url.port == 6543
    assert url.database == "obs"
    assert url.password == "s3cret-password"
    assert "s3cret-password" not in str(url)


def test_floci_console_url_points_at_the_built_in_console() -> None:
    settings = make_settings(FLOCI_ENDPOINT="http://localhost:4566/")

    assert settings.floci_console_url == "http://localhost:4566/_floci/ui"
