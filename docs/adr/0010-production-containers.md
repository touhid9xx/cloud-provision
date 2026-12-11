# 0010 — Production containers and single-entrypoint compose topology

- **Status:** Accepted
- **Date:** 2026-12-11 (recorded; implemented in DOCKER-D, commit `52b7276`)

## Context

Host-run development (native backend/frontend against a Docker dependency
stack) does not prove the system runs containerised: bind addresses,
healthchecks, proxy timeouts, and DNS all change inside a container network.
The Helm chart also needs real images to reference.

## Decision

- **Images**: multi-stage builds on exact-pinned bases
  (`python:3.12.13-slim-bookworm`, `node:24.21.0-alpine3.24`). The backend
  image bakes in checksum-verified Terraform 1.17.3 (the executor shells out
  to it) and runs as non-root `appuser` with a `/healthz` HEALTHCHECK. The
  frontend uses Next.js standalone output as the `node` user with a fetch-based
  HEALTHCHECK. Locally tagged `cloud-provision/{backend,frontend}:prod`;
  the Helm chart's `ghcr.io/cloud-provision/*` repositories are retag/push
  publishing targets, unchanged.
- **Topology** (`docker-compose.prod.yml`): backend, worker, frontend and
  prod nginx (service-DNS upstreams) plus postgres/redis×2/redpanda/floci
  publishing **no host ports**. nginx on `127.0.0.1:${NGINX_PORT:-8080}` is
  the single entry point. An `observability` profile adds Prometheus
  (scraping `backend:8000`), Grafana (same provisioning as dev), and Jaeger.
- **Bind address**: prod compose sets `API_HOST=0.0.0.0` — container-internal
  only, since the backend publishes nothing. The `127.0.0.1` default remains
  correct for host-run development. (Loopback was the first prod-smoke
  failure: healthy container, 502 from nginx.)
- **Healthchecks fit the process**: the worker serves no HTTP, so its
  inherited image HEALTHCHECK is disabled in compose (exit + restart is its
  liveness). Floci keeps the image's own `/usr/local/bin/healthcheck.sh` —
  it has no `wget` for a hand-rolled probe.
- **Proxy timeouts**: the shared nginx include raises read/send timeouts to
  3600s because execution is a synchronous Terraform run with an 1800s
  executor budget (first in-container run also downloads the AWS provider).

## Consequences

- The containerised system is smoke-proven end to end, including a real
  Terraform apply inside the backend container (see the DOCKER-D stage record).
- Images are 585 MB (backend, mostly Terraform + provider cache at runtime)
  and 295 MB (frontend) — acceptable for this deployment shape.
- Operational note: nginx resolves upstreams at start; after recreating an
  upstream container manually, restart nginx so its DNS cache refreshes.
  Normal `compose up` ordering via `depends_on` avoids this.
- Host ports for redpanda/observability are env-overridable so prod can run
  beside the dev stack on one machine.
