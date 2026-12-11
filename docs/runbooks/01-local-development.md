# 01 — Local development: start, stop, and the usual traps

## Start / stop

Dev mode (host apps + Docker dependencies):

```bash
docker compose up -d
python -m backend          # terminal 1 → API :8000
python -m backend.worker   # terminal 2 → ingestion, relay, enrichment
pnpm --dir frontend dev    # terminal 3 → portal :3000 (or browse via nginx :8080)
```

Stop: stop the three processes, then `docker compose down`.
Prod mode: see the README's Docker quick start (`docker-compose.prod.yml`,
entry point `127.0.0.1:${NGINX_PORT:-8080}`, optional `--profile observability`).

## Symptom: `pip install -e backend[dev]` refuses to install

**Cause:** Python outside `>=3.12,<3.13` (this machine's bare `python` is 3.14).
**Fix:** create the venv with 3.12 explicitly:

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\Activate.ps1
```

## Symptom: "port already in use" (3000 / 8000 / 8080 / 5432 …)

A stale dev server or a second stack owns the port. Find and stop the listener
(PowerShell):

```powershell
Get-NetTCPConnection -LocalPort 3000 -State Listen |
  Select-Object -ExpandProperty OwningProcess |
  ForEach-Object { Stop-Process -Id $_ -Force }
```

Or remap host ports via `.env` (`NGINX_PORT`, `FLOCI_PORT`, `GRAFANA_PORT`, …).

## Symptom: browser CORS errors / login says "could not reach the API"

- The frontend calls the backend directly in dev; the page origin must be
  exactly **`http://localhost:3000`** (the backend's one allowed CORS origin).
  `http://127.0.0.1:3000` is a *different* origin and will be blocked.
- "Could not reach the API" usually means the backend process is not running —
  check `curl http://127.0.0.1:8000/healthz` (expect `{"status":"ok"}`).
- Via nginx (`http://127.0.0.1:8080`) page and API share an origin; no CORS
  involvement.

## Symptom: first account is not admin

The bootstrap rule (ADR-0005) only fires on an empty `users` table. If an
account already exists, an existing admin must promote you (Accounts page);
on a throwaway local DB, use the fresh reset in runbook 02.

## Symptom: prod stack 502s through nginx while containers look healthy

Two known causes, both fixed in the shipped compose but worth recognising:

1. Backend bound to loopback inside its container — prod compose sets
   `API_HOST=0.0.0.0` (container-internal; backend publishes no host port).
2. nginx resolved an upstream IP before that container was recreated —
   `docker compose -f docker-compose.prod.yml restart nginx` re-resolves.
