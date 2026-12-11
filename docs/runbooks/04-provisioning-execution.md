# 04 — Provisioning execution failures

Execution states: a request is `executing` while Terraform runs, then
`executed` (output recorded) or `failed` (`failure_reason` recorded).
Re-executing a finished request is a no-op — create a **new** request to retry.

## Read the failure first

The request detail page shows the outcome; via API:
`GET /api/v1/provisioning/requests/{id}` → `failure_reason` (tail of the
Terraform error) and `execution_output`. The failure message names the stage
(`terraform init failed …`, `terraform apply failed …`).

## Symptom: `terraform binary not found on PATH`

- **Host-run backend:** Terraform (pinned 1.17.3) must be on the backend
  process's PATH (`TERRAFORM_BINARY` env can point at it). Start the backend
  from a terminal that sees it, then restart the backend.
- **Containerised backend:** Terraform is baked into the image — if you see
  this there, you're not running the DOCKER-D image. Check:
  `docker run --rm --entrypoint terraform cloud-provision/backend:prod version`.

## Symptom: apply hangs, then the page/proxy times out

Execution is a synchronous Terraform run (executor budget 1800s). First run in
a fresh container also downloads the AWS provider into the plugin cache
(minutes). The nginx proxy timeout is 3600s (shared `proxy-headers.inc`) — if
you see 504s, you are probably behind an older nginx config or a different
proxy. The execution continues server-side even if a client disconnects; poll
the request status instead of re-submitting.

## Symptom: S3 apply fails with a DNS error mentioning `<bucket>.floci`

Virtual-host addressing against a hostname emulator endpoint. Fixed in the
executor (`s3_use_path_style = true`, ADR-0008) — upgrade to a build containing
it. Host runs use the `127.0.0.1` endpoint and mask this bug.

## Symptom: request refused at intake (never stored)

Expected guardrails (ADR-0007), not faults:

- resource type not in `PROVISIONING_APPROVED_MODULES` → refused,
- estimate over `PROVISIONING_MONTHLY_COST_CAP` (default $500) → refused with
  the estimate and cap in the error body.

## Cleanup: there is no destroy lifecycle (yet)

Execution is stateless (ADR-0008): the portal records outcomes but does not
track or tear down what was created. To clean the local emulator, delete the
resources in the Floci console/UI (`http://127.0.0.1:4566` in dev) or wipe the
Floci volume in dev (`docker compose down -v` — destroys **all** local stack
data, including Postgres; local-only).

Module honesty: S3/VPC/IAM/KMS execute against Floci today; EKS/MSK/
ElastiCache modules validate but execution against the emulator is not
supported yet — failures there are known limitations, not regressions. Check
Floci health before debugging Terraform:
`curl http://127.0.0.1:4566/_floci/health` → expect UP.
