# 06 — Observability: Grafana, Prometheus, Jaeger

Stack (dev compose ports, loopback): Prometheus `127.0.0.1:9090`, Grafana
`127.0.0.1:3001` (admin password `GRAFANA_ADMIN_PASSWORD` from `.env`), Jaeger
UI `127.0.0.1:16686`, OTLP collectors `4317`/`4318`.

## Symptom: Grafana dashboard empty

1. Is the backend running and scraped? Prometheus → **Status → Targets** —
   `portal-backend` should be UP (scrape cadence 15s; in prod compose the
   target is `backend:8000`, in dev it is the host backend).
2. Check the dashboard time range (top-right) — a narrow window right after
   startup legitimately shows nothing.
3. Query path: provisioned dashboard *Portal Overview* (backend up, request
   rate, 5xx ratio, p95 latency, requests by handler) lives in
   `infrastructure/observability/grafana/dashboards/` and is provisioned from
   `…/grafana/provisioning/` — edits there need a Grafana restart to apply.

## Symptom: Prometheus config/alert changes seem ignored

Validate before restarting:

```bash
promtool check config infrastructure/observability/prometheus/prometheus.yml
# in-container: docker compose exec prometheus promtool check config /etc/prometheus/prometheus.yml
```

Rules live in `infrastructure/observability/prometheus/alerts.yml`
(backend-down, high 5xx rate). `promtool check rules` validates them standalone.
Config is file-mounted; restart the prometheus service after edits.

## Symptom: no traces in Jaeger

Tracing is **opt-in**: set `OTEL_TRACING_ENABLED=true` in `.env` and restart
the backend (dev endpoint default `http://127.0.0.1:4318`; prod compose already
points `OTEL_EXPORTER_OTLP_ENDPOINT` at `http://jaeger:4318`). Then make a
request and look for the `observability-accelerator` service in Jaeger search.
No traces with the flag off is correct behaviour, not a fault.

## Symptom: Grafana "unhealthy" right after first start

First boot runs database migrations for several minutes before it listens on
the health endpoint used by its healthcheck. Wait first; investigate only if
it stays unhealthy after migrations settle (check `docker compose logs grafana`).

## Quick health map

| Question | Endpoint |
|---|---|
| Process alive? | `GET /healthz` → `{"status":"ok"}` (no I/O by design) |
| Can it serve? | `GET /readyz` → db/redis/kafka required; llm/outbox/floci informational |
| Outbox backlog/dead letters? | `GET /health/outbox` (runbook 03) |
| LLM adapter state? | `GET /health/llm` (informational; disabled adapter is healthy-by-design) |
| Metrics | `GET /metrics` (Prometheus format) |
