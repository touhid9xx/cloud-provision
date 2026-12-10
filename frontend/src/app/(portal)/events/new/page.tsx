"use client";

import { useState, type FormEvent } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { Loader2, Send, ShieldAlert } from "lucide-react";

import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { ingestEvent, type Severity } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { describeApiError } from "@/lib/errors";

const SEVERITIES: Severity[] = ["info", "low", "medium", "high", "critical"];

const controlClasses =
  "flex w-full min-w-0 rounded-md border border-input bg-transparent px-3 py-1.5 text-sm shadow-sm transition-colors placeholder:text-muted-foreground focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring disabled:cursor-not-allowed disabled:opacity-50";

function toLocalInputValue(date: Date): string {
  const local = new Date(date.getTime() - date.getTimezoneOffset() * 60_000);
  return local.toISOString().slice(0, 16);
}

function parsePayload(text: string): Record<string, unknown> {
  const trimmed = text.trim();
  if (!trimmed) return {};
  const parsed: unknown = JSON.parse(trimmed);
  if (typeof parsed !== "object" || parsed === null || Array.isArray(parsed)) {
    throw new Error("Payload must be a JSON object.");
  }
  return parsed as Record<string, unknown>;
}

export default function NewEventPage() {
  const router = useRouter();
  const { user } = useAuth();
  const [source, setSource] = useState("guardduty");
  const [externalId, setExternalId] = useState("");
  const [eventType, setEventType] = useState("");
  const [severity, setSeverity] = useState<Severity>("medium");
  const [title, setTitle] = useState("");
  const [summary, setSummary] = useState("");
  const [occurredLocal, setOccurredLocal] = useState(() => toLocalInputValue(new Date()));
  const [payloadText, setPayloadText] = useState("{}");
  const [error, setError] = useState<string | null>(null);
  const [submitting, setSubmitting] = useState(false);

  if (user && user.role === "viewer") {
    return (
      <Card className="mx-auto max-w-md">
        <CardHeader className="items-center text-center">
          <ShieldAlert className="text-destructive size-8" />
          <CardTitle>Viewers cannot ingest events</CardTitle>
          <CardDescription>
            Your role can read events, but ingestion is limited to admins and operators.
          </CardDescription>
        </CardHeader>
        <CardContent className="text-center">
          <Link
            href="/events"
            className="text-primary text-sm font-medium underline-offset-4 hover:underline"
          >
            Back to events
          </Link>
        </CardContent>
      </Card>
    );
  }

  async function onSubmit(formEvent: FormEvent<HTMLFormElement>) {
    formEvent.preventDefault();
    setError(null);

    let payload: Record<string, unknown>;
    try {
      payload = parsePayload(payloadText);
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "Payload is not valid JSON.");
      return;
    }
    const occurred = new Date(occurredLocal);
    if (Number.isNaN(occurred.getTime())) {
      setError("Enter when the event occurred.");
      return;
    }

    setSubmitting(true);
    try {
      const event = await ingestEvent({
        source: source.trim(),
        external_id: externalId.trim(),
        event_type: eventType.trim(),
        severity,
        title: title.trim(),
        summary: summary.trim() || null,
        occurred_at: occurred.toISOString(),
        payload,
      });
      router.push(`/events/${event.id}`);
    } catch (caught) {
      setError(describeApiError(caught));
    } finally {
      setSubmitting(false);
    }
  }

  return (
    <div className="grid gap-6">
      <div>
        <h1 className="text-2xl font-semibold tracking-tight">Ingest event</h1>
        <p className="text-muted-foreground text-sm">
          Resubmitting the same source + external ID returns the stored event instead of a
          duplicate.
        </p>
      </div>

      <Card>
        <CardContent>
          <form onSubmit={onSubmit} className="grid gap-4" noValidate>
            {error ? (
              <p
                role="alert"
                className="border-destructive/40 bg-destructive/10 text-destructive rounded-md border px-3 py-2 text-sm"
              >
                {error}
              </p>
            ) : null}
            <div className="grid gap-4 sm:grid-cols-2">
              <div className="grid gap-2">
                <Label htmlFor="source">Source</Label>
                <Input
                  id="source"
                  required
                  value={source}
                  onChange={(event) => setSource(event.target.value)}
                />
              </div>
              <div className="grid gap-2">
                <Label htmlFor="external_id">External ID</Label>
                <Input
                  id="external_id"
                  required
                  placeholder="evt-01JZK3"
                  value={externalId}
                  onChange={(event) => setExternalId(event.target.value)}
                />
              </div>
            </div>
            <div className="grid gap-4 sm:grid-cols-2">
              <div className="grid gap-2">
                <Label htmlFor="event_type">Event type</Label>
                <Input
                  id="event_type"
                  required
                  placeholder="unauthorized_api_call"
                  value={eventType}
                  onChange={(event) => setEventType(event.target.value)}
                />
              </div>
              <div className="grid gap-2">
                <Label htmlFor="severity">Severity</Label>
                <select
                  id="severity"
                  className={controlClasses}
                  value={severity}
                  onChange={(event) => setSeverity(event.target.value as Severity)}
                >
                  {SEVERITIES.map((option) => (
                    <option key={option} value={option}>
                      {option}
                    </option>
                  ))}
                </select>
              </div>
            </div>
            <div className="grid gap-2">
              <Label htmlFor="title">Title</Label>
              <Input
                id="title"
                required
                placeholder="Console login without MFA"
                value={title}
                onChange={(event) => setTitle(event.target.value)}
              />
            </div>
            <div className="grid gap-2">
              <Label htmlFor="summary">Summary (optional)</Label>
              <textarea
                id="summary"
                className={`${controlClasses} min-h-20`}
                value={summary}
                onChange={(event) => setSummary(event.target.value)}
              />
            </div>
            <div className="grid gap-2">
              <Label htmlFor="occurred_at">Occurred at</Label>
              <Input
                id="occurred_at"
                type="datetime-local"
                required
                value={occurredLocal}
                onChange={(event) => setOccurredLocal(event.target.value)}
              />
            </div>
            <div className="grid gap-2">
              <Label htmlFor="payload">Payload (JSON object)</Label>
              <textarea
                id="payload"
                className={`${controlClasses} min-h-24 font-mono text-xs`}
                spellCheck={false}
                value={payloadText}
                onChange={(event) => setPayloadText(event.target.value)}
              />
            </div>
            <div className="flex gap-2">
              <Button type="submit" disabled={submitting}>
                {submitting ? <Loader2 className="animate-spin" /> : <Send />}
                {submitting ? "Ingesting…" : "Ingest event"}
              </Button>
              <Button type="button" variant="outline" asChild>
                <Link href="/events">Cancel</Link>
              </Button>
            </div>
          </form>
        </CardContent>
      </Card>
    </div>
  );
}
