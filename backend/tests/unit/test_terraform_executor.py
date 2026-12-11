"""TerraformExecutor rendering, module resolution, and guard rails."""

from __future__ import annotations

from pathlib import Path
from uuid import UUID

import pytest

from backend.domain.exceptions import TerraformExecutionError
from backend.domain.provisioning import ProvisioningRequest
from backend.infrastructure.provisioning.terraform_executor import (
    TerraformExecutor,
    render_root_module,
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


def test_render_wires_provider_and_module() -> None:
    rendered = render_root_module(make_request(), floci_endpoint="http://127.0.0.1:4566")

    assert 'source = "./module"' in rendered
    assert 'region                      = "us-east-1"' in rendered
    assert 's3  = "http://127.0.0.1:4566"' in rendered
    # Path-style addressing: with a hostname endpoint (in-container Floci)
    # the SDK would otherwise build <bucket>.<host> virtual-host URLs that
    # do not resolve (verified live in the DOCKER-D prod smoke).
    assert "s3_use_path_style           = true" in rendered
    assert "name   = var.name" in rendered


async def test_a_missing_module_dir_fails_before_any_binary_runs(tmp_path: Path) -> None:
    executor = TerraformExecutor(binary="/nonexistent/terraform-xyz", modules_root=tmp_path)

    with pytest.raises(TerraformExecutionError, match="No Terraform module"):
        await executor.apply(make_request())


async def test_a_missing_binary_is_a_clear_error_with_a_real_module() -> None:
    executor = TerraformExecutor(binary="/nonexistent/terraform-xyz")

    with pytest.raises(TerraformExecutionError, match="not found on PATH"):
        await executor.plan(make_request())


def test_the_library_has_a_module_per_approved_type() -> None:
    executor = TerraformExecutor()
    for resource_type in ("s3", "vpc", "iam", "kms", "eks", "msk", "elasticache"):
        request = make_request(resource_type=resource_type, name=f"probe-{resource_type}")
        # _module_dir is the executor's guard: every approved type resolves.
        assert executor._module_dir(request).exists()
