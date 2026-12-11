"use client";

import { useEffect, useState, type ReactNode } from "react";
import Link from "next/link";
import { useParams } from "next/navigation";
import { Archive, ArrowLeft, Check, Loader2, Rocket } from "lucide-react";

import { RequestStatusBadge } from "@/components/provisioning/status-badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import {
  decideProvisioningRequest,
  executeProvisioningRequest,
  getProvisioningRequest,
  type ProvisioningRequest,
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

type Decision = "approved" | "rejected";

export default function ProvisioningRequestDetailPage() {
  const params = useParams<{ id: string }>();
  const { user } = useAuth();
  const [request, setRequest] = useState<ProvisioningRequest | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [pending, setPending] = useState<Decision | null>(null);
  const [decideError, setDecideError] = useState<string | null>(null);
  const [executing, setExecuting] = useState(false);
  const [execError, setExecError] = useState<string | null>(null);
  const isAdmin = user?.role === "admin";

  useEffect(() => {
    let cancelled = false;
    void getProvisioningRequest(params.id)
      .then((result) => {
        if (!cancelled) setRequest(result);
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

  async function executeNow() {
    if (!request) return;
    setExecuting(true);
    setExecError(null);
    try {
      setRequest(await executeProvisioningRequest(request.id));
    } catch (caught) {
      setExecError(describeApiError(caught));
    } finally {
      setExecuting(false);
    }
  }

  async function decide(decision: Decision) {
    if (!request) return;
    setPending(decision);
    setDecideError(null);
    try {
      setRequest(await decideProvisioningRequest(request.id, decision));
    } catch (caught) {
      setDecideError(describeApiError(caught));
    } finally {
      setPending(null);
    }
  }

  return (
    <div className="grid gap-6">
      <Link
        href="/provisioning"
        className="text-muted-foreground hover:text-foreground flex w-fit items-center gap-1.5 text-sm"
      >
        <ArrowLeft className="size-4" />
        All requests
      </Link>

      {loading ? <p className="text-muted-foreground text-sm">Loading request…</p> : null}

      {error ? (
        <p
          role="alert"
          className="border-destructive/40 bg-destructive/10 text-destructive rounded-md border px-3 py-2 text-sm"
        >
          {error}
        </p>
      ) : null}

      {request ? (
        <>
          <Card>
            <CardHeader>
              <CardTitle className="flex flex-wrap items-center gap-3 text-xl">
                {request.name}
                <RequestStatusBadge status={request.status} />
              </CardTitle>
            </CardHeader>
            <CardContent>
              <dl className="grid gap-4 sm:grid-cols-2">
                <Row label="Resource type">{request.resource_type}</Row>
                <Row label="Region">{request.region}</Row>
                <Row label="Monthly estimate">
                  ${request.estimated_monthly_cost_dollars.toFixed(2)}
                </Row>
                <Row label="Created">{formatDateTime(request.created_at)}</Row>
                <Row label="Requester">
                  <span className="font-mono text-xs break-all" title={request.requester_id}>
                    {request.requester_id}
                  </span>
                </Row>
                <Row label="Decision">
                  {request.decided_at && request.decided_by ? (
                    <span>
                      {request.status === "rejected" ? "Rejected" : "Approved"} by{" "}
                      <span className="font-mono text-xs" title={request.decided_by}>
                        {request.decided_by.slice(0, 8)}…
                      </span>{" "}
                      · {formatDateTime(request.decided_at)}
                    </span>
                  ) : (
                    "Awaiting an admin decision"
                  )}
                </Row>
              </dl>
            </CardContent>
          </Card>

          {request.status === "pending_approval" ? (
            <Card>
              <CardHeader>
                <CardTitle className="text-base">Decision</CardTitle>
              </CardHeader>
              <CardContent className="grid gap-3">
                {decideError ? (
                  <p
                    role="alert"
                    className="border-destructive/40 bg-destructive/10 text-destructive rounded-md border px-3 py-2 text-sm"
                  >
                    {decideError}
                  </p>
                ) : null}
                {isAdmin ? (
                  <div className="flex flex-wrap gap-2">
                    <Button onClick={() => decide("approved")} disabled={pending !== null}>
                      {pending === "approved" ? (
                        <Loader2 className="animate-spin" />
                      ) : (
                        <Check />
                      )}
                      Approve request
                    </Button>
                    <Button
                      variant="destructive"
                      onClick={() => decide("rejected")}
                      disabled={pending !== null}
                    >
                      {pending === "rejected" ? (
                        <Loader2 className="animate-spin" />
                      ) : (
                        <Archive />
                      )}
                      Reject request
                    </Button>
                  </div>
                ) : (
                  <p className="text-muted-foreground text-sm">
                    Only admins can approve or reject requests. Decisions are written to the
                    audit log.
                  </p>
                )}
              </CardContent>
            </Card>
          ) : null}

          <Card>
            <CardHeader>
              <CardTitle className="text-base">Execution</CardTitle>
            </CardHeader>
            <CardContent className="grid gap-3">
              {execError ? (
                <p
                  role="alert"
                  className="border-destructive/40 bg-destructive/10 text-destructive rounded-md border px-3 py-2 text-sm"
                >
                  {execError}
                </p>
              ) : null}
              {request.status === "approved" ? (
                isAdmin ? (
                  <>
                    <p className="text-muted-foreground text-sm">
                      Runs Terraform plan + apply against the local AWS emulator (Floci).
                      Takes a minute or two on first run while the provider downloads.
                    </p>
                    <Button className="w-fit" onClick={executeNow} disabled={executing}>
                      {executing ? <Loader2 className="animate-spin" /> : <Rocket />}
                      {executing ? "Executing via Terraform…" : "Execute via Terraform"}
                    </Button>
                  </>
                ) : (
                  <p className="text-muted-foreground text-sm">
                    Approved — an admin can execute this request via Terraform.
                  </p>
                )
              ) : request.status === "executing" ? (
                <p className="text-muted-foreground flex items-center gap-2 text-sm">
                  <Loader2 className="size-4 animate-spin" />
                  Execution in progress…
                </p>
              ) : request.status === "executed" ? (
                <>
                  <p className="text-sm font-medium">
                    Executed successfully
                    {request.execution_finished_at
                      ? ` · finished ${formatDateTime(request.execution_finished_at)}`
                      : ""}
                  </p>
                  {request.execution_output ? (
                    <pre className="bg-secondary/50 max-h-64 overflow-auto rounded-md p-4 text-xs">
                      {request.execution_output}
                    </pre>
                  ) : null}
                </>
              ) : request.status === "failed" ? (
                <>
                  <p
                    role="alert"
                    className="border-destructive/40 bg-destructive/10 text-destructive rounded-md border px-3 py-2 text-sm"
                  >
                    Execution failed: {request.failure_reason ?? "unknown error"}
                  </p>
                  {request.execution_output ? (
                    <pre className="bg-secondary/50 max-h-64 overflow-auto rounded-md p-4 text-xs">
                      {request.execution_output}
                    </pre>
                  ) : null}
                </>
              ) : (
                <p className="text-muted-foreground text-sm">
                  Execution unlocks after an admin approves this request.
                </p>
              )}
            </CardContent>
          </Card>

          <Card>
            <CardHeader>
              <CardTitle className="text-base">Request config</CardTitle>
            </CardHeader>
            <CardContent>
              <pre className="bg-secondary/50 overflow-x-auto rounded-md p-4 text-xs">
                {JSON.stringify(request.config, null, 2)}
              </pre>
            </CardContent>
          </Card>
        </>
      ) : null}
    </div>
  );
}
