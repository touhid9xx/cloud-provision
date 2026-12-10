/**
 * Client for the backend API.
 *
 * The portal calls the backend directly from the browser (no BFF): the base
 * URL comes from NEXT_PUBLIC_API_BASE_URL and defaults to the local API.
 * Access and refresh tokens live in localStorage. That is a deliberate F1
 * trade-off for a local demo portal - convenient, but anything stored there
 * is readable by page scripts; the backend-issued tokens are short-lived and
 * the refresh token is revocable server-side (rotation + logout).
 */

export const apiBaseUrl =
  process.env.NEXT_PUBLIC_API_BASE_URL ?? "http://127.0.0.1:8000";

export interface User {
  id: string;
  email: string;
  role: "admin" | "operator" | "viewer";
  is_active: boolean;
  created_at: string;
}

export interface TokenPair {
  access_token: string;
  refresh_token: string;
  token_type: string;
  expires_in: number;
}

export type Severity = "info" | "low" | "medium" | "high" | "critical";

export interface SecurityEvent {
  id: string;
  tenant_id: string;
  source: string;
  external_id: string;
  event_type: string;
  severity: Severity;
  title: string;
  summary: string | null;
  occurred_at: string;
  received_at: string;
  status: string;
  payload: Record<string, unknown>;
}

export interface EventListPage {
  events: SecurityEvent[];
  total: number;
  limit: number;
  offset: number;
}

export interface IngestPayload {
  source: string;
  external_id: string;
  event_type: string;
  severity: Severity;
  title: string;
  summary?: string | null;
  occurred_at: string;
  payload: Record<string, unknown>;
}

/** An error in the backend's envelope shape: { error: { code, message, details? } }. */
export class ApiError extends Error {
  readonly status: number;
  readonly code: string;
  readonly details?: Record<string, unknown>;

  constructor(status: number, code: string, message: string, details?: Record<string, unknown>) {
    super(message);
    this.name = "ApiError";
    this.status = status;
    this.code = code;
    this.details = details;
  }
}

const ACCESS_TOKEN_KEY = "cp_access_token";
const REFRESH_TOKEN_KEY = "cp_refresh_token";

export function getAccessToken(): string | null {
  return typeof window === "undefined" ? null : window.localStorage.getItem(ACCESS_TOKEN_KEY);
}

export function getRefreshToken(): string | null {
  return typeof window === "undefined" ? null : window.localStorage.getItem(REFRESH_TOKEN_KEY);
}

function storeTokens(pair: TokenPair): void {
  window.localStorage.setItem(ACCESS_TOKEN_KEY, pair.access_token);
  window.localStorage.setItem(REFRESH_TOKEN_KEY, pair.refresh_token);
}

export function clearTokens(): void {
  if (typeof window === "undefined") return;
  window.localStorage.removeItem(ACCESS_TOKEN_KEY);
  window.localStorage.removeItem(REFRESH_TOKEN_KEY);
}

async function request<T>(path: string, init: RequestInit = {}): Promise<T> {
  const response = await fetch(`${apiBaseUrl}/api/v1${path}`, {
    ...init,
    headers: {
      "Content-Type": "application/json",
      ...init.headers,
    },
  });

  if (response.status === 204) {
    return undefined as T;
  }

  const body: unknown = await response.json().catch(() => null);
  if (!response.ok) {
    const envelope = body as
      | { error?: { code?: string; message?: string; details?: Record<string, unknown> } }
      | null;
    throw new ApiError(
      response.status,
      envelope?.error?.code ?? "http_error",
      envelope?.error?.message ?? `Request failed (${response.status}).`,
      envelope?.error?.details,
    );
  }
  return body as T;
}

export function registerUser(email: string, password: string): Promise<User> {
  return request<User>("/auth/register", {
    method: "POST",
    body: JSON.stringify({ email, password }),
  });
}

export async function loginUser(email: string, password: string): Promise<TokenPair> {
  const pair = await request<TokenPair>("/auth/login", {
    method: "POST",
    body: JSON.stringify({ email, password }),
  });
  storeTokens(pair);
  return pair;
}

export async function refreshTokens(): Promise<TokenPair> {
  const refreshToken = getRefreshToken();
  if (!refreshToken) {
    throw new ApiError(401, "token_revoked", "No refresh token is stored.");
  }
  const pair = await request<TokenPair>("/auth/refresh", {
    method: "POST",
    body: JSON.stringify({ refresh_token: refreshToken }),
  });
  storeTokens(pair);
  return pair;
}

/** Revoke the refresh token server-side (best effort), then forget both tokens. */
export async function logoutUser(): Promise<void> {
  const accessToken = getAccessToken();
  const refreshToken = getRefreshToken();
  try {
    if (accessToken) {
      await request<void>("/auth/logout", {
        method: "POST",
        headers: { Authorization: `Bearer ${accessToken}` },
        body: JSON.stringify({ refresh_token: refreshToken }),
      });
    }
  } catch {
    // Logout must always succeed locally: a dead token or a down API still
    // ends the session in this browser.
  } finally {
    clearTokens();
  }
}

function bearerHeaders(): Record<string, string> {
  const token = getAccessToken();
  return token ? { Authorization: `Bearer ${token}` } : {};
}

export function fetchMe(accessToken?: string | null): Promise<User> {
  const token = accessToken ?? getAccessToken();
  return request<User>("/auth/me", {
    method: "GET",
    headers: token ? { Authorization: `Bearer ${token}` } : {},
  });
}

// --------------------------------------------------------------------------------------
// Events and accounts (F2)
// --------------------------------------------------------------------------------------

export function listEvents(
  limit = 50,
  offset = 0,
  filters?: { severity?: Severity; source?: string; q?: string },
): Promise<EventListPage> {
  const params = new URLSearchParams({ limit: String(limit), offset: String(offset) });
  if (filters?.severity) params.set("severity", filters.severity);
  if (filters?.source) params.set("source", filters.source);
  if (filters?.q) params.set("q", filters.q);
  return request<EventListPage>(`/events?${params.toString()}`, {
    method: "GET",
    headers: bearerHeaders(),
  });
}

export function getEvent(eventId: string): Promise<SecurityEvent> {
  return request<SecurityEvent>(`/events/${eventId}`, {
    method: "GET",
    headers: bearerHeaders(),
  });
}

export function ingestEvent(payload: IngestPayload): Promise<SecurityEvent> {
  return request<SecurityEvent>("/events", {
    method: "POST",
    headers: bearerHeaders(),
    body: JSON.stringify(payload),
  });
}

export async function listUsers(): Promise<User[]> {
  const page = await request<{ users: User[] }>("/auth/users", {
    method: "GET",
    headers: bearerHeaders(),
  });
  return page.users;
}

// --------------------------------------------------------------------------------------
// Enrichment and findings (F5)
// --------------------------------------------------------------------------------------

export type FindingStatus = "open" | "acknowledged" | "closed";

export interface Enrichment {
  id: string;
  event_id: string;
  enricher: string;
  summary: string;
  indicators: string[];
  signals: string[];
  risk_score: number;
  created_at: string;
}

export interface Finding {
  id: string;
  event_id: string;
  enrichment_id: string;
  title: string;
  severity: Severity;
  description: string;
  status: FindingStatus;
  created_at: string;
}

export interface FindingListPage {
  findings: Finding[];
  total: number;
  limit: number;
  offset: number;
  status: FindingStatus;
}

export interface EnrichTriggerResult {
  enrichment: Enrichment;
  finding: Finding | null;
  created: boolean;
}

export function getEnrichment(eventId: string): Promise<EnrichTriggerResult> {
  return request<EnrichTriggerResult>(`/events/${eventId}/enrichment`, {
    method: "GET",
    headers: bearerHeaders(),
  });
}

export function triggerEnrichment(eventId: string): Promise<EnrichTriggerResult> {
  return request<EnrichTriggerResult>(`/events/${eventId}/enrich`, {
    method: "POST",
    headers: bearerHeaders(),
  });
}

export function listFindings(
  status: FindingStatus,
  limit = 50,
  offset = 0,
  q?: string,
): Promise<FindingListPage> {
  const params = new URLSearchParams({
    status,
    limit: String(limit),
    offset: String(offset),
  });
  if (q) params.set("q", q);
  return request<FindingListPage>(`/findings?${params.toString()}`, {
    method: "GET",
    headers: bearerHeaders(),
  });
}

export function getFinding(findingId: string): Promise<Finding> {
  return request<Finding>(`/findings/${findingId}`, {
    method: "GET",
    headers: bearerHeaders(),
  });
}

export function triageFinding(
  findingId: string,
  status: FindingStatus,
): Promise<Finding> {
  return request<Finding>(`/findings/${findingId}/triage`, {
    method: "POST",
    headers: bearerHeaders(),
    body: JSON.stringify({ status }),
  });
}

export interface AuditEntry {
  id: string;
  actor_id: string;
  action: string;
  subject_type: string;
  subject_id: string;
  details: Record<string, unknown>;
  created_at: string;
}

export interface AuditListPage {
  entries: AuditEntry[];
  total: number;
  limit: number;
  offset: number;
}

export function listAudit(limit = 50, offset = 0): Promise<AuditListPage> {
  return request<AuditListPage>(`/audit?limit=${limit}&offset=${offset}`, {
    method: "GET",
    headers: bearerHeaders(),
  });
}
