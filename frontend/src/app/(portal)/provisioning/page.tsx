"use client";

import { useEffect, useState, type FormEvent } from "react";
import Link from "next/link";
import { ChevronLeft, ChevronRight, Plus, Search, X } from "lucide-react";

import { RequestStatusBadge } from "@/components/provisioning/status-badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent } from "@/components/ui/card";
import {
  listProvisioningRequests,
  type ProvisioningListPage,
  type RequestStatus,
} from "@/lib/api";
import { describeApiError } from "@/lib/errors";
import { formatDateTime } from "@/lib/format";

const PAGE_SIZE = 10;

const STATUS_OPTIONS: Array<{ value: RequestStatus; label: string }> = [
  { value: "pending_approval", label: "Pending approval" },
  { value: "approved", label: "Approved" },
  { value: "executing", label: "Executing" },
  { value: "executed", label: "Executed" },
  { value: "rejected", label: "Rejected" },
  { value: "failed", label: "Failed" },
];

type AppliedFilters = { status: RequestStatus; q: string };

export default function ProvisioningPage() {
  const [offset, setOffset] = useState(0);
  const [page, setPage] = useState<ProvisioningListPage | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [qInput, setQInput] = useState("");
  const [applied, setApplied] = useState<AppliedFilters>({
    status: "pending_approval",
    q: "",
  });

  useEffect(() => {
    let cancelled = false;
    void listProvisioningRequests(applied.status, PAGE_SIZE, offset, applied.q || undefined)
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

  function applyStatus(status: RequestStatus) {
    setApplied((current) => ({ ...current, status }));
    setOffset(0);
    setPage(null);
    setLoading(true);
  }

  function applySearch(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setApplied((current) => ({ ...current, q: qInput.trim() }));
    setOffset(0);
    setPage(null);
    setLoading(true);
  }

  const total = page?.total ?? 0;
  const pageNumber = Math.floor(offset / PAGE_SIZE) + 1;
  const totalPages = Math.max(1, Math.ceil(total / PAGE_SIZE));

  return (
    <div className="grid gap-6">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <h1 className="text-2xl font-semibold tracking-tight">Provisioning requests</h1>
          <p className="text-muted-foreground text-sm">
            Self-service asks and their approval state. Nothing executes until an admin approves.
          </p>
        </div>
        <Button asChild>
          <Link href="/provisioning/new">
            <Plus />
            New request
          </Link>
        </Button>
      </div>

      <div className="mx-auto grid w-full max-w-2xl gap-4">
        <form
          className="flex items-center justify-center gap-2"
          onSubmit={applySearch}
          role="search"
        >
          <div className="focus-within:ring-ring bg-card shadow-sm focus-within:shadow-md flex h-11 min-w-56 flex-1 items-center gap-2 rounded-full border border-input px-4 transition-shadow focus-within:ring-2">
            <Search className="text-muted-foreground size-4 shrink-0" />
            <label htmlFor="request-search" className="sr-only">
              Search requests
            </label>
            <input
              id="request-search"
              className="placeholder:text-muted-foreground min-w-0 flex-1 bg-transparent text-sm outline-none"
              placeholder="Search by name, type or region"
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
          <Button type="submit" className="h-11 shrink-0 rounded-full px-5">
            <Search />
            Search
          </Button>
        </form>

        <div
          className="flex flex-wrap items-center justify-center gap-2"
          role="group"
          aria-label="Filter by status"
        >
          {STATUS_OPTIONS.map((option) => {
            const selected = applied.status === option.value;
            return (
              <button
                key={option.value}
                type="button"
                aria-pressed={selected}
                onClick={() => applyStatus(option.value)}
                className={
                  selected
                    ? "bg-primary text-primary-foreground border-primary rounded-full border px-3.5 py-1.5 text-xs font-medium shadow-sm"
                    : "bg-card hover:bg-accent text-muted-foreground hover:text-accent-foreground rounded-full border border-input px-3.5 py-1.5 text-xs font-medium"
                }
              >
                {option.label}
              </button>
            );
          })}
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
        <p className="text-muted-foreground text-sm">Loading requests…</p>
      ) : page && page.requests.length === 0 ? (
        <Card>
          <CardContent className="text-muted-foreground py-8 text-center text-sm">
            {applied.q
              ? "No requests match this search."
              : `No ${applied.status.replace("_", " ")} requests.`}{" "}
            <Link
              href="/provisioning/new"
              className="text-primary font-medium underline-offset-4 hover:underline"
            >
              Submit one
            </Link>
            .
          </CardContent>
        </Card>
      ) : (
        <>
          <ul className="grid gap-2">
            {page?.requests.map((request) => (
              <li
                key={request.id}
                className="flex flex-wrap items-center justify-between gap-3 rounded-lg border px-4 py-3"
              >
                <div className="min-w-0">
                  <Link
                    href={`/provisioning/${request.id}`}
                    className="hover:text-primary font-medium underline-offset-4 hover:underline"
                  >
                    {request.name}
                  </Link>
                  <p className="text-muted-foreground truncate text-xs">
                    {request.resource_type} · {request.region} · $
                    {request.estimated_monthly_cost_dollars.toFixed(2)}/mo
                  </p>
                </div>
                <div className="flex items-center gap-3">
                  <span className="text-muted-foreground text-xs">
                    {formatDateTime(request.created_at)}
                  </span>
                  <RequestStatusBadge status={request.status} />
                </div>
              </li>
            ))}
          </ul>

          <div className="flex items-center justify-between">
            <p className="text-muted-foreground text-sm">
              Page {pageNumber} of {totalPages} · {total} request{total === 1 ? "" : "s"} total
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
