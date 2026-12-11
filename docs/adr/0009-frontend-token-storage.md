# 0009 — Browser token storage in localStorage (accepted trade-off)

- **Status:** Accepted
- **Date:** 2026-12-11 (recorded; implemented in F1)

## Context

The portal is a Next.js SPA calling a separate FastAPI origin. In development
the page origin is `http://localhost:3000` and the API is `127.0.0.1:8000`
(the single allowed CORS origin); in production both share one origin behind
nginx. Sessions must survive reloads yet remain revocable (ADR-0005).

## Decision

- Access and refresh tokens live in `localStorage`
  (`cp_access_token` / `cp_refresh_token`).
- On load the client validates via `/me`; on 401 it refreshes once and retries.
- This pairs with ADR-0005's short-lived access tokens and server-side refresh
  rotation/revocation, which bound the exposure window.
- Production builds bake an **empty** `NEXT_PUBLIC_API_BASE_URL`, so browser
  calls are same-origin through nginx and CORS is not involved at all.

## Consequences

- Simpler than a Backend-for-Frontend: no extra hop, no cookie/CSRF machinery.
- Accepted risk: any successful XSS can read the tokens. Mitigations in place:
  15-minute access lifetime, refresh rotation with replay detection, no
  third-party scripts/trackers, strict security headers.
- **Revisit trigger:** if the threat model grows (sensitive data, public
  exposure), move to httpOnly cookies via a BFF — the API contract (Bearer
  tokens, `/me`, refresh endpoint) already supports that migration.

## Alternatives considered

- **httpOnly cookie BFF** — rejected for now: a second deployable and session
  plumbing for a local-first portal; recorded here as the known upgrade path.
- **In-memory only tokens** — rejected: every reload forces re-login.
