"use client";

import React, { useState } from "react";
import Link from "next/link";
import { toast } from "sonner";
import { apiFetch } from "@/lib/api";
import { Button, Card, CardContent, CardDescription, CardHeader, CardTitle, Input, Label } from "@/components/ui/primitives";

export default function VerifyEmailPage() {
  const [token, setToken] = useState("");
  const [done, setDone] = useState(false);
  const [loading, setLoading] = useState(false);

  async function handleSubmit(e: React.FormEvent) {
    e.preventDefault();
    setLoading(true);
    try {
      await apiFetch("/v1/auth/verify-email", {
        method: "POST",
        skipAuth: true,
        body: JSON.stringify({ token }),
      });
      setDone(true);
      toast.success("Email verified.");
    } catch (err) {
      toast.error(err instanceof Error ? err.message : "Invalid token.");
    } finally {
      setLoading(false);
    }
  }

  return (
    <div className="flex min-h-screen items-center justify-center bg-[var(--background)] p-4">
      <Card className="w-full max-w-md">
        <CardHeader>
          <CardTitle className="text-base">Verify your email</CardTitle>
          <CardDescription>Paste the verification token sent to your inbox.</CardDescription>
        </CardHeader>
        <CardContent>
          {done ? (
            <div className="space-y-3">
              <p className="text-sm text-emerald-700 dark:text-emerald-300">
                Your email address is now verified.
              </p>
              <Link href="/dashboard">
                <Button className="w-full">Continue to Dashboard</Button>
              </Link>
            </div>
          ) : (
            <form onSubmit={handleSubmit} className="space-y-3">
              <div className="space-y-1">
                <Label htmlFor="token">Verification token</Label>
                <Input id="token" value={token} onChange={(e) => setToken(e.target.value)} required />
              </div>
              <Button type="submit" className="w-full" disabled={loading}>
                {loading ? "Verifying..." : "Verify email"}
              </Button>
            </form>
          )}
        </CardContent>
      </Card>
    </div>
  );
}
