# 05 — Authentication & account administration

Model: Argon2id passwords, 15-minute access tokens, rotating refresh tokens
with a single current server-side `refresh_jti` (ADR-0005). Roles:
`admin` (full administration) > `operator` (ingest/enrich/triage/escalate,
operational writes) > `viewer` (read-only, plus submitting provisioning
requests). Role checks are enforced by the API; the UI only hides what the API would refuse.

## Symptom: nobody is an admin (locked out)

The first registered account became admin automatically — if that account is
lost/disabled on a **local** database, the supported recovery is the fresh
reset (runbook 02), then re-register. On a database whose audit log matters,
restore from backup (runbook 02) instead; there is intentionally no backdoor
admin-creation endpoint.

## Symptom: `401 token_revoked` / sessions keep dying

Normal causes:

- The refresh token was **rotated** (every refresh invalidates the previous
  one) and an old tab/presentation replayed it — client should discard and
  re-login. Reuse of a rotated token is treated as possible theft.
- The account was **disabled** by an admin (kills the refresh lineage).
- The user signed in elsewhere — one current refresh lineage per user
  (ADR-0005): the previous session's refresh stops working.
- `JWT_SECRET_KEY` was rotated — **all** tokens die at once (runbook 07).

## Symptom: login returns 429 / "too many attempts"

By design: five failed logins per minute per address (slowapi). Successful
logins don't extend the window — wait a minute and retry. Credential-stuffing
patterns should be investigated as security events, not by raising the limit.

## Admin procedures (Accounts page / API)

- **Promote/demote:** role select per account. You cannot change your own role
  (422) — self-lockout protection is deliberate.
- **Disable:** blocks login and kills the refresh token immediately; cannot
  disable yourself. **Activate** restores login but does not resurrect old
  sessions (refresh lineage is gone; user signs in fresh).
- Every change is audit-logged (`user.role_changed`, `user.disabled`,
  `user.activated`) — check **Audit** before assuming tampering.

## Password policy reminders for support

Registration enforces length + upper/lower/digit/symbol. There is no
self-service password-reset flow in the portal today; on a local system the
reset path is the database reset (runbook 02) — another reason backups matter
where accounts persist.
