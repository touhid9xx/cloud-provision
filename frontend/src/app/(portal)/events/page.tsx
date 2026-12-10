"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import { ChevronLeft, ChevronRight, Plus } from "lucide-react";

import { SeverityBadge } from "@/components/events/severity-badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent } from "@/components/ui/card";
import { listEvents, type EventListPage } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { describeApiError } from "@/lib/errors";
import { formatDateTime } from "@/lib/format";

const PAGE_SIZE = 10;

export default function EventsPage() {
  const { user } = useAuth();
  const [offset, setOffset] = useState(0);
  const [page, setPage] = useState<EventListPage | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let cancelled = false;
    void listEvents(PAGE_SIZE, offset)
      .then((result) => {
        if (cancelled) return;
        setPage(result);
        setError(null);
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
  }, [offset]);

  function goToPage(newOffset: number) {
    setOffset(newOffset);
    setPage(null);
    setLoading(true);
  }

  const canIngest = user?.role === "admin" || user?.role === "operator";
  const total = page?.total ?? 0;
  const pageNumber = Math.floor(offset / PAGE_SIZE) + 1;
  const totalPages = Math.max(1, Math.ceil(total / PAGE_SIZE));

  return (
    <div className="grid gap-6">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <h1 className="text-2xl font-semibold tracking-tight">Events</h1>
          <p className="text-muted-foreground text-sm">Received security events, newest first.</p>
        </div>
        {canIngest ? (
          <Button asChild>
            <Link href="/events/new">
              <Plus />
              Ingest event
            </Link>
          </Button>
        ) : null}
      </div>

      {error ? (
        <p
          role="alert"
          className="border-destructive/40 bg-destructive/10 text-destructive rounded-md border px-3 py-2 text-sm"
        >
          {error}
        </p>
      ) : null}

      {loading ? (
        <p className="text-muted-foreground text-sm">Loading events…</p>
      ) : page && page.events.length === 0 ? (
        <Card>
          <CardContent className="text-muted-foreground py-8 text-center text-sm">
            No events received yet.
            {canIngest ? (
              <>
                {" "}
                <Link
                  href="/events/new"
                  className="text-primary font-medium underline-offset-4 hover:underline"
                >
                  Ingest the first one
                </Link>
                .
              </>
            ) : null}
          </CardContent>
        </Card>
      ) : (
        <>
          <ul className="grid gap-2">
            {page?.events.map((event) => (
              <li
                key={event.id}
                className="flex flex-wrap items-center justify-between gap-3 rounded-lg border px-4 py-3"
              >
                <div className="min-w-0">
                  <Link
                    href={`/events/${event.id}`}
                    className="hover:text-primary font-medium underline-offset-4 hover:underline"
                  >
                    {event.title}
                  </Link>
                  <p className="text-muted-foreground truncate text-xs">
                    {event.source} · {event.event_type} ·{" "}
                    <span className="font-mono">{event.external_id}</span>
                  </p>
                </div>
                <div className="flex items-center gap-3">
                  <span className="text-muted-foreground text-xs">
                    {formatDateTime(event.occurred_at)}
                  </span>
                  <SeverityBadge severity={event.severity} />
                </div>
              </li>
            ))}
          </ul>

          <div className="flex items-center justify-between">
            <p className="text-muted-foreground text-sm">
              Page {pageNumber} of {totalPages} · {total} event{total === 1 ? "" : "s"} total
            </p>
            <div className="flex gap-2">
              <Button
                variant="outline"
                size="sm"
                disabled={loading || offset === 0}
                onClick={() => goToPage(Math.max(0, offset - PAGE_SIZE))}
              >
                <ChevronLeft />
                Previous
              </Button>
              <Button
                variant="outline"
                size="sm"
                disabled={loading || offset + PAGE_SIZE >= total}
                onClick={() => goToPage(offset + PAGE_SIZE)}
              >
                Next
                <ChevronRight />
              </Button>
            </div>
          </div>
        </>
      )}
    </div>
  );
}
