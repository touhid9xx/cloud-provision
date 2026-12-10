"use client";

import { CalendarDays, Mail, Server, Workflow } from "lucide-react";

import { Badge } from "@/components/ui/badge";
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from "@/components/ui/card";
import { useAuth } from "@/lib/auth";

export default function DashboardPage() {
  const { user } = useAuth();

  if (!user) {
    return null;
  }

  const memberSince = new Intl.DateTimeFormat("en-GB", {
    dateStyle: "medium",
    timeStyle: "short",
  }).format(new Date(user.created_at));

  return (
    <div className="grid gap-6">
      <div>
        <h1 className="text-2xl font-semibold tracking-tight">Dashboard</h1>
        <p className="text-muted-foreground text-sm">
          Signed in as {user.email} with the {user.role} role.
        </p>
      </div>

      <div className="grid gap-4 md:grid-cols-3">
        <Card>
          <CardHeader>
            <CardTitle className="flex items-center gap-2 text-base">
              <Mail className="size-4" />
              Account
            </CardTitle>
            <CardDescription>Your portal identity</CardDescription>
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
              <span className="flex items-center gap-1.5 text-muted-foreground">
                <CalendarDays className="size-3.5" />
                Member since
              </span>
              <span className="font-medium">{memberSince}</span>
            </p>
          </CardContent>
        </Card>

        <Card>
          <CardHeader>
            <CardTitle className="flex items-center gap-2 text-base">
              <Workflow className="size-4" />
              Event pipeline
            </CardTitle>
            <CardDescription>Ingestion, enrichment and triage</CardDescription>
          </CardHeader>
          <CardContent className="text-muted-foreground text-sm">
            No events yet. The ingestion pipeline arrives in the next backend stage; captured
            events will appear here with their findings and triage state.
          </CardContent>
        </Card>

        <Card>
          <CardHeader>
            <CardTitle className="flex items-center gap-2 text-base">
              <Server className="size-4" />
              Provisioning
            </CardTitle>
            <CardDescription>Approvals and Terraform runs</CardDescription>
          </CardHeader>
          <CardContent className="text-muted-foreground text-sm">
            Nothing has been requested yet. Approved changes will be provisioned through Terraform
            against the local AWS emulator (Floci) in a later stage.
          </CardContent>
        </Card>
      </div>
    </div>
  );
}
