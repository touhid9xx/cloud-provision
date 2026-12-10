"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import { ShieldAlert } from "lucide-react";

import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import {
  activateUser,
  disableUser,
  listUsers,
  setUserRole,
  type User,
} from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { describeApiError } from "@/lib/errors";
import { formatDateTime } from "@/lib/format";

export default function UsersPage() {
  const { user } = useAuth();
  const [users, setUsers] = useState<User[] | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [busyId, setBusyId] = useState<string | null>(null);

  function replaceAccount(updated: User) {
    setUsers((current) =>
      current ? current.map((account) => (account.id === updated.id ? updated : account)) : current,
    );
  }

  async function changeRole(account: User, role: User["role"]) {
    setBusyId(account.id);
    setError(null);
    try {
      replaceAccount(await setUserRole(account.id, role));
    } catch (caught) {
      setError(describeApiError(caught));
    } finally {
      setBusyId(null);
    }
  }

  async function toggleActive(account: User) {
    setBusyId(account.id);
    setError(null);
    try {
      replaceAccount(
        account.is_active
          ? await disableUser(account.id)
          : await activateUser(account.id),
      );
    } catch (caught) {
      setError(describeApiError(caught));
    } finally {
      setBusyId(null);
    }
  }

  const isAdmin = user?.role === "admin";

  useEffect(() => {
    if (!isAdmin) return;
    let cancelled = false;
    void listUsers()
      .then((result) => {
        if (!cancelled) setUsers(result);
      })
      .catch((caught: unknown) => {
        if (!cancelled) setError(describeApiError(caught));
      })
      .finally(() => {
        if (!cancelled) setLoading(false);
      });
    return () => {
      cancelled = true;
    };
  }, [isAdmin]);

  if (!isAdmin) {
    return (
      <Card className="mx-auto max-w-md">
        <CardHeader className="items-center text-center">
          <ShieldAlert className="text-destructive size-8" />
          <CardTitle>Admins only</CardTitle>
          <CardDescription>The account list is visible to administrators only.</CardDescription>
        </CardHeader>
        <CardContent className="text-center">
          <Link
            href="/dashboard"
            className="text-primary text-sm font-medium underline-offset-4 hover:underline"
          >
            Back to dashboard
          </Link>
        </CardContent>
      </Card>
    );
  }

  return (
    <div className="grid gap-6">
      <div>
        <h1 className="text-2xl font-semibold tracking-tight">Accounts</h1>
        <p className="text-muted-foreground text-sm">Every portal account, oldest first.</p>
      </div>

      {error ? (
        <p
          role="alert"
          className="border-destructive/40 bg-destructive/10 text-destructive rounded-md border px-3 py-2 text-sm"
        >
          {error}
        </p>
      ) : null}

      {loading ? (
        <p className="text-muted-foreground text-sm">Loading accounts…</p>
      ) : (
        <Card>
          <CardContent>
            <table className="w-full text-sm">
              <thead>
                <tr className="text-muted-foreground border-b text-left">
                  <th className="py-2 pr-4 font-medium">Email</th>
                  <th className="py-2 pr-4 font-medium">Role</th>
                  <th className="py-2 pr-4 font-medium">Status</th>
                  <th className="py-2 pr-4 font-medium">Member since</th>
                  <th className="py-2 font-medium">Actions</th>
                </tr>
              </thead>
              <tbody>
                {users?.map((account) => (
                  <tr key={account.id} className="border-b last:border-0">
                    <td className="py-2.5 pr-4 font-medium">{account.email}</td>
                    <td className="py-2.5 pr-4">
                      <Badge variant={account.role === "admin" ? "default" : "secondary"}>
                        {account.role}
                      </Badge>
                    </td>
                    <td className="py-2.5 pr-4">{account.is_active ? "Active" : "Disabled"}</td>
                    <td className="text-muted-foreground py-2.5 pr-4">
                      {formatDateTime(account.created_at)}
                    </td>
                    <td className="py-2.5">
                      <span className="flex items-center gap-2">
                        <label className="sr-only" htmlFor={`role-${account.id}`}>
                          Role for {account.email}
                        </label>
                        <select
                          id={`role-${account.id}`}
                          className="h-8 rounded-md border border-input bg-transparent px-2 text-xs shadow-sm focus-visible:ring-ring focus-visible:ring-2 focus-visible:outline-none disabled:opacity-50"
                          value={account.role}
                          disabled={busyId === account.id || account.id === user?.id}
                          title={
                            account.id === user?.id
                              ? "You cannot change your own role"
                              : undefined
                          }
                          onChange={(event) =>
                            changeRole(account, event.target.value as User["role"])
                          }
                        >
                          <option value="admin">admin</option>
                          <option value="operator">operator</option>
                          <option value="viewer">viewer</option>
                        </select>
                        <Button
                          variant={account.is_active ? "outline" : "default"}
                          size="sm"
                          disabled={busyId === account.id || account.id === user?.id}
                          title={
                            account.id === user?.id
                              ? "You cannot disable your own account"
                              : undefined
                          }
                          onClick={() => toggleActive(account)}
                        >
                          {account.is_active ? "Disable" : "Activate"}
                        </Button>
                      </span>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </CardContent>
        </Card>
      )}
    </div>
  );
}
