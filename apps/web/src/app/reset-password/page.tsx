"use client";

import React, { useState } from "react";
import Link from "next/link";
import { toast } from "sonner";
import { apiFetch } from "@/lib/api";
import { Button, Card, CardContent, CardDescription, CardHeader, CardTitle, Input, Label } from "@/components/ui/primitives";

export default function ResetPasswordPage() {
  const [email, setEmail] = useState("");
  const [token, setToken] = useState("");
  const [newPassword, setNewPassword] = useState("");
  const [stage, setStage] = useState<"request" | "confirm" | "done">("request");
  const [loading, setLoading] = useState(false);

  async function requestReset(e: React.FormEvent) {
    e.preventDefault();
    setLoading(true);
    try {
      const res = await apiFetch<{ message: string; data?: { reset_token_preview?: string } }>(
        "/v1/auth/password-reset",
        {
          method: "POST",
          skipAuth: true,
          body: JSON.stringify({ email }),
        },
      );
      if (res.data?.reset_token_preview) {
        setToken(res.data.reset_token_preview);
      }
      setStage("confirm");
      toast.success(res.message);
    } catch (err) {
      toast.error(err instanceof Error ? err.message : "Could not request password reset.");
    } finally {
      setLoading(false);
    }
  }

  async function confirmReset(e: React.FormEvent) {
    e.preventDefault();
    setLoading(true);
    try {
      await apiFetch("/v1/auth/password-reset/confirm", {
        method: "POST",
        skipAuth: true,
        body: JSON.stringify({ token, new_password: newPassword }),
      });
      setStage("done");
      toast.success("Password updated.");
    } catch (err) {
      toast.error(err instanceof Error ? err.message : "Reset failed.");
    } finally {
      setLoading(false);
    }
  }

  return (
    <div className="flex min-h-screen items-center justify-center bg-[var(--background)] p-4">
      <Card className="w-full max-w-md">
        <CardHeader>
          <CardTitle className="text-base">Reset password</CardTitle>
          <CardDescription>Issue a one-time reset token and choose a new password.</CardDescription>
        </CardHeader>
        <CardContent>
          {stage === "request" && (
            <form onSubmit={requestReset} className="space-y-3">
              <div className="space-y-1">
                <Label htmlFor="email">Account email</Label>
                <Input id="email" type="email" value={email} onChange={(e) => setEmail(e.target.value)} required />
              </div>
              <Button type="submit" className="w-full" disabled={loading}>
                {loading ? "Issuing token..." : "Request reset token"}
              </Button>
            </form>
          )}
          {stage === "confirm" && (
            <form onSubmit={confirmReset} className="space-y-3">
              <div className="space-y-1">
                <Label htmlFor="token">Reset token</Label>
                <Input id="token" value={token} onChange={(e) => setToken(e.target.value)} required />
              </div>
              <div className="space-y-1">
                <Label htmlFor="newPassword">New password</Label>
                <Input
                  id="newPassword"
                  type="password"
                  minLength={8}
                  value={newPassword}
                  onChange={(e) => setNewPassword(e.target.value)}
                  required
                />
              </div>
              <Button type="submit" className="w-full" disabled={loading}>
                {loading ? "Updating..." : "Set new password"}
              </Button>
            </form>
          )}
          {stage === "done" && (
            <div className="space-y-3">
              <p className="text-sm text-emerald-700 dark:text-emerald-300">
                Your password has been updated.
              </p>
              <Link href="/login">
                <Button className="w-full">Back to Sign in</Button>
              </Link>
            </div>
          )}
        </CardContent>
      </Card>
    </div>
  );
}
