"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import { useParams } from "next/navigation";
import { ArrowLeft } from "lucide-react";

import { SeverityBadge } from "@/components/events/severity-badge";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { getEvent, type SecurityEvent } from "@/lib/api";
import { describeApiError } from "@/lib/errors";
import { formatDateTime } from "@/lib/format";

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
  const [event, setEvent] = useState<SecurityEvent | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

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
