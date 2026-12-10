"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import { ChevronLeft, ChevronRight, Plus, Search, X } from "lucide-react";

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

type AppliedFilters = { severity: Severity | "all"; source: string; q: string };

export default function EventsPage() {
  const { user } = useAuth();
  const [offset, setOffset] = useState(0);
  const [page, setPage] = useState<EventListPage | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [qInput, setQInput] = useState("");
  const [sourceInput, setSourceInput] = useState("");
  const [applied, setApplied] = useState<AppliedFilters>({ severity: "all", source: "", q: "" });

  useEffect(() => {
    let cancelled = false;
    void listEvents(PAGE_SIZE, offset, {
      severity: applied.severity === "all" ? undefined : applied.severity,
      source: applied.source || undefined,
      q: applied.q || undefined,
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
    setApplied({ severity: applied.severity, source: sourceInput.trim(), q: qInput.trim() });
    setOffset(0);
    setPage(null);
    setLoading(true);
  }

  function applySeverity(option: Severity | "all") {
    setApplied((current) => ({ ...current, severity: option }));
    setOffset(0);
    setPage(null);
    setLoading(true);
  }

  function clearFilters() {
    setQInput("");
    setSourceInput("");
    setApplied({ severity: "all", source: "", q: "" });
    setOffset(0);
    setPage(null);
    setLoading(true);
  }

  const filtering = applied.severity !== "all" || applied.source !== "" || applied.q !== "";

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

      <div className="mx-auto grid w-full max-w-2xl gap-4">
        <form
          className="flex flex-wrap items-center justify-center gap-2"
          onSubmit={(formEvent) => {
            formEvent.preventDefault();
            applyFilters();
          }}
        >
          <div className="focus-within:ring-ring bg-card shadow-sm focus-within:shadow-md flex h-11 min-w-56 flex-1 items-center gap-2 rounded-full border border-input px-4 transition-shadow focus-within:ring-2">
            <Search className="text-muted-foreground size-4 shrink-0" />
            <label htmlFor="event-search" className="sr-only">
              Search events
            </label>
            <input
              id="event-search"
              className="placeholder:text-muted-foreground min-w-0 flex-1 bg-transparent text-sm outline-none"
              placeholder="Search by title, summary or external ID"
              value={qInput}
              onChange={(event) => setQInput(event.target.value)}
            />
            {qInput ? (
              <button
                type="button"
                aria-label="Clear search"
                onClick={() => setQInput("")}
                className="text-muted-foreground hover:text-foreground shrink-0 rounded-full p-1"
              >
                <X className="size-4" />
              </button>
            ) : null}
          </div>
          <Input
            id="source-filter"
            aria-label="Filter by source"
            className="bg-card h-11 w-44 shrink-0 rounded-full px-4 shadow-sm"
            placeholder="Source (e.g. guardduty)"
            value={sourceInput}
            onChange={(event) => setSourceInput(event.target.value)}
          />
          <Button type="submit" className="h-11 shrink-0 rounded-full px-5">
            <Search />
            Search
          </Button>
        </form>

        <div className="flex flex-wrap items-center justify-center gap-2" role="group" aria-label="Filter by severity">
          {SEVERITY_OPTIONS.map((option) => {
            const selected = applied.severity === option;
            return (
              <button
                key={option}
                type="button"
                aria-pressed={selected}
                onClick={() => applySeverity(option)}
                className={
                  selected
                    ? "bg-primary text-primary-foreground border-primary rounded-full border px-3.5 py-1.5 text-xs font-medium capitalize shadow-sm"
                    : "bg-card hover:bg-accent text-muted-foreground hover:text-accent-foreground rounded-full border border-input px-3.5 py-1.5 text-xs font-medium capitalize"
                }
              >
                {option === "all" ? "All severities" : option}
              </button>
            );
          })}
          {filtering ? (
            <button
              type="button"
              onClick={clearFilters}
              className="text-muted-foreground hover:text-foreground px-2 py-1.5 text-xs font-medium underline-offset-4 hover:underline"
            >
              Clear all
            </button>
          ) : null}
        </div>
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
