"use client";

import { useState, type FormEvent } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { Info, Loader2, Send } from "lucide-react";

import { Button } from "@/components/ui/button";
import { Card, CardContent } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Tooltip, TooltipContent, TooltipTrigger } from "@/components/ui/tooltip";
import { createProvisioningRequest } from "@/lib/api";
import { describeApiError } from "@/lib/errors";

const RESOURCE_TYPES = ["vpc", "eks", "msk", "elasticache", "iam", "kms", "s3"];

const controlClasses =
  "flex w-full min-w-0 rounded-md border border-input bg-transparent px-3 py-1.5 text-sm shadow-sm transition-colors placeholder:text-muted-foreground focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring disabled:cursor-not-allowed disabled:opacity-50";

function InfoTip({ label, text }: { label: string; text: string }) {
  return (
    <Tooltip>
      <TooltipTrigger asChild>
        <button
          type="button"
          aria-label={label}
          className="text-muted-foreground hover:text-foreground inline-flex rounded-full"
        >
          <Info className="size-3.5" />
        </button>
      </TooltipTrigger>
      <TooltipContent className="max-w-56">{text}</TooltipContent>
    </Tooltip>
  );
}

function LabeledField({
  htmlFor,
  label,
  tip,
  children,
}: {
  htmlFor: string;
  label: string;
  tip: string;
  children: React.ReactNode;
}) {
  return (
    <div className="grid gap-2">
      <span className="flex items-center gap-1.5">
        <Label htmlFor={htmlFor}>{label}</Label>
        <InfoTip label={`About ${label}`} text={tip} />
      </span>
      {children}
    </div>
  );
}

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
            <fieldset className="grid gap-2">
              <legend className="flex items-center gap-1.5 text-sm font-medium">
                Resource type
                <InfoTip
                  label="About resource types"
                  text="Approved modules only. S3, VPC, IAM and KMS execute today against the local emulator; EKS, MSK and ElastiCache land as their modules mature."
                />
              </legend>
              <div className="mt-1 flex flex-wrap gap-2" role="radiogroup" aria-label="Resource type">
                {RESOURCE_TYPES.map((option) => {
                  const active = resourceType === option;
                  return (
                    <button
                      key={option}
                      type="button"
                      role="radio"
                      aria-checked={active}
                      onClick={() => setResourceType(option)}
                      className={
                        active
                          ? "bg-primary text-primary-foreground border-primary rounded-full border px-4 py-1.5 text-sm font-medium shadow-sm"
                          : "bg-card hover:bg-accent text-muted-foreground hover:text-accent-foreground rounded-full border border-input px-4 py-1.5 text-sm font-medium"
                      }
                    >
                      {option}
                    </button>
                  );
                })}
              </div>
            </fieldset>
            <div className="grid gap-4 sm:grid-cols-2">
              <LabeledField
                htmlFor="region"
                label="Region"
                tip="AWS region identifier like us-east-1 or eu-west-2. Against Floci this is recorded as-is; against real AWS it places the resource."
              >
                <Input
                  id="region"
                  required
                  placeholder="us-east-1"
                  value={region}
                  onChange={(event) => setRegion(event.target.value)}
                />
              </LabeledField>
              <LabeledField
                htmlFor="name"
                label="Name"
                tip="3–64 chars: lowercase letters, digits and single hyphens, starting with a letter. This becomes the resource name (e.g. the bucket or VPC name)."
              >
                <Input
                  id="name"
                  required
                  placeholder="team-sandbox-vpc"
                  value={name}
                  onChange={(event) => setName(event.target.value)}
                />
              </LabeledField>
            </div>
            <div className="grid gap-4 sm:grid-cols-2">
              <LabeledField
                htmlFor="cost"
                label="Estimated monthly cost ($)"
                tip="Your honest monthly estimate. Requests over the portal's monthly cap are refused before anything is stored."
              >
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
              </LabeledField>
              <div />
            </div>
            <LabeledField
              htmlFor="config"
              label="Config (JSON object)"
              tip="Module-specific settings as a JSON object — for example a cidr_block for VPC or a bucket name for S3. Empty object uses module defaults."
            >
              <textarea
                id="config"
                className={`${controlClasses} min-h-24 font-mono text-xs`}
                spellCheck={false}
                value={configText}
                onChange={(event) => setConfigText(event.target.value)}
              />
            </LabeledField>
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
