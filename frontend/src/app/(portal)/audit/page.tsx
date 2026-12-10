"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import { ChevronLeft, ChevronRight, ScrollText, ShieldAlert } from "lucide-react";

import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { listAudit, type AuditListPage } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { describeApiError } from "@/lib/errors";
import { formatDateTime } from "@/lib/format";

const PAGE_SIZE = 15;

function shortId(id: string): string {
  return id.length > 13 ? `${id.slice(0, 8)}…` : id;
}

function transitionLabel(details: Record<string, unknown>): string | null {
  const from = details.from_status;
  const to = details.to_status;
  if (typeof from === "string" && typeof to === "string") return `${from} → ${to}`;
  return null;
}

export default function AuditPage() {
  const { user } = useAuth();
  const [offset, setOffset] = useState(0);
  const [page, setPage] = useState<AuditListPage | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const isAdmin = user?.role === "admin";

  useEffect(() => {
    if (!isAdmin) return;
    let cancelled = false;
    void listAudit(PAGE_SIZE, offset)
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
  }, [isAdmin, offset]);

  if (!isAdmin) {
    return (
      <Card className="mx-auto max-w-md">
        <CardHeader className="items-center text-center">
          <ShieldAlert className="text-destructive size-8" />
          <CardTitle>Admins only</CardTitle>
          <CardDescription>The audit log is visible to administrators only.</CardDescription>
        </CardHeader>
      </Card>
    );
  }

  const total = page?.total ?? 0;
  const pageNumber = Math.floor(offset / PAGE_SIZE) + 1;
  const totalPages = Math.max(1, Math.ceil(total / PAGE_SIZE));

  return (
    <div className="grid gap-6">
      <div>
        <h1 className="flex items-center gap-2 text-2xl font-semibold tracking-tight">
          <ScrollText className="size-6" />
          Audit log
        </h1>
        <p className="text-muted-foreground text-sm">
          Accountability trail for triage actions, newest first.
        </p>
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
        <p className="text-muted-foreground text-sm">Loading audit entries…</p>
      ) : page && page.entries.length === 0 ? (
        <Card>
          <CardContent className="text-muted-foreground py-8 text-center text-sm">
            No audit entries yet. Triage actions will appear here.
          </CardContent>
        </Card>
      ) : (
        <>
          <Card>
            <CardContent>
              <table className="w-full text-sm">
                <thead>
                  <tr className="text-muted-foreground border-b text-left">
                    <th className="py-2 pr-4 font-medium">Time</th>
                    <th className="py-2 pr-4 font-medium">Action</th>
                    <th className="py-2 pr-4 font-medium">Subject</th>
                    <th className="py-2 pr-4 font-medium">Transition</th>
                    <th className="py-2 font-medium">Actor</th>
                  </tr>
                </thead>
                <tbody>
                  {page?.entries.map((entry) => {
                    const transition = transitionLabel(entry.details);
                    return (
                      <tr key={entry.id} className="border-b last:border-0">
                        <td className="py-2.5 pr-4 whitespace-nowrap">
                          {formatDateTime(entry.created_at)}
                        </td>
                        <td className="py-2.5 pr-4 font-mono text-xs whitespace-nowrap">
                          {entry.action}
                        </td>
                        <td className="py-2.5 pr-4">
                          {entry.subject_type === "finding" ? (
                            <Link
                              href={`/findings/${entry.subject_id}`}
                              className="text-primary font-medium underline-offset-4 hover:underline"
                            >
                              finding {shortId(entry.subject_id)}
                            </Link>
                          ) : (
                            <span>
                              {entry.subject_type} {shortId(entry.subject_id)}
                            </span>
                          )}
                        </td>
                        <td className="text-muted-foreground py-2.5 pr-4 whitespace-nowrap">
                          {transition ?? "—"}
                        </td>
                        <td
                          className="text-muted-foreground py-2.5 font-mono text-xs"
                          title={entry.actor_id}
                        >
                          {shortId(entry.actor_id)}
                        </td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </CardContent>
          </Card>

          <div className="flex items-center justify-between">
            <p className="text-muted-foreground text-sm">
              Page {pageNumber} of {totalPages} · {total} entr{total === 1 ? "y" : "ies"} total
            </p>
            <div className="flex gap-2">
              <Button
                variant="outline"
                size="sm"
                disabled={loading || offset === 0}
                onClick={() => setOffset(Math.max(0, offset - PAGE_SIZE))}
              >
                <ChevronLeft />
                Previous
              </Button>
              <Button
                variant="outline"
                size="sm"
                disabled={loading || offset + PAGE_SIZE >= total}
                onClick={() => setOffset(offset + PAGE_SIZE)}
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
