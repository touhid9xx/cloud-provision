"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { AnimatePresence, motion } from "framer-motion";
import {
  Activity,
  ArrowRight,
  Check,
  Container,
  Database,
  Gauge,
  KeyRound,
  Lock,
  Network,
  Rocket,
  ScrollText,
  Send,
  ShieldAlert,
  ShieldCheck,
  Sparkles,
  Workflow,
  Zap,
  type LucideIcon,
} from "lucide-react";

import { PublicFooter } from "@/components/public/public-footer";
import { PublicHeader } from "@/components/public/public-header";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { useAuth } from "@/lib/auth";

interface Service {
  id: string;
  name: string;
  short: string;
  icon: LucideIcon;
  tagline: string;
  description: string;
  bestFor: string;
  status: string;
}

const SERVICES: Service[] = [
  {
    id: "s3",
    name: "S3 Object Storage",
    short: "S3",
    icon: Database,
    tagline: "Buckets that just appear, tagged and audited.",
    description:
      "Version-ready object storage for uploads, backups and data lakes. Terraform creates the bucket in seconds; versioning and lifecycle rules are one config key away.",
    bestFor: "Backups, static sites, log archives, data-lake landing zones.",
    status: "Executes today in Floci",
  },
  {
    id: "vpc",
    name: "VPC Network",
    short: "VPC",
    icon: Network,
    tagline: "Your own corner of the cloud, minus the ticket queue.",
    description:
      "A private network with DNS enabled and an internet gateway attached — the foundation every other service plugs into. Pick your CIDR, we handle the paperwork.",
    bestFor: "Landing zones, isolated workloads, network segmentation.",
    status: "Executes today in Floci",
  },
  {
    id: "eks",
    name: "EKS Kubernetes",
    short: "EKS",
    icon: Container,
    tagline: "Managed Kubernetes without the YAML archaeology.",
    description:
      "Run container platforms on managed control planes. The module is in the library and validates cleanly; full cluster execution follows emulator support.",
    bestFor: "Container platforms, microservices, GitOps foundations.",
    status: "Module ready — validate clean",
  },
  {
    id: "msk",
    name: "MSK Streaming",
    short: "MSK",
    icon: Workflow,
    tagline: "Kafka, provisioned like everything else here.",
    description:
      "Managed Apache Kafka clusters for event streaming — the same backbone this portal's own pipeline runs on, available as a request away.",
    bestFor: "Event streaming, pipelines, audit trails that never drop.",
    status: "Module ready — validate clean",
  },
  {
    id: "elasticache",
    name: "ElastiCache",
    short: "Cache",
    icon: Zap,
    tagline: "Redis-speed caches, spun up on demand.",
    description:
      "Managed Redis-compatible caching for sessions, queues and leaderboards. Pick a node type and count; we wire the parameter group defaults.",
    bestFor: "Session stores, rate-limit state, hot-data caching.",
    status: "Module ready — minimal cluster",
  },
  {
    id: "iam",
    name: "IAM Roles",
    short: "IAM",
    icon: KeyRound,
    tagline: "Least-privilege identities in one audited click.",
    description:
      "Roles with scoped trust policies for workloads — no long-lived access keys sprinkled through repos. Every grant lands in the audit log.",
    bestFor: "Workload identity, CI roles, cross-service access.",
    status: "Executes today in Floci",
  },
  {
    id: "kms",
    name: "KMS Keys",
    short: "KMS",
    icon: Lock,
    tagline: "Encryption keys with rotation on by default.",
    description:
      "Customer-managed keys with automatic annual rotation for encrypting your data at rest — created, tagged and inventoried like everything else.",
    bestFor: "Envelope encryption, compliance footprints, multi-tenant data.",
    status: "Executes today in Floci",
  },
];

const STEPS = [
  {
    icon: Send,
    title: "1. Request",
    text: "Pick a service chip, name it, estimate the monthly cost. Submitting takes under a minute — no ticket, no meeting.",
  },
  {
    icon: ShieldCheck,
    title: "2. Approve",
    text: "Admins review against the allowlist and the monthly cost cap. Over-cap or unapproved types are refused before anything is stored.",
  },
  {
    icon: Rocket,
    title: "3. Execute",
    text: "Terraform plans and applies against your target — today the local Floci emulator, so you can rehearse real workflows with zero AWS bill.",
  },
  {
    icon: ScrollText,
    title: "4. Audit",
    text: "Every request, decision, execution and triage action is written to an append-only audit log. Compliance asks questions; you paste the link.",
  },
];

const FEATURES: Array<{ icon: LucideIcon; title: string; text: string }> = [
  {
    icon: Lock,
    title: "Guardrails by default",
    text: "Approved-module allowlist and a hard monthly cost cap are enforced before storage — not by policy documents, by code.",
  },
  {
    icon: ShieldAlert,
    title: "Signal, not noise",
    text: "Events are deduplicated, enriched with transparent risk signals and turned into findings only when the score earns it.",
  },
  {
    icon: ScrollText,
    title: "Audit everything",
    text: "Logins, triage, escalations, approvals, executions — one append-only trail with actor and from/to transitions.",
  },
  {
    icon: Sparkles,
    title: "Advice on tap, silence by default",
    text: "An optional LLM advisor suggests the next triage step when you ask. The pipeline runs deterministically without it.",
  },
  {
    icon: Gauge,
    title: "Observable end-to-end",
    text: "Prometheus scrape, a provisioned Grafana dashboard and Jaeger traces — every stage of the pipeline included.",
  },
  {
    icon: Activity,
    title: "Kafka-native backbone",
    text: "Ingestion, outbox relay and enrichment consumers on Redpanda — at-least-once delivery with dedup keys that make redelivery harmless.",
  },
];

const STATS = [
  { value: "7", label: "AWS services in the library" },
  { value: "100%", label: "of actions audited" },
  { value: "5 min", label: "typical request-to-bucket" },
  { value: "$0", label: "spend while learning on Floci" },
];

const fadeUp = {
  hidden: { opacity: 0, y: 24 },
  show: (delay: number) => ({
    opacity: 1,
    y: 0,
    transition: { delay, duration: 0.55, ease: "easeOut" as const },
  }),
};

export default function LandingPage() {
  const router = useRouter();
  const { status } = useAuth();
  const [selected, setSelected] = useState<Service>(SERVICES[0]);

  useEffect(() => {
    if (status === "authenticated") router.replace("/dashboard");
  }, [status, router]);

  const SelectedIcon = selected.icon;

  return (
    <div className="flex min-h-svh flex-col">
      <PublicHeader />
      <main className="flex-1">
        {/* Hero */}
        <section className="mx-auto w-full max-w-6xl px-4 pt-16 pb-10 text-center sm:px-6 sm:pt-24">
          <motion.p
            variants={fadeUp}
            initial="hidden"
            animate="show"
            custom={0}
            className="text-primary text-sm font-semibold tracking-wide uppercase"
          >
            Self-service cloud, minus the ticket queue
          </motion.p>
          <motion.h1
            variants={fadeUp}
            initial="hidden"
            animate="show"
            custom={0.1}
            className="mx-auto mt-4 max-w-3xl text-4xl font-bold tracking-tight text-balance sm:text-6xl"
          >
            Provision AWS infrastructure in minutes,{" "}
            <span className="text-primary">not in meetings.</span>
          </motion.h1>
          <motion.p
            variants={fadeUp}
            initial="hidden"
            animate="show"
            custom={0.2}
            className="text-muted-foreground mx-auto mt-5 max-w-2xl text-lg text-balance"
          >
            Request S3, VPC, IAM, KMS and more from one portal. Admins approve against cost and
            security guardrails, Terraform executes against your cloud — and every step lands in
            an audit log your compliance team will actually enjoy reading.
          </motion.p>
          <motion.div
            variants={fadeUp}
            initial="hidden"
            animate="show"
            custom={0.3}
            className="mt-8 flex flex-wrap justify-center gap-3"
          >
            <Button size="lg" className="rounded-full px-6" asChild>
              <Link href="/register">
                Start provisioning
                <ArrowRight />
              </Link>
            </Button>
            <Button size="lg" variant="outline" className="rounded-full px-6" asChild>
              <Link href="/login">Sign in</Link>
            </Button>
          </motion.div>

          <div className="mt-12 flex flex-wrap justify-center gap-3" aria-hidden="true">
            {SERVICES.slice(0, 5).map((service, index) => {
              const Icon = service.icon;
              return (
                <motion.span
                  key={service.id}
                  animate={{ y: [0, -8, 0] }}
                  transition={{
                    duration: 3 + index * 0.4,
                    repeat: Infinity,
                    ease: "easeInOut",
                    delay: index * 0.3,
                  }}
                  className="bg-card text-muted-foreground flex items-center gap-2 rounded-full border px-4 py-2 text-sm shadow-sm"
                >
                  <Icon className="text-primary size-4" />
                  {service.short}
                </motion.span>
              );
            })}
          </div>
        </section>

        {/* Stats */}
        <section className="border-y">
          <div className="mx-auto grid w-full max-w-6xl grid-cols-2 gap-6 px-4 py-8 sm:px-6 lg:grid-cols-4">
            {STATS.map((stat, index) => (
              <motion.div
                key={stat.label}
                variants={fadeUp}
                initial="hidden"
                whileInView="show"
                viewport={{ once: true, margin: "-40px" }}
                custom={index * 0.08}
                className="text-center"
              >
                <p className="text-primary text-3xl font-bold">{stat.value}</p>
                <p className="text-muted-foreground mt-1 text-sm">{stat.label}</p>
              </motion.div>
            ))}
          </div>
        </section>

        {/* Services */}
        <section id="services" className="mx-auto w-full max-w-6xl scroll-mt-20 px-4 py-16 sm:px-6">
          <motion.div
            variants={fadeUp}
            initial="hidden"
            whileInView="show"
            viewport={{ once: true, margin: "-60px" }}
            custom={0}
            className="mx-auto max-w-2xl text-center"
          >
            <h2 className="text-3xl font-bold tracking-tight">Pick a service. We handle the paperwork.</h2>
            <p className="text-muted-foreground mt-3">
              Tap a service to see what it does, when to reach for it, and where execution stands
              today.
            </p>
          </motion.div>

          <div className="mt-10 flex flex-wrap justify-center gap-2" role="tablist" aria-label="Cloud services">
            {SERVICES.map((service) => {
              const Icon = service.icon;
              const active = service.id === selected.id;
              return (
                <button
                  key={service.id}
                  role="tab"
                  aria-selected={active}
                  onClick={() => setSelected(service)}
                  className={
                    active
                      ? "bg-primary text-primary-foreground border-primary flex items-center gap-2 rounded-full border px-4 py-2 text-sm font-medium shadow-md"
                      : "bg-card hover:bg-accent text-muted-foreground hover:text-accent-foreground flex items-center gap-2 rounded-full border border-input px-4 py-2 text-sm font-medium"
                  }
                >
                  <Icon className="size-4" />
                  {service.short}
                </button>
              );
            })}
          </div>

          <AnimatePresence mode="wait">
            <motion.div
              key={selected.id}
              initial={{ opacity: 0, y: 16 }}
              animate={{ opacity: 1, y: 0 }}
              exit={{ opacity: 0, y: -12 }}
              transition={{ duration: 0.3, ease: "easeOut" }}
              className="mx-auto mt-8 max-w-3xl"
            >
              <Card>
                <CardHeader>
                  <div className="flex flex-wrap items-center justify-between gap-3">
                    <CardTitle className="flex items-center gap-3 text-xl">
                      <span className="bg-primary text-primary-foreground flex size-10 items-center justify-center rounded-lg">
                        <SelectedIcon className="size-5" />
                      </span>
                      {selected.name}
                    </CardTitle>
                    <Badge variant="secondary">{selected.status}</Badge>
                  </div>
                  <CardDescription className="pt-2 text-base">{selected.tagline}</CardDescription>
                </CardHeader>
                <CardContent className="grid gap-4">
                  <p className="text-sm leading-relaxed">{selected.description}</p>
                  <p className="text-muted-foreground text-sm">
                    <span className="text-foreground font-medium">Best for:</span> {selected.bestFor}
                  </p>
                  <div>
                    <Button asChild>
                      <Link href="/register">
                        Request {selected.short} <ArrowRight />
                      </Link>
                    </Button>
                  </div>
                </CardContent>
              </Card>
            </motion.div>
          </AnimatePresence>
        </section>

        {/* How it works */}
        <section id="how" className="bg-secondary/40 scroll-mt-20 border-y">
          <div className="mx-auto w-full max-w-6xl px-4 py-16 sm:px-6">
            <motion.h2
              variants={fadeUp}
              initial="hidden"
              whileInView="show"
              viewport={{ once: true, margin: "-60px" }}
              custom={0}
              className="text-center text-3xl font-bold tracking-tight"
            >
              From ask to infrastructure in four audited steps
            </motion.h2>
            <div className="mt-10 grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
              {STEPS.map((step, index) => {
                const Icon = step.icon;
                return (
                  <motion.div
                    key={step.title}
                    variants={fadeUp}
                    initial="hidden"
                    whileInView="show"
                    viewport={{ once: true, margin: "-40px" }}
                    custom={index * 0.12}
                  >
                    <Card className="h-full">
                      <CardHeader>
                        <span className="bg-primary text-primary-foreground flex size-10 items-center justify-center rounded-lg">
                          <Icon className="size-5" />
                        </span>
                        <CardTitle className="pt-2">{step.title}</CardTitle>
                      </CardHeader>
                      <CardContent>
                        <p className="text-muted-foreground text-sm leading-relaxed">{step.text}</p>
                      </CardContent>
                    </Card>
                  </motion.div>
                );
              })}
            </div>
          </div>
        </section>

        {/* Why engineers */}
        <section id="why" className="mx-auto w-full max-w-6xl scroll-mt-20 px-4 py-16 sm:px-6">
          <motion.h2
            variants={fadeUp}
            initial="hidden"
            whileInView="show"
            viewport={{ once: true, margin: "-60px" }}
            custom={0}
            className="text-center text-3xl font-bold tracking-tight"
          >
            Built for engineers who ship — and auditors who verify
          </motion.h2>
          <div className="mt-10 grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
            {FEATURES.map((feature, index) => {
              const Icon = feature.icon;
              return (
                <motion.div
                  key={feature.title}
                  variants={fadeUp}
                  initial="hidden"
                  whileInView="show"
                  viewport={{ once: true, margin: "-40px" }}
                  custom={(index % 3) * 0.1}
                >
                  <Card className="h-full">
                    <CardHeader>
                      <CardTitle className="flex items-center gap-2">
                        <Icon className="text-primary size-5" />
                        {feature.title}
                      </CardTitle>
                    </CardHeader>
                    <CardContent>
                      <p className="text-muted-foreground text-sm leading-relaxed">{feature.text}</p>
                    </CardContent>
                  </Card>
                </motion.div>
              );
            })}
          </div>

          <motion.ul
            variants={fadeUp}
            initial="hidden"
            whileInView="show"
            viewport={{ once: true }}
            custom={0.1}
            className="text-muted-foreground mx-auto mt-10 flex max-w-3xl flex-wrap justify-center gap-x-8 gap-y-2 text-sm"
          >
            {[
              "Cost cap enforced in code",
              "Every action audited",
              "Terraform-native execution",
              "Works against Floci locally — $0 rehearsal",
            ].map((point) => (
              <li key={point} className="flex items-center gap-1.5">
                <Check className="text-primary size-4" />
                {point}
              </li>
            ))}
          </motion.ul>
        </section>

        {/* CTA */}
        <section className="mx-auto w-full max-w-6xl px-4 pb-20 sm:px-6">
          <motion.div
            variants={fadeUp}
            initial="hidden"
            whileInView="show"
            viewport={{ once: true, margin: "-60px" }}
            custom={0}
            className="bg-primary text-primary-foreground rounded-3xl px-6 py-14 text-center shadow-xl"
          >
            <h2 className="mx-auto max-w-2xl text-3xl font-bold tracking-tight text-balance">
              Your next bucket, network or key is about sixty seconds away.
            </h2>
            <p className="mx-auto mt-3 max-w-xl text-sm opacity-90">
              Create the first account and it becomes your admin — that&apos;s the whole onboarding
              flow. No sales call, no credit card, no ticket queue.
            </p>
            <div className="mt-8 flex flex-wrap justify-center gap-3">
              <Button size="lg" variant="secondary" className="rounded-full px-6" asChild>
                <Link href="/register">
                  Create your account <ArrowRight />
                </Link>
              </Button>
              <Button
                size="lg"
                variant="outline"
                className="border-primary-foreground/40 text-primary-foreground hover:bg-primary-foreground/10 rounded-full px-6"
                asChild
              >
                <Link href="/contact">Talk to us</Link>
              </Button>
            </div>
          </motion.div>
        </section>
      </main>
      <PublicFooter />
    </div>
  );
}
