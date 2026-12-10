"use client";

import { useRouter } from "next/navigation";
import { KeyRound, LogOut, Mail } from "lucide-react";

import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { useAuth } from "@/lib/auth";
import { formatDateTime } from "@/lib/format";

export default function AccountPage() {
  const router = useRouter();
  const { user, logout } = useAuth();

  if (!user) {
    return null;
  }

  async function onLogout() {
    await logout();
    router.push("/login");
  }

  return (
    <div className="grid gap-6">
      <div>
        <h1 className="text-2xl font-semibold tracking-tight">Account</h1>
        <p className="text-muted-foreground text-sm">Your portal identity and session.</p>
      </div>

      <div className="grid gap-4 md:grid-cols-2">
        <Card>
          <CardHeader>
            <CardTitle className="flex items-center gap-2 text-base">
              <Mail className="size-4" />
              Profile
            </CardTitle>
            <CardDescription>As stored by the identity service</CardDescription>
          </CardHeader>
          <CardContent className="grid gap-2 text-sm">
            <p className="flex items-center justify-between gap-2">
              <span className="text-muted-foreground">Email</span>
              <span className="font-medium">{user.email}</span>
            </p>
            <p className="flex items-center justify-between gap-2">
              <span className="text-muted-foreground">Role</span>
              <Badge variant={user.role === "admin" ? "default" : "secondary"}>{user.role}</Badge>
            </p>
            <p className="flex items-center justify-between gap-2">
              <span className="text-muted-foreground">Status</span>
              <span className="font-medium">{user.is_active ? "Active" : "Disabled"}</span>
            </p>
            <p className="flex items-center justify-between gap-2">
              <span className="text-muted-foreground">Member since</span>
              <span className="font-medium">{formatDateTime(user.created_at)}</span>
            </p>
            <p className="flex items-start justify-between gap-2">
              <span className="text-muted-foreground">User ID</span>
              <span className="font-mono text-xs break-all">{user.id}</span>
            </p>
          </CardContent>
        </Card>

        <Card>
          <CardHeader>
            <CardTitle className="flex items-center gap-2 text-base">
              <KeyRound className="size-4" />
              Session
            </CardTitle>
            <CardDescription>This browser&apos;s sign-in</CardDescription>
          </CardHeader>
          <CardContent className="grid gap-3 text-sm">
            <p className="text-muted-foreground">
              You are signed in with short-lived access tokens kept in this browser. Signing out
              revokes the refresh token server-side, so this browser can no longer renew the
              session.
            </p>
            <Button variant="destructive" className="w-fit" onClick={onLogout}>
              <LogOut />
              Sign out everywhere (this browser)
            </Button>
          </CardContent>
        </Card>
      </div>
    </div>
  );
}
