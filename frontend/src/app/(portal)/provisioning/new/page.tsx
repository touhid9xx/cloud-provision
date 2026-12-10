"use client";

import { useState, type FormEvent } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { Loader2, Send } from "lucide-react";

import { Button } from "@/components/ui/button";
import { Card, CardContent } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { createProvisioningRequest } from "@/lib/api";
import { describeApiError } from "@/lib/errors";

const RESOURCE_TYPES = ["vpc", "eks", "msk", "elasticache", "iam", "kms", "s3"];

const controlClasses =
  "flex w-full min-w-0 rounded-md border border-input bg-transparent px-3 py-1.5 text-sm shadow-sm transition-colors placeholder:text-muted-foreground focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring disabled:cursor-not-allowed disabled:opacity-50";

function parseConfig(text: string): Record<string, unknown> {
  const trimmed = text.trim();
  if (!trimmed) return {};
  const parsed: unknown = JSON.parse(trimmed);
  if (typeof parsed !== "object" || parsed === null || Array.isArray(parsed)) {
    throw new Error("Config must be a JSON object.");
  }
  return parsed as Record<string, unknown>;
}

export default function NewProvisioningRequestPage() {
  const router = useRouter();
  const [resourceType, setResourceType] = useState("vpc");
  const [region, setRegion] = useState("us-east-1");
  const [name, setName] = useState("");
  const [cost, setCost] = useState("");
  const [configText, setConfigText] = useState("{}");
  const [error, setError] = useState<string | null>(null);
  const [submitting, setSubmitting] = useState(false);

  async function onSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setError(null);

    let config: Record<string, unknown>;
    try {
      config = parseConfig(configText);
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "Config is not valid JSON.");
      return;
    }
    const dollars = Number(cost);
    if (!Number.isFinite(dollars) || dollars < 0) {
      setError("Enter a monthly estimate of 0 or more.");
      return;
    }

    setSubmitting(true);
    try {
      const created = await createProvisioningRequest({
        resource_type: resourceType,
        region: region.trim(),
        name: name.trim(),
        config,
        estimated_monthly_cost_dollars: dollars,
      });
      router.push(`/provisioning/${created.id}`);
    } catch (caught) {
      setError(describeApiError(caught));
    } finally {
      setSubmitting(false);
    }
  }

  return (
    <div className="grid gap-6">
      <div>
        <h1 className="text-2xl font-semibold tracking-tight">New provisioning request</h1>
        <p className="text-muted-foreground text-sm">
          Reviewed by an admin before anything is built. Estimates over the monthly cap are
          refused automatically.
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
                <Label htmlFor="resource_type">Resource type</Label>
                <select
                  id="resource_type"
                  className={controlClasses}
                  value={resourceType}
                  onChange={(event) => setResourceType(event.target.value)}
                >
                  {RESOURCE_TYPES.map((option) => (
                    <option key={option} value={option}>
                      {option}
                    </option>
                  ))}
                </select>
              </div>
              <div className="grid gap-2">
                <Label htmlFor="region">Region</Label>
                <Input
                  id="region"
                  required
                  placeholder="us-east-1"
                  value={region}
                  onChange={(event) => setRegion(event.target.value)}
                />
              </div>
            </div>
            <div className="grid gap-4 sm:grid-cols-2">
              <div className="grid gap-2">
                <Label htmlFor="name">Name</Label>
                <Input
                  id="name"
                  required
                  placeholder="team-sandbox-vpc"
                  value={name}
                  onChange={(event) => setName(event.target.value)}
                />
                <p className="text-muted-foreground text-xs">
                  3–64 chars: lowercase letters, digits and single hyphens, starting with a
                  letter.
                </p>
              </div>
              <div className="grid gap-2">
                <Label htmlFor="cost">Estimated monthly cost ($)</Label>
                <Input
                  id="cost"
                  type="number"
                  min="0"
                  step="0.01"
                  required
                  placeholder="120.50"
                  value={cost}
                  onChange={(event) => setCost(event.target.value)}
                />
              </div>
            </div>
            <div className="grid gap-2">
              <Label htmlFor="config">Config (JSON object)</Label>
              <textarea
                id="config"
                className={`${controlClasses} min-h-24 font-mono text-xs`}
                spellCheck={false}
                value={configText}
                onChange={(event) => setConfigText(event.target.value)}
              />
            </div>
            <div className="flex gap-2">
              <Button type="submit" disabled={submitting}>
                {submitting ? <Loader2 className="animate-spin" /> : <Send />}
                {submitting ? "Submitting…" : "Submit request"}
              </Button>
              <Button type="button" variant="outline" asChild>
                <Link href="/provisioning">Cancel</Link>
              </Button>
            </div>
          </form>
        </CardContent>
      </Card>
    </div>
  );
}
