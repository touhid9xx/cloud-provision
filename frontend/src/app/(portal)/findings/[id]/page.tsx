"use client";

import { useEffect, useState, type ReactNode } from "react";
import Link from "next/link";
import { useParams } from "next/navigation";
import { Archive, ArrowLeft, ArrowUpRight, Check, Loader2 } from "lucide-react";

import { RiskScoreBar } from "@/components/enrichment/risk-score";
import { SeverityBadge } from "@/components/events/severity-badge";
import { FindingStatusBadge } from "@/components/findings/status-badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import {
  escalateFinding,
  getEnrichment,
  getFinding,
  listEscalations,
  moveEscalation,
  triageFinding,
  type Enrichment,
  type Escalation,
  type Finding,
  type FindingStatus,
} from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { describeApiError } from "@/lib/errors";
import { formatDateTime } from "@/lib/format";

function Row({ label, children }: { label: string; children: ReactNode }) {
  return (
    <div>
      <dt className="text-muted-foreground text-xs font-medium tracking-wide uppercase">
        {label}
      </dt>
      <dd className="mt-1 text-sm">{children}</dd>
    </div>
  );
}

export default function FindingDetailPage() {
  const params = useParams<{ id: string }>();
  const { user } = useAuth();
  const [finding, setFinding] = useState<Finding | null>(null);
  const [enrichment, setEnrichment] = useState<Enrichment | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [pending, setPending] = useState<FindingStatus | null>(null);
  const [triageError, setTriageError] = useState<string | null>(null);
  const [escalations, setEscalations] = useState<Escalation[] | null>(null);
  const [escReason, setEscReason] = useState("");
  const [escError, setEscError] = useState<string | null>(null);
  const [escSubmitting, setEscSubmitting] = useState(false);
  const [closingId, setClosingId] = useState<string | null>(null);
  const canTriage = user?.role === "admin" || user?.role === "operator";

  useEffect(() => {
    if (!finding) return;
    let cancelled = false;
    void listEscalations("open", 50, 0, finding.id)
      .then((result) => {
        if (!cancelled) setEscalations(result.escalations);
      })
      .catch(() => {
        if (!cancelled) setEscalations([]);
      });
    return () => {
      cancelled = true;
    };
  }, [finding]);

  async function escalateNow() {
    if (!finding || !escReason.trim()) return;
    setEscSubmitting(true);
    setEscError(null);
    try {
      const created = await escalateFinding(finding.id, escReason.trim());
      setEscalations((current) => [created, ...(current ?? [])]);
      setEscReason("");
    } catch (caught) {
      setEscError(describeApiError(caught));
    } finally {
      setEscSubmitting(false);
    }
  }

  async function closeEscalation(escalationId: string) {
    setClosingId(escalationId);
    setEscError(null);
    try {
      await moveEscalation(escalationId, "closed");
      setEscalations((current) =>
        (current ?? []).filter((item) => item.id !== escalationId),
      );
    } catch (caught) {
      setEscError(describeApiError(caught));
    } finally {
      setClosingId(null);
    }
  }

  async function triage(status: FindingStatus) {
    if (!finding) return;
    setPending(status);
    setTriageError(null);
    try {
      setFinding(await triageFinding(finding.id, status));
    } catch (caught) {
      setTriageError(describeApiError(caught));
    } finally {
      setPending(null);
    }
  }

  useEffect(() => {
    let cancelled = false;
    void (async () => {
      try {
        const found = await getFinding(params.id);
        if (cancelled) return;
        setFinding(found);
        try {
          const result = await getEnrichment(found.event_id);
          if (!cancelled) setEnrichment(result.enrichment);
        } catch {
          if (!cancelled) setEnrichment(null);
        }
      } catch (caught) {
        if (!cancelled) setError(describeApiError(caught));
      } finally {
        if (!cancelled) setLoading(false);
      }
    })();
    return () => {
      cancelled = true;
    };
  }, [params.id]);

  return (
    <div className="grid gap-6">
      <Link
        href="/findings"
        className="text-muted-foreground hover:text-foreground flex w-fit items-center gap-1.5 text-sm"
      >
        <ArrowLeft className="size-4" />
        All findings
      </Link>

      {loading ? <p className="text-muted-foreground text-sm">Loading finding…</p> : null}

      {error ? (
        <p
          role="alert"
          className="border-destructive/40 bg-destructive/10 text-destructive rounded-md border px-3 py-2 text-sm"
        >
          {error}
        </p>
      ) : null}

      {finding ? (
        <>
          <Card>
            <CardHeader>
              <CardTitle className="flex flex-wrap items-center gap-3 text-xl">
                {finding.title}
                <SeverityBadge severity={finding.severity} />
                <FindingStatusBadge status={finding.status} />
              </CardTitle>
            </CardHeader>
            <CardContent>
              <dl className="grid gap-4 sm:grid-cols-2">
                <div className="sm:col-span-2">
                  <Row label="Description">{finding.description}</Row>
                </div>
                <Row label="Created">{formatDateTime(finding.created_at)}</Row>
                <Row label="Source event">
                  <Button variant="outline" size="sm" asChild>
                    <Link href={`/events/${finding.event_id}`}>
                      View source event
                      <ArrowUpRight />
                    </Link>
                  </Button>
                </Row>
                <Row label="Finding ID">
                  <span className="font-mono text-xs break-all">{finding.id}</span>
                </Row>
                <Row label="Enrichment ID">
                  <span className="font-mono text-xs break-all">{finding.enrichment_id}</span>
                </Row>
              </dl>
            </CardContent>
          </Card>

          <Card>
            <CardHeader>
              <CardTitle className="text-base">Triage</CardTitle>
            </CardHeader>
            <CardContent className="grid gap-3">
              {triageError ? (
                <p
                  role="alert"
                  className="border-destructive/40 bg-destructive/10 text-destructive rounded-md border px-3 py-2 text-sm"
                >
                  {triageError}
                </p>
              ) : null}
              {finding.status === "closed" ? (
                <p className="text-muted-foreground text-sm">
                  This finding is closed and cannot be reopened.
                </p>
              ) : canTriage ? (
                <div className="flex flex-wrap gap-2">
                  {finding.status === "open" ? (
                    <Button onClick={() => triage("acknowledged")} disabled={pending !== null}>
                      {pending === "acknowledged" ? (
                        <Loader2 className="animate-spin" />
                      ) : (
                        <Check />
                      )}
                      Acknowledge
                    </Button>
                  ) : null}
                  <Button
                    variant="destructive"
                    onClick={() => triage("closed")}
                    disabled={pending !== null}
                  >
                    {pending === "closed" ? <Loader2 className="animate-spin" /> : <Archive />}
                    Close finding
                  </Button>
                </div>
              ) : (
                <p className="text-muted-foreground text-sm">
                  Your role can view findings; triage actions require an admin or operator.
                  Every action is written to the audit log.
                </p>
              )}
              {finding.status !== "closed" && canTriage ? (
                <p className="text-muted-foreground text-xs">
                  Every triage action is recorded in the audit log under your account.
                </p>
              ) : null}
            </CardContent>
          </Card>

          <Card>
            <CardHeader>
              <CardTitle className="text-base">Escalations</CardTitle>
            </CardHeader>
            <CardContent className="grid gap-3">
              {escError ? (
                <p
                  role="alert"
                  className="border-destructive/40 bg-destructive/10 text-destructive rounded-md border px-3 py-2 text-sm"
                >
                  {escError}
                </p>
              ) : null}
              {escalations === null ? (
                <p className="text-muted-foreground text-sm">Loading escalations…</p>
              ) : escalations.length === 0 ? (
                <p className="text-muted-foreground text-sm">
                  No open escalation for this finding.
                </p>
              ) : (
                <ul className="grid gap-2">
                  {escalations.map((escalation) => (
                    <li
                      key={escalation.id}
                      className="flex flex-wrap items-center justify-between gap-3 rounded-md border px-3 py-2 text-sm"
                    >
                      <span className="min-w-0">
                        {escalation.reason}
                        <span className="text-muted-foreground block text-xs">
                          {formatDateTime(escalation.created_at)}
                        </span>
                      </span>
                      <span className="flex items-center gap-2">
                        <SeverityBadge severity={escalation.severity} />
                        <FindingStatusBadge status={escalation.status} />
                        {canTriage && escalation.status !== "closed" ? (
                          <Button
                            variant="outline"
                            size="sm"
                            disabled={closingId === escalation.id}
                            onClick={() => closeEscalation(escalation.id)}
                          >
                            Close
                          </Button>
                        ) : null}
                      </span>
                    </li>
                  ))}
                </ul>
              )}
              {canTriage ? (
                <form
                  className="flex flex-wrap gap-2"
                  onSubmit={(formEvent) => {
                    formEvent.preventDefault();
                    void escalateNow();
                  }}
                >
                  <label htmlFor="escalation-reason" className="sr-only">
                    Escalation reason
                  </label>
                  <input
                    id="escalation-reason"
                    className="placeholder:text-muted-foreground min-w-56 flex-1 rounded-md border border-input bg-transparent px-3 py-1.5 text-sm shadow-sm focus-visible:ring-ring focus-visible:ring-2 focus-visible:outline-none"
                    placeholder="Why escalate? (recorded in the audit log)"
                    value={escReason}
                    onChange={(event) => setEscReason(event.target.value)}
                  />
                  <Button type="submit" disabled={escSubmitting || !escReason.trim()}>
                    {escSubmitting ? <Loader2 className="animate-spin" /> : null}
                    Escalate finding
                  </Button>
                </form>
              ) : null}
            </CardContent>
          </Card>

          <Card>
            <CardHeader>
              <CardTitle className="text-base">Enrichment behind this finding</CardTitle>
            </CardHeader>
            <CardContent className="grid gap-4">
              {enrichment ? (
                <>
                  <RiskScoreBar score={enrichment.risk_score} />
                  <p className="text-sm">{enrichment.summary}</p>
                  <dl className="grid gap-4 sm:grid-cols-2">
                    <Row label="Signals matched">
                      {enrichment.signals.length > 0 ? (
                        <span className="flex flex-wrap gap-1.5">
                          {enrichment.signals.map((signal) => (
                            <span
                              key={signal}
                              className="bg-secondary rounded-full px-2 py-0.5 font-mono text-xs"
                            >
                              {signal}
                            </span>
                          ))}
                        </span>
                      ) : (
                        "None"
                      )}
                    </Row>
                    <Row label="Indicators">
                      {enrichment.indicators.length > 0 ? (
                        <span className="flex flex-wrap gap-1.5">
                          {enrichment.indicators.map((indicator) => (
                            <span
                              key={indicator}
                              className="bg-secondary rounded-full px-2 py-0.5 font-mono text-xs"
                            >
                              {indicator}
                            </span>
                          ))}
                        </span>
                      ) : (
                        "None"
                      )}
                    </Row>
                  </dl>
                </>
              ) : (
                <p className="text-muted-foreground text-sm">
                  No enrichment is recorded for the source event.
                </p>
              )}
            </CardContent>
          </Card>
        </>
      ) : null}
    </div>
  );
}
