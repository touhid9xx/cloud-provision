"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import { ChevronLeft, ChevronRight, Plus } from "lucide-react";

import { SeverityBadge } from "@/components/events/severity-badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { listEvents, type EventListPage, type Severity } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { describeApiError } from "@/lib/errors";
import { formatDateTime } from "@/lib/format";

const PAGE_SIZE = 10;

const SEVERITY_OPTIONS: Array<Severity | "all"> = ["all", "critical", "high", "medium", "low", "info"];

const selectClasses =
  "flex h-9 w-full min-w-0 rounded-md border border-input bg-transparent px-3 py-1 text-sm shadow-sm focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring";

type AppliedFilters = { severity: Severity | "all"; source: string };

export default function EventsPage() {
  const { user } = useAuth();
  const [offset, setOffset] = useState(0);
  const [page, setPage] = useState<EventListPage | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [severitySelect, setSeveritySelect] = useState<Severity | "all">("all");
  const [sourceInput, setSourceInput] = useState("");
  const [applied, setApplied] = useState<AppliedFilters>({ severity: "all", source: "" });

  useEffect(() => {
    let cancelled = false;
    void listEvents(PAGE_SIZE, offset, {
      severity: applied.severity === "all" ? undefined : applied.severity,
      source: applied.source || undefined,
    })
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
  }, [offset, applied]);

  function goToPage(newOffset: number) {
    setOffset(newOffset);
    setPage(null);
    setLoading(true);
  }

  function applyFilters() {
    setApplied({ severity: severitySelect, source: sourceInput.trim() });
    setOffset(0);
    setPage(null);
    setLoading(true);
  }

  function clearFilters() {
    setSeveritySelect("all");
    setSourceInput("");
    setApplied({ severity: "all", source: "" });
    setOffset(0);
    setPage(null);
    setLoading(true);
  }

  const filtering = applied.severity !== "all" || applied.source !== "";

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

      <form
        className="flex flex-wrap items-end gap-3"
        onSubmit={(formEvent) => {
          formEvent.preventDefault();
          applyFilters();
        }}
      >
        <div className="grid gap-1.5">
          <label htmlFor="severity-filter" className="text-sm font-medium">
            Severity
          </label>
          <select
            id="severity-filter"
            className={`${selectClasses} w-40`}
            value={severitySelect}
            onChange={(event) => setSeveritySelect(event.target.value as Severity | "all")}
          >
            {SEVERITY_OPTIONS.map((option) => (
              <option key={option} value={option}>
                {option === "all" ? "All severities" : option}
              </option>
            ))}
          </select>
        </div>
        <div className="grid gap-1.5">
          <label htmlFor="source-filter" className="text-sm font-medium">
            Source
          </label>
          <Input
            id="source-filter"
            className="w-48"
            placeholder="guardduty"
            value={sourceInput}
            onChange={(event) => setSourceInput(event.target.value)}
          />
        </div>
        <Button type="submit" variant="outline">
          Filter
        </Button>
        {filtering ? (
          <Button type="button" variant="ghost" onClick={clearFilters}>
            Clear filters
          </Button>
        ) : null}
      </form>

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
            {filtering ? "No events match these filters." : "No events received yet."}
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
