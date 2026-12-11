# 0005 — Argon2id passwords; short-lived access tokens with rotating, revocable refresh tokens

- **Status:** Accepted
- **Date:** 2026-12-11 (recorded; implemented in B2)

## Context

The portal has local accounts with roles (admin/operator/viewer). Sessions
must be revocable — logout, password change, account disable, and suspected
token theft all need to cut access promptly — without server-side session
storage on every request.

## Decision

- Passwords: **Argon2id** hashes with a password policy (length plus character
  classes), enforced at registration.
- **Access tokens**: JWT, 15-minute lifetime.
- **Refresh tokens**: rotating, single-current — the server stores the current
  refresh token ID (`users.refresh_jti`); each refresh mints a new pair and
  invalidates the old ID. Replaying a rotated-out token is treated as theft
  and rejected (`401 token_revoked`). Logout and account disable kill the
  stored ID immediately.
- **Bootstrap**: the first registered account becomes `admin` automatically
  (otherwise no one could ever mint an admin); subsequent accounts are
  `viewer` until promoted.
- Login is rate-limited (slowapi), and unknown-email vs wrong-password answers
  are indistinguishable (no account enumeration).

## Consequences

- Revocation is effective at the next refresh; a stolen refresh token works at
  most once and its reuse is detectable.
- One active refresh lineage per user — signing in elsewhere rotates out the
  previous session's refresh token.
- The bootstrap rule means the first-run experience must be protected
  operationally (register the admin account immediately on a fresh deploy).

## Alternatives considered

- **Long-lived JWTs without rotation** — rejected: no revocation story.
- **Server-side opaque sessions** — rejected for now: extra lookup per request
  and cookie/CSRF surface across the dev origins (see ADR-0009 for the
  browser-side trade-off).
