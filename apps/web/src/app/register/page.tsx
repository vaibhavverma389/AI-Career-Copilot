"use client";

import React, { useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useForm } from "react-hook-form";
import { zodResolver } from "@hookform/resolvers/zod";
import { z } from "zod";
import { UserPlus } from "lucide-react";
import { toast } from "sonner";
import { useAuth } from "@/lib/auth-context";
import { apiFetch } from "@/lib/api";
import { Button, Card, CardContent, CardDescription, CardHeader, CardTitle, Input, Label } from "@/components/ui/primitives";

const registerSchema = z.object({
  full_name: z.string().min(2, "Enter your name.").max(120),
  email: z.string().email("Enter a valid email address."),
  password: z
    .string()
    .min(8, "Use at least 8 characters.")
    .regex(/[A-Za-z]/, "Include at least one letter.")
    .regex(/\d/, "Include at least one number."),
});

type RegisterForm = z.infer<typeof registerSchema>;

export default function RegisterPage() {
  const { register: registerUser, refreshProfile } = useAuth();
  const router = useRouter();
  const [verificationToken, setVerificationToken] = useState<string | null>(null);
  const [verifying, setVerifying] = useState(false);

  const {
    register,
    handleSubmit,
    formState: { errors, isSubmitting },
  } = useForm<RegisterForm>({
    resolver: zodResolver(registerSchema),
  });

  async function onSubmit(values: RegisterForm) {
    try {
      const res = await registerUser(values.email, values.password, values.full_name);
      if (res.verification_token_preview) {
        setVerificationToken(res.verification_token_preview);
        toast.success("Account created! Verify your email below (local dev preview).");
      } else {
        toast.success("Account created.");
        router.push("/dashboard");
      }
    } catch (err) {
      toast.error(err instanceof Error ? err.message : "Registration failed.");
    }
  }

  async function handleVerify() {
    if (!verificationToken) return;
    setVerifying(true);
    try {
      await apiFetch("/v1/auth/verify-email", {
        method: "POST",
        skipAuth: true,
        body: JSON.stringify({ token: verificationToken }),
      });
      await refreshProfile();
      toast.success("Email verified!");
      router.push("/dashboard");
    } catch (err) {
      toast.error(err instanceof Error ? err.message : "Verification failed.");
    } finally {
      setVerifying(false);
    }
  }

  return (
    <div className="flex min-h-screen items-center justify-center bg-[var(--background)] p-4">
      <Card className="w-full max-w-md">
        <CardHeader className="space-y-2 text-center">
          <div className="mx-auto flex h-10 w-10 items-center justify-center rounded-xl bg-[var(--primary)] text-white">
            <UserPlus className="h-4 w-4" />
          </div>
          <CardTitle className="text-lg">Create your account</CardTitle>
          <CardDescription>
            Your résumés, job descriptions, and applications remain strictly isolated.
          </CardDescription>
        </CardHeader>
        <CardContent className="space-y-4">
          {verificationToken ? (
            <div className="space-y-3 rounded-lg border border-emerald-200 bg-emerald-50 p-4 text-xs dark:border-emerald-900 dark:bg-emerald-950/40">
              <p className="font-semibold text-emerald-900 dark:text-emerald-200">
                Local Dev Email Verification
              </p>
              <p className="text-emerald-800 dark:text-emerald-300">
                SMTP is not configured in local mode. Click below to verify your email using the
                issued token preview.
              </p>
              <div className="flex gap-2">
                <Button size="sm" onClick={handleVerify} disabled={verifying}>
                  {verifying ? "Verifying..." : "Verify email now"}
                </Button>
                <Button size="sm" variant="outline" onClick={() => router.push("/dashboard")}>
                  Skip to dashboard
                </Button>
              </div>
            </div>
          ) : (
            <form onSubmit={handleSubmit(onSubmit)} className="space-y-3.5" noValidate>
              <div className="space-y-1">
                <Label htmlFor="full_name">Full name</Label>
                <Input id="full_name" autoComplete="name" {...register("full_name")} />
                {errors.full_name && <p className="text-xs text-rose-600">{errors.full_name.message}</p>}
              </div>
              <div className="space-y-1">
                <Label htmlFor="email">Email</Label>
                <Input id="email" type="email" autoComplete="email" {...register("email")} />
                {errors.email && <p className="text-xs text-rose-600">{errors.email.message}</p>}
              </div>
              <div className="space-y-1">
                <Label htmlFor="password">Password</Label>
                <Input id="password" type="password" autoComplete="new-password" {...register("password")} />
                {errors.password && <p className="text-xs text-rose-600">{errors.password.message}</p>}
              </div>
              <Button type="submit" className="w-full" disabled={isSubmitting}>
                {isSubmitting ? "Creating account..." : "Create account"}
              </Button>
            </form>
          )}

          <p className="text-center text-xs text-[var(--muted-foreground)]">
            Already registered?{" "}
            <Link href="/login" className="font-medium text-[var(--primary)] hover:underline">
              Sign in
            </Link>
          </p>
        </CardContent>
      </Card>
    </div>
  );
}
