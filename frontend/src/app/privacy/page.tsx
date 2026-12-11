import Link from "next/link";
import { ShieldCheck } from "lucide-react";

import { PublicFooter } from "@/components/public/public-footer";
import { PublicHeader } from "@/components/public/public-header";

const SECTIONS: Array<{ title: string; body: string[] }> = [
  {
    title: "Who we are",
    body: [
      "Cloud Provision Portal (\"we\", \"the portal\") is a self-service infrastructure provisioning and security-observability application. For the personal data described below, we act as the data controller. You can reach us about any privacy question via the contact page.",
    ],
  },
  {
    title: "Data we collect",
    body: [
      "Account data: your email address and a salted Argon2id hash of your password (never the password itself), plus your role (admin, operator or viewer).",
      "Operational data you submit: security events and their payloads, provisioning requests (resource type, region, name, configuration and cost estimates), findings, escalations and triage notes.",
      "Accountability records: an append-only audit log of sign-ins' administrative actions (role changes, triage transitions, approvals, executions) tied to your account ID.",
      "Technical data: structured request logs with request IDs, HTTP metrics and — only when tracing is enabled by the operator — distributed traces. IP addresses appear in standard server access logs.",
    ],
  },
  {
    title: "Purposes and legal bases",
    body: [
      "Providing the service you asked for (authentication, event pipeline, provisioning execution): performance of our contract with you.",
      "Security and abuse prevention (rate limiting, audit logging, anomaly signals): our legitimate interests in operating a safe platform.",
      "Optional advisory suggestions generated from your event context when the feature is enabled: only performed at your explicit request.",
      "Where none of the above applies, we rely on your consent, which you may withdraw at any time (see Your rights).",
    ],
  },
  {
    title: "Sharing and processors",
    body: [
      "We do not sell personal data. Data is shared only with processors that run parts of the service on our behalf — for example the LLM provider receives event/enrichment context solely when you press \"Ask the advisory LLM\" and the operator has enabled that integration.",
      "Provisioning executes against the configured cloud target (by default the local Floci emulator, which receives the resource configuration you submitted).",
    ],
  },
  {
    title: "Retention",
    body: [
      "Security events are retained for 365 days and audit entries for 730 days by default (operator-configurable). Account data is kept while your account exists and deleted on verified request. Backups roll off on the same schedule.",
    ],
  },
  {
    title: "Cookies and local storage",
    body: [
      "The portal sets no advertising or analytics cookies. Your browser's local storage holds your sign-in tokens (essential for the service to work) and your cookie-consent choice. Clearing site data removes both and signs you out.",
    ],
  },
  {
    title: "Security measures",
    body: [
      "Passwords are hashed with Argon2id; sessions use short-lived signed tokens with rotating refresh tokens; sensitive responses are marked no-store; administrative actions require explicit roles and are audit-logged; secrets are supplied by the hosting environment, never committed to source control.",
    ],
  },
  {
    title: "Your rights (GDPR)",
    body: [
      "Subject to verification of your identity, you may request access to your data, rectification of inaccuracies, erasure, restriction of processing, data portability, and objection to processing based on legitimate interests. Write to us via the contact page choosing \"Security & privacy (GDPR)\" — we respond within 30 days.",
      "You also have the right to lodge a complaint with your local supervisory authority.",
    ],
  },
  {
    title: "Changes to this notice",
    body: [
      "If we change how personal data is handled, we will update this page and note the change here before it takes effect for existing accounts.",
      "Last updated: 11 December 2026.",
    ],
  },
];

export default function PrivacyPage() {
  return (
    <div className="flex min-h-svh flex-col">
      <PublicHeader />
      <main className="mx-auto w-full max-w-3xl flex-1 px-4 py-14 sm:px-6">
        <p className="text-primary flex items-center gap-2 text-sm font-semibold tracking-wide uppercase">
          <ShieldCheck className="size-4" />
          Privacy &amp; GDPR
        </p>
        <h1 className="mt-3 text-3xl font-bold tracking-tight">Privacy notice</h1>
        <p className="text-muted-foreground mt-3 leading-relaxed">
          This notice explains, in plain language, what personal data the Cloud Provision Portal
          processes, why, and the rights you hold under the EU General Data Protection Regulation
          (GDPR). Questions or requests:{" "}
          <Link href="/contact" className="text-primary font-medium underline-offset-4 hover:underline">
            contact us
          </Link>
          .
        </p>
        <div className="mt-10 grid gap-10">
          {SECTIONS.map((section) => (
            <section key={section.title}>
              <h2 className="text-xl font-semibold">{section.title}</h2>
              {section.body.map((paragraph) => (
                <p key={paragraph} className="text-muted-foreground mt-3 leading-relaxed">
                  {paragraph}
                </p>
              ))}
            </section>
          ))}
        </div>
      </main>
      <PublicFooter />
    </div>
  );
}
