"use client";

import { useState, type FormEvent } from "react";
import { Check, Loader2, Mail, Send, ShieldCheck, Timer } from "lucide-react";

import { PublicFooter } from "@/components/public/public-footer";
import { PublicHeader } from "@/components/public/public-header";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";

const CONTACT_EMAIL = "support@example.com";
const SUBJECTS = ["Sales & provisioning", "Technical support", "Security & privacy (GDPR)", "Other"];

const controlClasses =
  "flex w-full min-w-0 rounded-md border border-input bg-transparent px-3 py-1.5 text-sm shadow-sm transition-colors placeholder:text-muted-foreground focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring";

export default function ContactPage() {
  const [name, setName] = useState("");
  const [email, setEmail] = useState("");
  const [subject, setSubject] = useState(SUBJECTS[0]);
  const [message, setMessage] = useState("");
  const [sending, setSending] = useState(false);
  const [sent, setSent] = useState(false);

  function onSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setSending(true);
    const subjectLine = `[${subject}] Cloud Provision Portal — ${name}`;
    const body = `${message}\n\n— ${name} <${email}>`;
    window.location.href = `mailto:${CONTACT_EMAIL}?subject=${encodeURIComponent(subjectLine)}&body=${encodeURIComponent(body)}`;
    window.setTimeout(() => {
      setSending(false);
      setSent(true);
    }, 600);
  }

  return (
    <div className="flex min-h-svh flex-col">
      <PublicHeader />
      <main className="mx-auto grid w-full max-w-6xl flex-1 gap-10 px-4 py-14 sm:px-6 lg:grid-cols-[1fr_1.2fr]">
        <div>
          <h1 className="text-3xl font-bold tracking-tight">Talk to us</h1>
          <p className="text-muted-foreground mt-3 max-w-md leading-relaxed">
            Questions about provisioning your first VPC, getting SSO-ready, or exercising your
            privacy rights? Send us a message — a human (usually an engineer) replies.
          </p>
          <div className="mt-8 grid gap-3">
            <Card>
              <CardContent className="flex items-center gap-3 pt-6">
                <Mail className="text-primary size-5" />
                <div>
                  <p className="text-sm font-medium">Email us directly</p>
                  <a
                    href={`mailto:${CONTACT_EMAIL}`}
                    className="text-primary text-sm underline-offset-4 hover:underline"
                  >
                    {CONTACT_EMAIL}
                  </a>
                </div>
              </CardContent>
            </Card>
            <Card>
              <CardContent className="flex items-center gap-3 pt-6">
                <Timer className="text-primary size-5" />
                <div>
                  <p className="text-sm font-medium">Response time</p>
                  <p className="text-muted-foreground text-sm">
                    Within one business day for product questions; privacy requests within 30 days
                    as the GDPR requires.
                  </p>
                </div>
              </CardContent>
            </Card>
            <Card>
              <CardContent className="flex items-center gap-3 pt-6">
                <ShieldCheck className="text-primary size-5" />
                <div>
                  <p className="text-sm font-medium">Privacy first</p>
                  <p className="text-muted-foreground text-sm">
                    This form stores nothing — it opens your own email client with the message
                    prefilled. See our{" "}
                    <a href="/privacy" className="text-primary underline-offset-4 hover:underline">
                      Privacy &amp; GDPR notice
                    </a>
                    .
                  </p>
                </div>
              </CardContent>
            </Card>
          </div>
        </div>

        <Card>
          <CardHeader>
            <CardTitle>Send a message</CardTitle>
            <CardDescription>
              Prefills an email to {CONTACT_EMAIL} — nothing is kept on this server.
            </CardDescription>
          </CardHeader>
          <CardContent>
            {sent ? (
              <div
                role="status"
                className="border-primary/40 bg-primary/5 grid gap-3 rounded-md border px-4 py-6 text-center"
              >
                <Check className="text-primary mx-auto size-8" />
                <p className="font-medium">Your email client should have opened</p>
                <p className="text-muted-foreground text-sm">
                  Just press send there. Prefer writing directly? {CONTACT_EMAIL} works too.
                </p>
                <Button
                  variant="outline"
                  className="mx-auto"
                  onClick={() => {
                    setSent(false);
                    setMessage("");
                  }}
                >
                  Write another
                </Button>
              </div>
            ) : (
              <form onSubmit={onSubmit} className="grid gap-4" noValidate>
                <div className="grid gap-4 sm:grid-cols-2">
                  <div className="grid gap-2">
                    <Label htmlFor="name">Your name</Label>
                    <Input
                      id="name"
                      required
                      autoComplete="name"
                      value={name}
                      onChange={(event) => setName(event.target.value)}
                    />
                  </div>
                  <div className="grid gap-2">
                    <Label htmlFor="email">Your email</Label>
                    <Input
                      id="email"
                      type="email"
                      required
                      autoComplete="email"
                      value={email}
                      onChange={(event) => setEmail(event.target.value)}
                    />
                  </div>
                </div>
                <div className="grid gap-2">
                  <Label htmlFor="subject">Subject</Label>
                  <select
                    id="subject"
                    className={controlClasses}
                    value={subject}
                    onChange={(event) => setSubject(event.target.value)}
                  >
                    {SUBJECTS.map((option) => (
                      <option key={option} value={option}>
                        {option}
                      </option>
                    ))}
                  </select>
                </div>
                <div className="grid gap-2">
                  <Label htmlFor="message">Message</Label>
                  <textarea
                    id="message"
                    required
                    rows={6}
                    className={`${controlClasses} min-h-32`}
                    value={message}
                    onChange={(event) => setMessage(event.target.value)}
                  />
                </div>
                <Button type="submit" disabled={sending} className="w-fit">
                  {sending ? <Loader2 className="animate-spin" /> : <Send />}
                  {sending ? "Opening your email client…" : "Send via email"}
                </Button>
              </form>
            )}
          </CardContent>
        </Card>
      </main>
      <PublicFooter />
    </div>
  );
}
