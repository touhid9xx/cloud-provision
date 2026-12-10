"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import { Activity, CalendarDays, Gauge, Mail, Package, ShieldAlert } from "lucide-react";

import { SeverityBadge } from "@/components/events/severity-badge";
import { Badge } from "@/components/ui/badge";
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from "@/components/ui/card";
import { RequestStatusBadge } from "@/components/provisioning/status-badge";
import {
  listEvents,
  listFindings,
  listProvisioningRequests,
  type Finding,
  type ProvisioningRequest,
  type SecurityEvent,
  type Severity,
} from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { describeApiError } from "@/lib/errors";
import { formatDateTime } from "@/lib/format";

const SEVERITY_ORDER: Severity[] = ["critical", "high", "medium", "low", "info"];

const SEVERITY_BAR: Record<Severity, string> = {
  critical: "bg-red-700",
  high: "bg-red-500",
  medium: "bg-amber-500",
  low: "bg-stone-400",
  info: "bg-stone-300",
};

export default function DashboardPage() {
  const { user } = useAuth();
  const [recent, setRecent] = useState<SecurityEvent[] | null>(null);
  const [total, setTotal] = useState<number | null>(null);
  const [mix, setMix] = useState<Record<Severity, number> | null>(null);
  const [mixFetched, setMixFetched] = useState(0);
  const [error, setError] = useState<string | null>(null);
  const [openFindings, setOpenFindings] = useState<Finding[] | null>(null);
  const [openTotal, setOpenTotal] = useState<number | null>(null);
  const [findingsError, setFindingsError] = useState<string | null>(null);
  const [pendingRequests, setPendingRequests] = useState<ProvisioningRequest[] | null>(null);
  const [pendingTotal, setPendingTotal] = useState<number | null>(null);
  const [executedTotal, setExecutedTotal] = useState<number | null>(null);
  const [requestsError, setRequestsError] = useState<string | null>(null);

  useEffect(() => {
    let cancelled = false;
    void listEvents(200, 0)
      .then((page) => {
        if (cancelled) return;
        setRecent(page.events.slice(0, 5));
        setTotal(page.total);
        const counts: Record<Severity, number> = {
          critical: 0,
          high: 0,
          medium: 0,
          low: 0,
          info: 0,
        };
        for (const event of page.events) {
          counts[event.severity] += 1;
        }
        setMix(counts);
        setMixFetched(page.events.length);
      })
      .catch((caught: unknown) => {
        if (!cancelled) setError(describeApiError(caught));
      });
    return () => {
      cancelled = true;
    };
  }, []);

  useEffect(() => {
    let cancelled = false;
    void listProvisioningRequests("pending_approval", 3, 0)
      .then((page) => {
        if (cancelled) return;
        setPendingRequests(page.requests);
        setPendingTotal(page.total);
      })
      .catch((caught: unknown) => {
        if (!cancelled) setRequestsError(describeApiError(caught));
      });
    void listProvisioningRequests("executed", 1, 0)
      .then((page) => {
        if (!cancelled) setExecutedTotal(page.total);
      })
      .catch(() => undefined);
    return () => {
      cancelled = true;
    };
  }, []);

  useEffect(() => {
    let cancelled = false;
    void listFindings("open", 3, 0)
      .then((page) => {
        if (cancelled) return;
        setOpenFindings(page.findings);
        setOpenTotal(page.total);
      })
      .catch((caught: unknown) => {
        if (!cancelled) setFindingsError(describeApiError(caught));
      });
    return () => {
      cancelled = true;
    };
  }, []);

  if (!user) {
    return null;
  }

  return (
    <div className="grid gap-6">
      <div>
        <h1 className="text-2xl font-semibold tracking-tight">Dashboard</h1>
        <p className="text-muted-foreground text-sm">
          Signed in as {user.email} with the {user.role} role.
        </p>
      </div>

      <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
        <Card>
          <CardHeader>
            <CardTitle className="flex items-center gap-2 text-base">
              <Mail className="size-4" />
              Account
            </CardTitle>
            <CardDescription>Your portal identity</CardDescription>
          </CardHeader>
          <CardContent className="grid gap-2 text-sm">
            <p className="flex items-center justify-between gap-2">
              <span className="text-muted-foreground">Email</span>
              <span className="font-medium">{user.email}</span>
            </p>
            <p className="flex items-center justify-between gap-2">
              <span className="text-muted-foreground">Role</span>
              <Badge variant={user.role === "admin" ? "default" : "secondary"}>{user.role}</Badge>
            </p>
            <p className="flex items-center justify-between gap-2">
              <span className="text-muted-foreground">Status</span>
              <span className="font-medium">{user.is_active ? "Active" : "Disabled"}</span>
            </p>
            <p className="flex items-center justify-between gap-2">
              <span className="flex items-center gap-1.5 text-muted-foreground">
                <CalendarDays className="size-3.5" />
                Member since
              </span>
              <span className="font-medium">{formatDateTime(user.created_at)}</span>
            </p>
          </CardContent>
        </Card>

        <Card>
          <CardHeader>
            <CardTitle className="flex items-center gap-2 text-base">
              <Activity className="size-4" />
              Recent events
            </CardTitle>
            <CardDescription>
              {total === null ? "Ingestion pipeline" : `${total} received in total`}
            </CardDescription>
          </CardHeader>
          <CardContent className="grid gap-3 text-sm">
            {error ? (
              <p role="alert" className="text-destructive">
                {error}
              </p>
            ) : recent === null ? (
              <p className="text-muted-foreground">Loading events…</p>
            ) : recent.length === 0 ? (
              <p className="text-muted-foreground">
                No events received yet.{" "}
                {user.role === "viewer" ? (
                  "Ask an admin or operator to ingest one."
                ) : (
                  <Link
                    href="/events/new"
                    className="text-primary font-medium underline-offset-4 hover:underline"
                  >
                    Ingest the first one
                  </Link>
                )}
              </p>
            ) : (
              <>
                <ul className="grid gap-2.5">
                  {recent.map((event) => (
                    <li key={event.id} className="flex items-center justify-between gap-2">
                      <Link
                        href={`/events/${event.id}`}
                        className="min-w-0 truncate font-medium underline-offset-4 hover:underline"
                      >
                        {event.title}
                      </Link>
                      <SeverityBadge severity={event.severity} />
                    </li>
                  ))}
                </ul>
                <Link
                  href="/events"
                  className="text-primary text-sm font-medium underline-offset-4 hover:underline"
                >
                  View all events
                </Link>
              </>
            )}
          </CardContent>
        </Card>

        <Card>
          <CardHeader>
            <CardTitle className="flex items-center gap-2 text-base">
              <ShieldAlert className="size-4" />
              Open findings
            </CardTitle>
            <CardDescription>
              {openTotal === null
                ? "Potential incidents awaiting triage"
                : `${openTotal} awaiting triage`}
            </CardDescription>
          </CardHeader>
          <CardContent className="grid gap-3 text-sm">
            {findingsError ? (
              <p role="alert" className="text-destructive">
                {findingsError}
              </p>
            ) : openFindings === null ? (
              <p className="text-muted-foreground">Loading findings…</p>
            ) : openFindings.length === 0 ? (
              <p className="text-muted-foreground">Nothing is awaiting triage.</p>
            ) : (
              <>
                <ul className="grid gap-2.5">
                  {openFindings.map((finding) => (
                    <li key={finding.id} className="flex items-center justify-between gap-2">
                      <Link
                        href={`/findings/${finding.id}`}
                        className="min-w-0 truncate font-medium underline-offset-4 hover:underline"
                      >
                        {finding.title}
                      </Link>
                      <SeverityBadge severity={finding.severity} />
                    </li>
                  ))}
                </ul>
                <Link
                  href="/findings"
                  className="text-primary text-sm font-medium underline-offset-4 hover:underline"
                >
                  View all findings
                </Link>
              </>
            )}
          </CardContent>
        </Card>

        <Card>
          <CardHeader>
            <CardTitle className="flex items-center gap-2 text-base">
              <Package className="size-4" />
              Provisioning
            </CardTitle>
            <CardDescription>
              {pendingTotal === null
                ? "Requests awaiting approval"
                : executedTotal === null
                  ? `${pendingTotal} awaiting approval`
                  : `${pendingTotal} awaiting approval · ${executedTotal} executed`}
            </CardDescription>
          </CardHeader>
          <CardContent className="grid gap-3 text-sm">
            {requestsError ? (
              <p role="alert" className="text-destructive">
                {requestsError}
              </p>
            ) : pendingRequests === null ? (
              <p className="text-muted-foreground">Loading requests…</p>
            ) : pendingRequests.length === 0 ? (
              <p className="text-muted-foreground">
                No requests awaiting approval.{" "}
                <Link
                  href="/provisioning/new"
                  className="text-primary font-medium underline-offset-4 hover:underline"
                >
                  Submit one
                </Link>
                .
              </p>
            ) : (
              <>
                <ul className="grid gap-2.5">
                  {pendingRequests.map((request) => (
                    <li key={request.id} className="flex items-center justify-between gap-2">
                      <Link
                        href={`/provisioning/${request.id}`}
                        className="min-w-0 truncate font-medium underline-offset-4 hover:underline"
                      >
                        {request.name}
                      </Link>
                      <span className="flex items-center gap-2">
                        <span className="text-muted-foreground text-xs">
                          {request.resource_type}
                        </span>
                        <RequestStatusBadge status={request.status} />
                      </span>
                    </li>
                  ))}
                </ul>
                <Link
                  href="/provisioning"
                  className="text-primary text-sm font-medium underline-offset-4 hover:underline"
                >
                  View all requests
                </Link>
              </>
            )}
          </CardContent>
        </Card>
      </div>

      <Card>
        <CardHeader>
          <CardTitle className="flex items-center gap-2 text-base">
            <Gauge className="size-4" />
            Severity mix
          </CardTitle>
          <CardDescription>
            {mix === null
              ? "Across the latest received events"
              : `Across the latest ${mixFetched} of ${total ?? 0} received events`}
          </CardDescription>
        </CardHeader>
        <CardContent className="grid gap-2.5">
          {mix === null ? (
            <p className="text-muted-foreground text-sm">Loading events…</p>
          ) : mixFetched === 0 ? (
            <p className="text-muted-foreground text-sm">No events to summarise yet.</p>
          ) : (
            SEVERITY_ORDER.map((severity) => {
              const count = mix[severity];
              const percent = Math.round((count / mixFetched) * 100);
              return (
                <div key={severity} className="flex items-center gap-3 text-sm">
                  <span className="w-16 capitalize">{severity}</span>
                  <div className="bg-secondary h-2.5 flex-1 overflow-hidden rounded-full">
                    <div
                      className={`${SEVERITY_BAR[severity]} h-full` }
                      style={{ width: `${percent}%` }}
                    />
                  </div>
                  <span className="text-muted-foreground w-20 text-right tabular-nums">
                    {count} ({percent}%)
                  </span>
                </div>
              );
            })
          )}
        </CardContent>
      </Card>
    </div>
  );
}
