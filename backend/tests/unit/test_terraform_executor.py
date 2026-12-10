"""TerraformExecutor rendering and guard rails (no binary execution needed)."""

from __future__ import annotations

from uuid import UUID

import pytest

from backend.domain.exceptions import TerraformExecutionError
from backend.domain.provisioning import ProvisioningRequest
from backend.infrastructure.provisioning.terraform_executor import (
    TerraformExecutor,
    render_s3_module,
)

TENANT_USER = UUID("00000000-0000-0000-0000-000000000001")


def make_request(**overrides: object) -> ProvisioningRequest:
    fields: dict[str, object] = {
        "requester_id": TENANT_USER,
        "resource_type": "s3",
        "region": "us-east-1",
        "name": "team-sandbox-bucket",
        "config": {},
        "estimated_monthly_cost_cents": 100,
    }
    fields.update(overrides)
    return ProvisioningRequest.create(**fields)  # type: ignore[arg-type]


def test_render_targets_the_bucket_and_floci_endpoints() -> None:
    rendered = render_s3_module(make_request(), floci_endpoint="http://127.0.0.1:4566")

    assert 'bucket = "team-sandbox-bucket"' in rendered
    assert 'region                      = "us-east-1"' in rendered
    assert 's3  = "http://127.0.0.1:4566"' in rendered
    assert "aws_s3_bucket" in rendered


def test_render_honours_a_config_bucket_override() -> None:
    rendered = render_s3_module(
        make_request(config={"bucket": "custom-name-1"}), floci_endpoint="http://127.0.0.1:4566"
    )

    assert 'bucket = "custom-name-1"' in rendered


async def test_an_unsupported_type_fails_before_any_binary_runs() -> None:
    executor = TerraformExecutor(binary="/nonexistent/terraform-xyz")

    with pytest.raises(TerraformExecutionError, match="No Terraform module"):
        await executor.apply(make_request(resource_type="eks", name="team-cluster"))


async def test_a_missing_binary_is_a_clear_error() -> None:
    executor = TerraformExecutor(binary="/nonexistent/terraform-xyz")

    with pytest.raises(TerraformExecutionError, match="not found on PATH"):
        await executor.plan(make_request())
