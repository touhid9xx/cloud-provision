"""Terraform executor: renders a module per request and runs the binary.

B8 scope is deliberately narrow: the ``s3`` module (one ``aws_s3_bucket``)
against the Floci emulator. Every other approved type fails with a clear
``TerraformExecutionError`` naming stage B11, where the module library lands.
Each run gets a fresh temporary workdir (stateless init/plan/apply); remote
state is a B11 concern. The executor never sees the database - the use case
owns status transitions and auditing around these calls.
"""

from __future__ import annotations

import asyncio
import functools
import os
import re
import shutil
import subprocess  # nosec B404
import tempfile
from pathlib import Path

from backend.domain.exceptions import TerraformExecutionError
from backend.domain.provisioning import ProvisioningRequest

_BUCKET_PATTERN = re.compile(r"^[a-z0-9][a-z0-9.-]{1,61}$")
_OUTPUT_TAIL = 3000


def render_s3_module(request: ProvisioningRequest, *, floci_endpoint: str) -> str:
    """The main.tf for an s3 request: one bucket, Floci endpoints, dummy creds."""
    bucket_value = request.config.get("bucket")
    bucket = (
        bucket_value
        if isinstance(bucket_value, str) and _BUCKET_PATTERN.fullmatch(bucket_value)
        else request.name
    )
    endpoint = floci_endpoint.rstrip("/")
    return f"""terraform {{
  required_version = ">= 1.9"
  required_providers {{
    aws = {{
      source  = "hashicorp/aws"
      version = ">= 5.0, < 6.0"
    }}
  }}
}}

provider "aws" {{
  region                      = "{request.region}"
  access_key                  = "test"
  secret_key                  = "test"
  skip_credentials_validation = true
  skip_metadata_api_check     = true
  skip_requesting_account_id  = true
  endpoints {{
    s3  = "{endpoint}"
    sts = "{endpoint}"
  }}
}}

resource "aws_s3_bucket" "this" {{
  bucket = "{bucket}"
  tags = {{
    Name       = "{request.name}"
    ManagedBy  = "cloud-provision"
    RequestId  = "{request.id}"
  }}
}}
"""


class TerraformExecutor:
    """``TerraformExecutorPort`` over the local terraform binary."""

    def __init__(
        self,
        *,
        binary: str = "terraform",
        floci_endpoint: str = "http://127.0.0.1:4566",
        timeout_seconds: int = 1800,
        workdir_root: str | None = None,
    ) -> None:
        self._binary = binary
        self._floci_endpoint = floci_endpoint
        self._timeout_seconds = timeout_seconds
        self._workdir_root = workdir_root

    async def plan(self, request: ProvisioningRequest) -> str:
        """Init + plan in a scratch workdir; returns the combined output tail."""
        return await self._run_workflow(request, apply=False)

    async def apply(self, request: ProvisioningRequest) -> str:
        """Init + plan + apply in a scratch workdir; returns the combined output tail."""
        return await self._run_workflow(request, apply=True)

    def _resolve_binary(self) -> str:
        resolved = shutil.which(self._binary) if os.sep not in self._binary else self._binary
        if not resolved or not Path(resolved).exists():
            raise TerraformExecutionError(f"terraform binary {self._binary!r} not found on PATH")
        return resolved

    async def _run_workflow(self, request: ProvisioningRequest, *, apply: bool) -> str:
        if request.resource_type != "s3":
            raise TerraformExecutionError(
                f"No Terraform module for {request.resource_type!r} yet (stage B11)"
            )
        binary = self._resolve_binary()
        workdir = Path(tempfile.mkdtemp(prefix=f"cp-{request.name}-", dir=self._workdir_root))
        try:
            (workdir / "main.tf").write_text(
                render_s3_module(request, floci_endpoint=self._floci_endpoint),
                encoding="utf-8",
            )
            outputs: list[str] = []
            outputs.append(await self._run(binary, workdir, "init", "-no-color", "-input=false"))
            if apply:
                outputs.append(
                    await self._run(
                        binary, workdir, "plan", "-no-color", "-input=false", "-out=tfplan"
                    )
                )
                outputs.append(
                    await self._run(
                        binary,
                        workdir,
                        "apply",
                        "-no-color",
                        "-input=false",
                        "-auto-approve",
                        "tfplan",
                    )
                )
            else:
                outputs.append(
                    await self._run(
                        binary,
                        workdir,
                        "plan",
                        "-no-color",
                        "-input=false",
                        "-detailed-exitcode",
                        allow_exit_codes=(0, 2),
                    )
                )
            return "\n".join(outputs)[-_OUTPUT_TAIL:]
        finally:
            shutil.rmtree(workdir, ignore_errors=True)

    async def _run(
        self,
        binary: str,
        workdir: Path,
        *args: str,
        allow_exit_codes: tuple[int, ...] = (0,),
    ) -> str:
        # Subprocess transports need the Proactor loop on Windows, but the
        # app runs the Selector loop for psycopg - so the blocking call runs
        # in a thread instead (works identically on Linux).
        return await asyncio.to_thread(
            functools.partial(self._run_sync, binary, workdir, args, allow_exit_codes)
        )

    def _run_sync(
        self,
        binary: str,
        workdir: Path,
        args: tuple[str, ...],
        allow_exit_codes: tuple[int, ...],
    ) -> str:
        """Run one terraform command synchronously.

        B603 justification: argv is built only from internal constants and
        the which()-resolved binary; request data flows into main.tf, never
        into argv. The shared plugin cache below exists because plan() and
        apply() run in separate scratch workdirs - without it each init
        re-downloads the AWS provider.
        """
        plugin_cache = Path(tempfile.gettempdir()) / "cloud-provision-tf-plugin-cache"
        plugin_cache.mkdir(parents=True, exist_ok=True)
        env = {
            **os.environ,
            "TF_IN_AUTOMATION": "1",
            "TF_INPUT": "0",
            "TF_PLUGIN_CACHE_DIR": str(plugin_cache),
        }
        try:
            completed = subprocess.run(  # nosec B603
                [binary, *args],
                cwd=workdir,
                env=env,
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                timeout=self._timeout_seconds,
                check=False,
            )
        except subprocess.TimeoutExpired:
            raise TerraformExecutionError(
                f"terraform {args[0]} timed out after {self._timeout_seconds}s"
            ) from None
        except FileNotFoundError:
            raise TerraformExecutionError(
                f"terraform binary {binary!r} not found on PATH"
            ) from None
        output = completed.stdout.decode("utf-8", errors="replace")
        if completed.returncode not in allow_exit_codes:
            raise TerraformExecutionError(
                f"terraform {args[0]} failed (exit {completed.returncode}): {output[-1500:]}"
            )
        return output
