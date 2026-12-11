"use client";

import { useEffect, type ReactNode } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import {
  Activity,
  Cloud,
  LayoutDashboard,
  Loader2,
  LogOut,
  Package,
  ScrollText,
  ShieldAlert,
  Siren,
  User as UserIcon,
  Users,
} from "lucide-react";

import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { useAuth } from "@/lib/auth";

/**
 * The signed-in shell. Session state comes from AuthProvider (root layout);
 * while it resolves we show a spinner, and once it settles anonymous the
 * browser is sent to /login. This is a UX gate, not a security boundary -
 * the API enforces authentication on every request.
 */
export default function PortalLayout({ children }: { children: ReactNode }) {
  const router = useRouter();
  const { user, status, logout } = useAuth();

  useEffect(() => {
    if (status === "anonymous") {
      router.replace("/login");
    }
  }, [status, router]);

  if (status === "loading") {
    return (
      <main className="flex min-h-svh flex-col items-center justify-center gap-3">
        <Loader2 className="text-muted-foreground size-6 animate-spin" />
        <p className="text-muted-foreground text-sm">Checking your session…</p>
      </main>
    );
  }

  if (!user) {
    return null;
  }

  async function onLogout() {
    await logout();
    router.push("/login");
  }

  return (
    <div className="flex min-h-svh flex-col">
      <header className="border-b">
        <div className="mx-auto flex h-14 w-full max-w-6xl items-center gap-6 overflow-x-auto px-4 sm:px-6">
          <Link href="/dashboard" className="flex shrink-0 items-center gap-2 font-semibold">
            <Cloud className="size-5" />
            <span className="hidden whitespace-nowrap sm:inline">Cloud Provision Portal</span>
            <span className="sm:hidden">Portal</span>
          </Link>
          <nav className="flex items-center gap-1 text-sm">
            <Link
              href="/dashboard"
              className="hover:bg-accent hover:text-accent-foreground flex items-center gap-2 rounded-md px-3 py-2"
            >
              <LayoutDashboard className="size-4" />
              Dashboard
            </Link>
            <Link
              href="/events"
              className="hover:bg-accent hover:text-accent-foreground flex items-center gap-2 rounded-md px-3 py-2"
            >
              <Activity className="size-4" />
              Events
            </Link>
            <Link
              href="/findings"
              className="hover:bg-accent hover:text-accent-foreground flex items-center gap-2 rounded-md px-3 py-2"
            >
              <ShieldAlert className="size-4" />
              Findings
            </Link>
            <Link
              href="/provisioning"
              className="hover:bg-accent hover:text-accent-foreground flex items-center gap-2 rounded-md px-3 py-2"
            >
              <Package className="size-4" />
              Provisioning
            </Link>
            <Link
              href="/escalations"
              className="hover:bg-accent hover:text-accent-foreground flex items-center gap-2 rounded-md px-3 py-2"
            >
              <Siren className="size-4" />
              Escalations
            </Link>
            <Link
              href="/account"
              className="hover:bg-accent hover:text-accent-foreground flex items-center gap-2 rounded-md px-3 py-2"
            >
              <UserIcon className="size-4" />
              Account
            </Link>
            {user.role === "admin" ? (
              <>
                <Link
                  href="/users"
                  className="hover:bg-accent hover:text-accent-foreground flex items-center gap-2 rounded-md px-3 py-2"
                >
                  <Users className="size-4" />
                  Accounts
                </Link>
                <Link
                  href="/audit"
                  className="hover:bg-accent hover:text-accent-foreground flex items-center gap-2 rounded-md px-3 py-2"
                >
                  <ScrollText className="size-4" />
                  Audit
                </Link>
              </>
            ) : null}
          </nav>
          <div className="ml-auto flex items-center gap-3">
            <span className="text-muted-foreground hidden text-sm md:inline">{user.email}</span>
            <Badge variant={user.role === "admin" ? "default" : "secondary"}>
              {user.role}
            </Badge>
            <Button variant="ghost" size="sm" onClick={onLogout}>
              <LogOut />
              Sign out
            </Button>
          </div>
        </div>
      </header>
      <main className="mx-auto w-full max-w-6xl flex-1 px-4 py-6 sm:px-6">{children}</main>
    </div>
  );
}
