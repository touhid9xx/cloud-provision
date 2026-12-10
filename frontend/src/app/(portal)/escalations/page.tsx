"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import { ChevronLeft, ChevronRight } from "lucide-react";

import { SeverityBadge } from "@/components/events/severity-badge";
import { FindingStatusBadge } from "@/components/findings/status-badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent } from "@/components/ui/card";
import {
  listEscalations,
  moveEscalation,
  type Escalation,
  type EscalationListPage,
  type EscalationStatus,
} from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { describeApiError } from "@/lib/errors";
import { formatDateTime } from "@/lib/format";

const PAGE_SIZE = 10;

const STATUS_OPTIONS: EscalationStatus[] = ["open", "acknowledged", "closed"];

function shortId(id: string): string {
  return id.length > 13 ? `${id.slice(0, 8)}…` : id;
}

export default function EscalationsPage() {
  const { user } = useAuth();
  const [offset, setOffset] = useState(0);
  const [page, setPage] = useState<EscalationListPage | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [status, setStatus] = useState<EscalationStatus>("open");
  const [refreshKey, setRefreshKey] = useState(0);
  const [closingId, setClosingId] = useState<string | null>(null);
  const canAct = user?.role === "admin" || user?.role === "operator";

  useEffect(() => {
    let cancelled = false;
    void listEscalations(status, PAGE_SIZE, offset)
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
  }, [status, offset, refreshKey]);

  function applyStatus(next: EscalationStatus) {
    setStatus(next);
    setOffset(0);
    setPage(null);
    setLoading(true);
  }

  async function closeEscalation(escalation: Escalation) {
    setClosingId(escalation.id);
    setError(null);
    try {
      await moveEscalation(escalation.id, "closed");
      setRefreshKey((key) => key + 1);
    } catch (caught) {
      setError(describeApiError(caught));
    } finally {
      setClosingId(null);
    }
  }

  const total = page?.total ?? 0;
  const pageNumber = Math.floor(offset / PAGE_SIZE) + 1;
  const totalPages = Math.max(1, Math.ceil(total / PAGE_SIZE));

  return (
    <div className="grid gap-6">
      <div>
        <h1 className="text-2xl font-semibold tracking-tight">Escalations</h1>
        <p className="text-muted-foreground text-sm">
          Findings handed to a wider responder audience.
        </p>
      </div>

      <div className="flex flex-wrap justify-center gap-2" role="group" aria-label="Filter by status">
        {STATUS_OPTIONS.map((option) => {
          const selected = status === option;
          return (
            <button
              key={option}
              type="button"
              aria-pressed={selected}
              onClick={() => applyStatus(option)}
              className={
                selected
                  ? "bg-primary text-primary-foreground border-primary rounded-full border px-3.5 py-1.5 text-xs font-medium capitalize shadow-sm"
                  : "bg-card hover:bg-accent text-muted-foreground hover:text-accent-foreground rounded-full border border-input px-3.5 py-1.5 text-xs font-medium capitalize"
              }
            >
              {option}
            </button>
          );
        })}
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
        <p className="text-muted-foreground text-sm">Loading escalations…</p>
      ) : page && page.escalations.length === 0 ? (
        <Card>
          <CardContent className="text-muted-foreground py-8 text-center text-sm">
            No {status} escalations right now. Escalate a finding from its detail page.
          </CardContent>
        </Card>
      ) : (
        <>
          <ul className="grid gap-2">
            {page?.escalations.map((escalation) => (
              <li
                key={escalation.id}
                className="flex flex-wrap items-center justify-between gap-3 rounded-lg border px-4 py-3"
              >
                <div className="min-w-0">
                  <p className="font-medium">{escalation.reason}</p>
                  <p className="text-muted-foreground truncate text-xs">
                    <Link
                      href={`/findings/${escalation.finding_id}`}
                      className="text-primary underline-offset-4 hover:underline"
                    >
                      finding {shortId(escalation.finding_id)}
                    </Link>{" "}
                    · {formatDateTime(escalation.created_at)}
                    {escalation.resolved_at
                      ? ` · resolved ${formatDateTime(escalation.resolved_at)}`
                      : ""}
                  </p>
                </div>
                <div className="flex items-center gap-3">
                  <SeverityBadge severity={escalation.severity} />
                  <FindingStatusBadge status={escalation.status} />
                  {canAct && escalation.status !== "closed" ? (
                    <Button
                      variant="outline"
                      size="sm"
                      disabled={closingId === escalation.id}
                      onClick={() => closeEscalation(escalation)}
                    >
                      Close
                    </Button>
                  ) : null}
                </div>
              </li>
            ))}
          </ul>

          <div className="flex items-center justify-between">
            <p className="text-muted-foreground text-sm">
              Page {pageNumber} of {totalPages} · {total} escalation{total === 1 ? "" : "s"} total
            </p>
            <div className="flex gap-2">
              <Button
                variant="outline"
                size="sm"
                disabled={loading || offset === 0}
                onClick={() => {
                  setPage(null);
                  setLoading(true);
                  setOffset(Math.max(0, offset - PAGE_SIZE));
                }}
              >
                <ChevronLeft />
                Previous
              </Button>
              <Button
                variant="outline"
                size="sm"
                disabled={loading || offset + PAGE_SIZE >= total}
                onClick={() => {
                  setPage(null);
                  setLoading(true);
                  setOffset(offset + PAGE_SIZE);
                }}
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
