import Link from "next/link";
import { Cloud } from "lucide-react";

export function PublicFooter() {
  const year = new Date().getFullYear();
  return (
    <footer className="border-t">
      <div className="mx-auto grid w-full max-w-6xl gap-8 px-4 py-10 sm:grid-cols-3 sm:px-6">
        <div>
          <p className="flex items-center gap-2 font-semibold">
            <span className="bg-primary text-primary-foreground flex size-8 items-center justify-center rounded-lg">
              <Cloud className="size-4" />
            </span>
            Cloud Provision Portal
          </p>
          <p className="text-muted-foreground mt-3 max-w-xs text-sm">
            Self-service AWS provisioning with guardrails, approvals and a complete audit trail —
            built for engineers who ship.
          </p>
        </div>
        <nav aria-label="Product" className="grid gap-2 text-sm">
          <p className="font-medium">Product</p>
          <Link href="/#services" className="text-muted-foreground hover:text-foreground">
            Services
          </Link>
          <Link href="/#how" className="text-muted-foreground hover:text-foreground">
            How it works
          </Link>
          <Link href="/login" className="text-muted-foreground hover:text-foreground">
            Sign in
          </Link>
          <Link href="/register" className="text-muted-foreground hover:text-foreground">
            Create account
          </Link>
        </nav>
        <nav aria-label="Company" className="grid gap-2 text-sm">
          <p className="font-medium">Company</p>
          <Link href="/contact" className="text-muted-foreground hover:text-foreground">
            Contact us
          </Link>
          <Link href="/privacy" className="text-muted-foreground hover:text-foreground">
            Privacy &amp; GDPR
          </Link>
        </nav>
      </div>
      <div className="border-t">
        <p className="text-muted-foreground mx-auto w-full max-w-6xl px-4 py-4 text-xs sm:px-6">
          © {year} Cloud Provision Portal. Amazon Web Services and AWS are trademarks of Amazon.com,
          Inc. This portal provisions into the local Floci emulator by default — no real AWS spend.
        </p>
      </div>
    </footer>
  );
}
