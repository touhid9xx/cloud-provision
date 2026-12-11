"use client";

import { useState, useSyncExternalStore } from "react";
import Link from "next/link";
import { AnimatePresence, motion } from "framer-motion";
import { Cookie } from "lucide-react";

import { Button } from "@/components/ui/button";

const CONSENT_KEY = "cp_cookie_consent";

type ConsentChoice = "all" | "essential";

/**
 * GDPR-style consent banner. Essential storage (your sign-in tokens) always
 * applies; optional consent covers nothing else today because the portal
 * runs no analytics/advertising cookies - the choice is recorded so the
 * preference itself is auditable, and can be changed by clearing site data.
 */
function consentMissing(): boolean {
  try {
    return !window.localStorage.getItem(CONSENT_KEY);
  } catch {
    return false;
  }
}

export function CookieConsent() {
  // Server snapshot is false (no banner in prerendered HTML); on the client
  // it flips true only when no choice is stored yet.
  const consentNeeded = useSyncExternalStore(
    () => () => {},
    consentMissing,
    () => false,
  );
  const [dismissed, setDismissed] = useState(false);
  const visible = consentNeeded && !dismissed;

  function choose(choice: ConsentChoice) {
    try {
      window.localStorage.setItem(
        CONSENT_KEY,
        JSON.stringify({ choice, at: new Date().toISOString() }),
      );
    } catch {
      // Storage unavailable (private mode): hiding the banner is enough.
    }
    setDismissed(true);
  }

  return (
    <AnimatePresence>
      {visible ? (
        <motion.div
          role="region"
          aria-label="Cookie consent"
          initial={{ y: 80, opacity: 0 }}
          animate={{ y: 0, opacity: 1 }}
          exit={{ y: 80, opacity: 0 }}
          transition={{ type: "spring", stiffness: 260, damping: 28 }}
          className="bg-card fixed inset-x-4 bottom-4 z-50 mx-auto max-w-2xl rounded-2xl border p-4 shadow-xl sm:inset-x-auto sm:right-6 sm:bottom-6 sm:mx-0"
        >
          <div className="flex items-start gap-3">
            <Cookie className="text-primary mt-0.5 size-5 shrink-0" />
            <div className="grid gap-2">
              <p className="text-sm font-medium">We respect your privacy</p>
              <p className="text-muted-foreground text-sm">
                We store only what the portal needs to keep you signed in — no advertising or
                analytics cookies. Read the{" "}
                <Link
                  href="/privacy"
                  className="text-primary font-medium underline-offset-4 hover:underline"
                >
                  Privacy &amp; GDPR notice
                </Link>
                .
              </p>
              <div className="flex flex-wrap gap-2 pt-1">
                <Button size="sm" onClick={() => choose("all")}>
                  Accept all
                </Button>
                <Button size="sm" variant="outline" onClick={() => choose("essential")}>
                  Essential only
                </Button>
              </div>
            </div>
          </div>
        </motion.div>
      ) : null}
    </AnimatePresence>
  );
}
