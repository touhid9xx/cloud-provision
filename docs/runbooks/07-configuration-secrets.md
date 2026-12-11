# 07 — Configuration & secrets: generation and rotation

Everything reads one gitignored `.env` (template: `.env.example`). Compose
files and the backend share it; prod compose overrides hostnames of the
containerised services (`x-backend-env`).

## Generate fresh secrets

```bash
python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"  # ENCRYPTION_KEY
python -c "import secrets; print(secrets.token_hex(32))"                                    # JWT_SECRET_KEY
```

Settings validate eagerly: a non-Fernet `ENCRYPTION_KEY` refuses startup with
a message naming the variable — fix the value, don't add a workaround flag.
There are deliberately **no default secrets** in code.

## Rotation effects (read before rotating)

| Variable | Rotating it does… |
|---|---|
| `JWT_SECRET_KEY` | Invalidates **all** access and refresh tokens immediately. Every user must sign in again. Safe operation, just communicate it. |
| `ENCRYPTION_KEY` | The Fernet capability (`core/encryption.py`) is validated at startup. Today no model column uses `EncryptedString` (email stays a plain unique column for lookup), so rotation changes no stored data — **but** once columns adopt it, rotating without re-encrypting makes those values unreadable. Treat as data-affecting from that point on. |
| `GRAFANA_ADMIN_PASSWORD` | Sets the admin password on a **fresh** Grafana volume. On an existing volume Grafana keeps its stored password — change it in the Grafana UI/CLI instead of expecting the env var to win. |
| DB/Redis passwords | Must match on both sides (compose service env + backend `.env`); rotate by changing `.env`, recreating the services, then the backend. Existing data is unaffected (auth only). |

## Startup refusal worth recognising

`LLM_ADAPTER=opencode` without `OPENCODE_API_TOKEN` **refuses to start** — by
design (fail fast on misconfiguration rather than degrading silently). Either
supply the token or set `LLM_ADAPTER=disabled`/`fake` for local work.

## Where things live

- `.env.example` — every variable documented (source of truth for names).
- `backend/core/config.py` — defaults, validation, derived URLs
  (e.g. `LLM_MODEL`, `PROVISIONING_MONTHLY_COST_CAP` default $500,
  `PROVISIONING_APPROVED_MODULES`, `OUTBOX_*`, retention days 365/730).
- Prod compose overrides (container hostnames, `API_HOST=0.0.0.0`) live in
  `docker-compose.prod.yml` under `x-backend-env` — check there before
  debugging "wrong host" behaviour in prod mode.
