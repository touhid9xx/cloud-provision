import type { Metadata, Viewport } from "next";
import type { ReactNode } from "react";

import { CookieConsent } from "@/components/public/cookie-consent";
import { TooltipProvider } from "@/components/ui/tooltip";
import { AuthProvider } from "@/lib/auth";
import { siteDescription, siteName, siteUrl, themeColorDark, themeColorLight } from "@/lib/site";

import "./globals.css";

export const metadata: Metadata = {
  metadataBase: new URL(siteUrl),
  title: {
    default: `${siteName} — Secure Event Observability & Provisioning`,
    template: `%s · ${siteName}`,
  },
  description: siteDescription,
  applicationName: siteName,
  keywords: [
    "security events",
    "event-driven observability",
    "infrastructure provisioning",
    "Terraform",
    "self-service portal",
    "security triage",
  ],
  // The portal itself is sign-in gated; the public surface (landing, login,
  // register) is indexable, the app routes are disallowed in robots.txt.
  robots: { index: true, follow: true },
  openGraph: {
    type: "website",
    locale: "en_US",
    url: siteUrl,
    siteName,
    title: `${siteName} — Secure Event Observability & Provisioning`,
    description: siteDescription,
  },
  twitter: {
    card: "summary_large_image",
    title: `${siteName} — Secure Event Observability & Provisioning`,
    description: siteDescription,
  },
};

export const viewport: Viewport = {
  themeColor: [
    { media: "(prefers-color-scheme: light)", color: themeColorLight },
    { media: "(prefers-color-scheme: dark)", color: themeColorDark },
  ],
};

export default function RootLayout({ children }: { children: ReactNode }) {
  return (
    <html lang="en">
      <body>
        <TooltipProvider>
          <AuthProvider>
            {children}
            <CookieConsent />
          </AuthProvider>
        </TooltipProvider>
      </body>
    </html>
  );
}
