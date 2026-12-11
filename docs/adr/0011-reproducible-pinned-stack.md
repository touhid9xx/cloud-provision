# 0011 — Reproducible stack: exact pins, loopback binding, two Redis roles

- **Status:** Accepted
- **Date:** 2026-12-11 (recorded; policy in force since B1/F1)

## Context

This is a portfolio/accelerator codebase meant to run identically on a fresh
machine. Floating versions ("latest") make demos irreproducible and turn
upstream releases into unreviewed changes; infra services with default
bindings or shared caches create accidental exposure and policy clashes.

## Decision

- **Exact pins everywhere**: Python dependencies pinned in
  `backend/pyproject.toml`, frontend exact-pinned in `package.json` +
  committed `pnpm-lock.yaml` (frozen installs), Docker image tags pinned,
  Terraform 1.17.3 and Helm 4.3.3 installed checksum-verified. Upgrades
  happen as deliberate stages (e.g. the B13 CVE sweep driven by `pip-audit`),
  never as side effects.
- **Loopback-only host ports** for every dev service: none of the local
  infrastructure enforces real authentication, so none of it is reachable
  from the network.
- **Two Redis instances on purpose**: broker/results (`redis`, db 1,
  `noeviction` + AOF) and cache (`redis-cache`, db 0, `allkeys-lru` 256 MB)
  have opposite eviction policies and failure modes; sharing one instance
  would let cache pressure evict broker data (or vice versa).
- Secrets are generated locally into a gitignored `.env`; `.env.example`
  documents every variable.

## Consequences

- A fresh clone reproduces the verified system; CI and local runs agree.
- Dependency maintenance is a periodic, explicit chore (pin bumps + CVE
  sweeps), visible in git history rather than arriving via rebuilds.
- Two small Redis containers cost slightly more resources than one — accepted
  for policy isolation.
