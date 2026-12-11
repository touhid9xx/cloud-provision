# 0008 — Stateless, library-backed Terraform execution in scratch workdirs

- **Status:** Accepted
- **Date:** 2026-12-11 (recorded; implemented in B8, library in B11, hardened in DOCKER-D)

## Context

Approved requests must become real infrastructure reproducibly. Carrying
per-request Terraform state introduces locking, drift, and cleanup problems;
ad-hoc scripts lose plan/review semantics. Execution targets the local Floci
emulator by default (zero spend, real Terraform semantics).

## Decision

- The executor renders a scratch root module per request (provider block with
  emulator endpoints and dummy credentials) and copies in the library module
  from `infrastructure/terraform/modules/<resource_type>`, passing `name` and
  `config` via `terraform.tfvars.json`.
- Each run is **stateless**: fresh workdir, `init → plan → apply`, a shared
  `TF_PLUGIN_CACHE_DIR` so init does not re-download the AWS provider, and the
  workdir is deleted afterwards.
- The blocking `subprocess.run` executes via `asyncio.to_thread` — on Windows
  the app's Selector event loop (required by psycopg async) cannot host
  asyncio subprocess transports.
- Outcomes are recorded, never raised as bare 500s: `executed` with the output
  tail, or `failed` with `failure_reason`. Re-executing a finished request is
  a no-op.
- The rendered provider sets **`s3_use_path_style = true`**: with a hostname
  emulator endpoint (`http://floci:4566` in containers) the AWS SDK would
  otherwise build virtual-host URLs (`<bucket>.floci`) that fail DNS — found
  by the DOCKER-D live smoke; the host's IP endpoint masked it earlier.

## Consequences

- Runs are reproducible and parallel-safe; there is no state to corrupt,
  lock, or leak between requests.
- There is deliberately **no destroy/teardown lifecycle** in the portal yet:
  apply creates resources in the target account/emulator; cleanup is an
  operator action (documented in the runbooks).
- First execution in a fresh container downloads the AWS provider (minutes) —
  the nginx proxy timeout is raised to 3600s to accommodate synchronous
  execution (ADR-0010).
- Module honesty: S3/VPC/IAM/KMS execute against Floci today; EKS/MSK/
  ElastiCache modules exist and validate but await emulator/real-account
  support.
