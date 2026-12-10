"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import { useParams } from "next/navigation";
import { ArrowLeft, Loader2, Sparkles } from "lucide-react";

import { RiskScoreBar } from "@/components/enrichment/risk-score";
import { SeverityBadge } from "@/components/events/severity-badge";
import { FindingStatusBadge } from "@/components/findings/status-badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import {
  ApiError,
  getAdvisory,
  getEnrichment,
  getEvent,
  triggerEnrichment,
  type AdvisorySuggestion,
  type Enrichment,
  type Finding,
  type SecurityEvent,
} from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { describeApiError } from "@/lib/errors";
import { formatDateTime } from "@/lib/format";

type EnrichState =
  | { kind: "loading" }
  | { kind: "ready"; enrichment: Enrichment; finding: Finding | null }
  | { kind: "missing" }
  | { kind: "error"; message: string };

function Row({ label, children }: { label: string; children: React.ReactNode }) {
  return (
    <div>
      <dt className="text-muted-foreground text-xs font-medium tracking-wide uppercase">
        {label}
      </dt>
      <dd className="mt-1 text-sm">{children}</dd>
    </div>
  );
}

export default function EventDetailPage() {
  const params = useParams<{ id: string }>();
  const { user } = useAuth();
  const [event, setEvent] = useState<SecurityEvent | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [enrichState, setEnrichState] = useState<EnrichState>({ kind: "loading" });
  const [triggering, setTriggering] = useState(false);
  const [advisory, setAdvisory] = useState<AdvisorySuggestion | null>(null);
  const [advisoryBusy, setAdvisoryBusy] = useState(false);
  const [advisoryNote, setAdvisoryNote] = useState<string | null>(null);
  const canEnrich = user?.role === "admin" || user?.role === "operator";

  useEffect(() => {
    let cancelled = false;
    void getEvent(params.id)
      .then((result) => {
        if (!cancelled) setEvent(result);
      })
      .catch((caught: unknown) => {
        if (!cancelled) setError(describeApiError(caught));
      })
      .finally(() => {
        if (!cancelled) setLoading(false);
      });
    return () => {
      cancelled = true;
    };
  }, [params.id]);

  useEffect(() => {
    let cancelled = false;
    void getEnrichment(params.id)
      .then((result) => {
        if (!cancelled) {
          setEnrichState({
            kind: "ready",
            enrichment: result.enrichment,
            finding: result.finding,
          });
        }
      })
      .catch((caught: unknown) => {
        if (cancelled) return;
        if (caught instanceof ApiError && caught.code === "resource_not_found") {
          setEnrichState({ kind: "missing" });
        } else {
          setEnrichState({ kind: "error", message: describeApiError(caught) });
        }
      });
    return () => {
      cancelled = true;
    };
  }, [params.id]);

  async function askAdvisor() {
    setAdvisoryBusy(true);
    setAdvisoryNote(null);
    try {
      setAdvisory(await getAdvisory(params.id));
    } catch (caught) {
      if (caught instanceof ApiError && caught.code === "advisory_unavailable") {
        setAdvisoryNote(
          "The advisory LLM is unavailable right now (disabled or upstream error) — deterministic enrichment above still stands.",
        );
        setAdvisory(null);
      } else {
        setAdvisoryNote(describeApiError(caught));
      }
    } finally {
      setAdvisoryBusy(false);
    }
  }

  async function enrichNow() {
    setTriggering(true);
    try {
      const result = await triggerEnrichment(params.id);
      setEnrichState({
        kind: "ready",
        enrichment: result.enrichment,
        finding: result.finding,
      });
      setEvent((current) => (current ? { ...current, status: "enriched" } : current));
    } catch (caught) {
      setEnrichState({ kind: "error", message: describeApiError(caught) });
    } finally {
      setTriggering(false);
    }
  }

  return (
    <div className="grid gap-6">
      <Link
        href="/events"
        className="text-muted-foreground hover:text-foreground flex w-fit items-center gap-1.5 text-sm"
      >
        <ArrowLeft className="size-4" />
        All events
      </Link>

      {loading ? <p className="text-muted-foreground text-sm">Loading event…</p> : null}

      {error ? (
        <p
          role="alert"
          className="border-destructive/40 bg-destructive/10 text-destructive rounded-md border px-3 py-2 text-sm"
        >
          {error}
        </p>
      ) : null}

      {event ? (
        <>
          <Card>
            <CardHeader>
              <CardTitle className="flex flex-wrap items-center gap-3 text-xl">
                {event.title}
                <SeverityBadge severity={event.severity} />
              </CardTitle>
            </CardHeader>
            <CardContent>
              <dl className="grid gap-4 sm:grid-cols-2">
                <Row label="Source">{event.source}</Row>
                <Row label="External ID">
                  <span className="font-mono text-xs">{event.external_id}</span>
                </Row>
                <Row label="Event type">{event.event_type}</Row>
                <Row label="Status">{event.status}</Row>
                <Row label="Occurred">{formatDateTime(event.occurred_at)}</Row>
                <Row label="Received">{formatDateTime(event.received_at)}</Row>
                <div className="sm:col-span-2">
                  <Row label="Tenant">
                    <span className="font-mono text-xs break-all">{event.tenant_id}</span>
                  </Row>
                </div>
                {event.summary ? (
                  <div className="sm:col-span-2">
                    <Row label="Summary">{event.summary}</Row>
                  </div>
                ) : null}
              </dl>
            </CardContent>
          </Card>

          <Card>
            <CardHeader>
              <CardTitle className="text-base">Enrichment</CardTitle>
            </CardHeader>
            <CardContent className="grid gap-4">
              {enrichState.kind === "loading" ? (
                <p className="text-muted-foreground text-sm">Loading enrichment…</p>
              ) : enrichState.kind === "error" ? (
                <p
                  role="alert"
                  className="border-destructive/40 bg-destructive/10 text-destructive rounded-md border px-3 py-2 text-sm"
                >
                  {enrichState.message}
                </p>
              ) : enrichState.kind === "ready" ? (
                <>
                  <RiskScoreBar score={enrichState.enrichment.risk_score} />
                  <p className="text-sm">{enrichState.enrichment.summary}</p>
                  <dl className="grid gap-4 sm:grid-cols-2">
                    <Row label="Signals matched">
                      {enrichState.enrichment.signals.length > 0 ? (
                        <span className="flex flex-wrap gap-1.5">
                          {enrichState.enrichment.signals.map((signal) => (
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
                      {enrichState.enrichment.indicators.length > 0 ? (
                        <span className="flex flex-wrap gap-1.5">
                          {enrichState.enrichment.indicators.map((indicator) => (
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
                  {enrichState.finding ? (
                    <div className="flex flex-wrap items-center gap-3 text-sm">
                      <span className="text-muted-foreground">Finding:</span>
                      <Link
                        href={`/findings/${enrichState.finding.id}`}
                        className="text-primary font-medium underline-offset-4 hover:underline"
                      >
                        {enrichState.finding.title}
                      </Link>
                      <SeverityBadge severity={enrichState.finding.severity} />
                      <FindingStatusBadge status={enrichState.finding.status} />
                    </div>
                  ) : (
                    <p className="text-muted-foreground text-sm">
                      No finding — the risk score stayed below the threshold.
                    </p>
                  )}
                  <div className="grid gap-2 border-t pt-3">
                    {advisory ? (
                      <>
                        <div className="bg-secondary/50 rounded-md p-3 text-sm whitespace-pre-wrap">
                          {advisory.suggestion}
                        </div>
                        <p className="text-muted-foreground flex items-center justify-between text-xs">
                          <span>
                            Model: <span className="font-mono">{advisory.model}</span>
                          </span>
                          <button
                            type="button"
                            className="text-primary font-medium underline-offset-4 hover:underline"
                            onClick={askAdvisor}
                            disabled={advisoryBusy}
                          >
                            Ask again
                          </button>
                        </p>
                      </>
                    ) : (
                      <div className="flex flex-wrap items-center gap-3">
                        <Button
                          variant="outline"
                          size="sm"
                          onClick={askAdvisor}
                          disabled={advisoryBusy}
                        >
                          {advisoryBusy ? (
                            <Loader2 className="animate-spin" />
                          ) : (
                            <Sparkles />
                          )}
                          Ask the advisory LLM
                        </Button>
                        {advisoryNote ? (
                          <span className="text-muted-foreground text-xs">{advisoryNote}</span>
                        ) : (
                          <span className="text-muted-foreground text-xs">
                            Optional second opinion; never blocks triage.
                          </span>
                        )}
                      </div>
                    )}
                  </div>
                </>
              ) : (
                <div className="grid gap-3">
                  <p className="text-muted-foreground text-sm">
                    This event has not been enriched yet.
                  </p>
                  {canEnrich ? (
                    <Button className="w-fit" onClick={enrichNow} disabled={triggering}>
                      {triggering ? <Loader2 className="animate-spin" /> : <Sparkles />}
                      {triggering ? "Enriching…" : "Enrich now"}
                    </Button>
                  ) : null}
                </div>
              )}
            </CardContent>
          </Card>

          <Card>
            <CardHeader>
              <CardTitle className="text-base">Producer payload</CardTitle>
            </CardHeader>
            <CardContent>
              <pre className="bg-secondary/50 overflow-x-auto rounded-md p-4 text-xs">
                {JSON.stringify(event.payload, null, 2)}
              </pre>
            </CardContent>
          </Card>
        </>
      ) : null}
    </div>
  );
}
