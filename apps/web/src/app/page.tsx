"use client";

import React, { useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import {
  ArrowRight,
  CheckCircle2,
  FileCheck2,
  FlaskConical,
  Layers,
  ShieldCheck,
  Target,
} from "lucide-react";
import { toast } from "sonner";
import { useAuth } from "@/lib/auth-context";
import { Badge, Button, Card, CardContent } from "@/components/ui/primitives";

const FEATURES = [
  {
    icon: FileCheck2,
    title: "Evidence-Verified Résumés",
    description:
      "Upload PDFs or paste text, inspect extracted skills, projects, and metrics, and confirm every fact before AI uses it.",
  },
  {
    icon: Target,
    title: "Explainable Hybrid Matching",
    description:
      "Transparent 50% required skills, 30% project relevance, and 20% preferred skills rubric with separate pass/fail/unknown eligibility.",
  },
  {
    icon: Layers,
    title: "RAG Tailoring & Human-Gated Drafts",
    description:
      "Side-by-side résumé diffs with source chunk citations, ATS PDF export, and outreach drafts that require explicit approval.",
  },
  {
    icon: ShieldCheck,
    title: "Security-First Architecture",
    description:
      "Strict JWT auth, PostgreSQL RLS, prompt-injection delimiting, private PDF storage, and zero autonomous sending.",
  },
];

export default function LandingPage() {
  const { isAuthenticated, startDemoSession } = useAuth();
  const router = useRouter();
  const [startingDemo, setStartingDemo] = useState(false);

  async function handleDemo() {
    setStartingDemo(true);
    try {
      await startDemoSession();
      toast.success("Synthetic demo workspace initialized.");
      router.push("/dashboard");
    } catch (err) {
      toast.error(err instanceof Error ? err.message : "Could not start demo mode.");
    } finally {
      setStartingDemo(false);
    }
  }

  return (
    <div className="min-h-screen bg-[var(--background)] text-[var(--foreground)]">
      <header className="border-b border-[var(--border)] bg-[var(--card)]/90 backdrop-blur">
        <div className="mx-auto flex h-16 max-w-6xl items-center justify-between px-4 md:px-6">
          <div className="flex items-center gap-2.5">
            <div className="flex h-8 w-8 items-center justify-center rounded-lg bg-[var(--primary)] text-xs font-bold text-white">
              AC
            </div>
            <span className="text-sm font-semibold tracking-tight">AI Career Copilot</span>
          </div>
          <div className="flex items-center gap-2.5">
            {isAuthenticated ? (
              <Link href="/dashboard">
                <Button size="sm">
                  Open Dashboard <ArrowRight className="h-3.5 w-3.5" />
                </Button>
              </Link>
            ) : (
              <>
                <Link href="/login">
                  <Button variant="ghost" size="sm">
                    Sign in
                  </Button>
                </Link>
                <Link href="/register">
                  <Button size="sm">Get started</Button>
                </Link>
              </>
            )}
          </div>
        </div>
      </header>

      <main className="mx-auto max-w-6xl px-4 py-16 md:px-6 md:py-24">
        <div className="max-w-3xl">
          <Badge variant="default" className="mb-4">
            Modular Monolith · FastAPI + Next.js + pgvector + Gemini
          </Badge>
          <h1 className="text-3xl font-semibold tracking-tight md:text-5xl md:leading-[1.12]">
            Evidence-grounded job matching and application workflows for software engineers.
          </h1>
          <p className="mt-4 max-w-2xl text-base text-[var(--muted-foreground)] leading-relaxed">
            Parse résumés without fabricated claims, evaluate role fit with an explainable 50/30/20
            rubric, tailor bullets using RAG evidence citations, track every stage in a Kanban
            pipeline, and keep human approval in control of every outgoing message.
          </p>

          <div className="mt-8 flex flex-wrap items-center gap-3">
            <Link href={isAuthenticated ? "/dashboard" : "/register"}>
              <Button size="lg">
                {isAuthenticated ? "Go to workspace" : "Create free account"}
                <ArrowRight className="h-4 w-4" />
              </Button>
            </Link>
            <Button variant="outline" size="lg" onClick={handleDemo} disabled={startingDemo}>
              <FlaskConical className="h-4 w-4" />
              {startingDemo ? "Preparing demo..." : "Try Synthetic Demo Mode"}
            </Button>
          </div>

          <div className="mt-6 flex flex-wrap gap-x-6 gap-y-2 text-xs text-[var(--muted-foreground)]">
            <span className="inline-flex items-center gap-1.5">
              <CheckCircle2 className="h-3.5 w-3.5 text-emerald-600" />
              No fabricated skills or metrics
            </span>
            <span className="inline-flex items-center gap-1.5">
              <CheckCircle2 className="h-3.5 w-3.5 text-emerald-600" />
              Human approval required before export
            </span>
            <span className="inline-flex items-center gap-1.5">
              <CheckCircle2 className="h-3.5 w-3.5 text-emerald-600" />
              Match score ≠ hiring probability
            </span>
          </div>
        </div>

        <section className="mt-16 grid gap-4 md:grid-cols-2 lg:grid-cols-4">
          {FEATURES.map((feat) => {
            const Icon = feat.icon;
            return (
              <Card key={feat.title}>
                <CardContent className="p-5">
                  <div className="mb-3 inline-flex rounded-lg bg-[var(--secondary)] p-2 text-[var(--secondary-foreground)]">
                    <Icon className="h-4 w-4" />
                  </div>
                  <h2 className="text-sm font-semibold">{feat.title}</h2>
                  <p className="mt-1.5 text-xs leading-relaxed text-[var(--muted-foreground)]">
                    {feat.description}
                  </p>
                </CardContent>
              </Card>
            );
          })}
        </section>
      </main>
    </div>
  );
}
