"use client";

import React, { useState } from "react";
import Link from "next/link";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  CheckCircle2,
  FileCheck2,
  HelpCircle,
  Info,
  Target,
  XCircle,
} from "lucide-react";
import { toast } from "sonner";
import { AppShell } from "@/components/app-shell";
import {
  Badge,
  Button,
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
  EmptyState,
  Label,
  ScoreBar,
  Select,
  Skeleton,
} from "@/components/ui/primitives";
import { apiFetch } from "@/lib/api";
import type { JobRecord, MatchRecord, PaginatedResponse, ResumeSummary } from "@/lib/types";

export default function MatchesPage() {
  const qc = useQueryClient();
  const [resumeId, setResumeId] = useState("");
  const [jobId, setJobId] = useState("");
  const [selectedMatchId, setSelectedMatchId] = useState<string | null>(null);

  const resumesQuery = useQuery({
    queryKey: ["resumes"],
    queryFn: () => apiFetch<ResumeSummary[]>("/v1/resumes"),
  });
  const jobsQuery = useQuery({
    queryKey: ["jobs-all"],
    queryFn: () => apiFetch<PaginatedResponse<JobRecord>>("/v1/jobs?page_size=100"),
  });
  const matchesQuery = useQuery({
    queryKey: ["matches"],
    queryFn: () => apiFetch<MatchRecord[]>("/v1/matches"),
  });

  const effectiveResumeId = resumeId || resumesQuery.data?.[0]?.id || "";
  const effectiveJobId = jobId || jobsQuery.data?.items[0]?.id || "";

  const computeMutation = useMutation({
    mutationFn: () =>
      apiFetch<MatchRecord>("/v1/matches", {
        method: "POST",
        body: JSON.stringify({ resume_id: effectiveResumeId, job_id: effectiveJobId }),
      }),
    onSuccess: (m) => {
      toast.success(`Match computed: ${m.overall_score.toFixed(1)}% alignment.`);
      setSelectedMatchId(m.id);
      void qc.invalidateQueries({ queryKey: ["matches"] });
    },
    onError: (err) => toast.error(err instanceof Error ? err.message : "Matching failed."),
  });

  const activeMatch =
    matchesQuery.data?.find((m) => m.id === selectedMatchId) ?? matchesQuery.data?.[0] ?? null;

  function renderEligIcon(status: string) {
    if (status === "pass") return <CheckCircle2 className="h-4 w-4 text-emerald-600" />;
    if (status === "fail") return <XCircle className="h-4 w-4 text-rose-600" />;
    return <HelpCircle className="h-4 w-4 text-amber-500" />;
  }

  return (
    <AppShell
      title="Intelligent Job Matching"
      subtitle="Explainable hybrid matching (50% Required · 30% Projects · 20% Preferred) with separate eligibility checks."
    >
      <div className="space-y-6">
        <Card>
          <CardContent className="grid gap-4 p-4 md:grid-cols-12 md:items-end">
            <div className="space-y-1 md:col-span-5">
              <Label>Résumé</Label>
              <Select value={effectiveResumeId} onChange={(e) => setResumeId(e.target.value)}>
                {resumesQuery.data?.map((r) => (
                  <option key={r.id} value={r.id}>
                    {r.title} (v{r.version})
                  </option>
                ))}
              </Select>
            </div>
            <div className="space-y-1 md:col-span-5">
              <Label>Target Job</Label>
              <Select value={effectiveJobId} onChange={(e) => setJobId(e.target.value)}>
                {jobsQuery.data?.items.map((j) => (
                  <option key={j.id} value={j.id}>
                    {j.title} — {j.company_name}
                  </option>
                ))}
              </Select>
            </div>
            <div className="md:col-span-2">
              <Button
                className="w-full"
                onClick={() => computeMutation.mutate()}
                disabled={computeMutation.isPending || !effectiveResumeId || !effectiveJobId}
              >
                <Target className="h-4 w-4" />
                {computeMutation.isPending ? "Scoring..." : "Compute"}
              </Button>
            </div>
          </CardContent>
        </Card>

        {matchesQuery.isLoading ? (
          <Skeleton className="h-96 w-full" />
        ) : !activeMatch ? (
          <EmptyState
            title="No matches computed yet"
            description="Choose a résumé and job above to run exact + normalized + semantic cosine similarity matching."
          />
        ) : (
          <div className="grid gap-6 lg:grid-cols-12">
            {/* History rail */}
            <div className="space-y-2 lg:col-span-4">
              <p className="text-xs font-semibold text-[var(--muted-foreground)]">
                Recent Match Evaluations ({matchesQuery.data?.length ?? 0})
              </p>
              {matchesQuery.data?.map((m) => (
                <button
                  key={m.id}
                  type="button"
                  onClick={() => setSelectedMatchId(m.id)}
                  className={`w-full rounded-lg border p-3 text-left transition ${
                    m.id === activeMatch.id
                      ? "border-[var(--primary)] bg-[var(--secondary)]/50"
                      : "border-[var(--border)] bg-[var(--card)] hover:bg-[var(--muted)]/50"
                  }`}
                >
                  <div className="flex items-start justify-between gap-2">
                    <div className="min-w-0">
                      <p className="truncate text-xs font-semibold">{m.job_title || "Job"}</p>
                      <p className="truncate text-[11px] text-[var(--muted-foreground)]">
                        {m.company_name}
                      </p>
                    </div>
                    <span className="shrink-0 text-sm font-bold tabular-nums">
                      {m.overall_score.toFixed(1)}%
                    </span>
                  </div>
                  <div className="mt-1.5 flex items-center gap-1.5">
                    <Badge
                      variant={
                        m.eligibility_status === "pass"
                          ? "success"
                          : m.eligibility_status === "fail"
                            ? "danger"
                            : "warning"
                      }
                    >
                      Eligibility: {m.eligibility_status.toUpperCase()}
                    </Badge>
                    <Badge variant="outline">{m.scoring_rubric_version}</Badge>
                  </div>
                </button>
              ))}
            </div>

            {/* Active match breakdown */}
            <div className="space-y-4 lg:col-span-8">
              <Card>
                <CardHeader className="flex-row flex-wrap items-start justify-between gap-3">
                  <div>
                    <CardTitle className="text-base">
                      {activeMatch.job_title} — {activeMatch.company_name}
                    </CardTitle>
                    <CardDescription>
                      Against {activeMatch.resume_title} · Rubric {activeMatch.scoring_rubric_version} ·{" "}
                      {activeMatch.embedding_model} ({activeMatch.embedding_dim}d)
                    </CardDescription>
                  </div>
                  <div className="text-right">
                    <p className="text-3xl font-bold tabular-nums text-[var(--primary)]">
                      {activeMatch.overall_score.toFixed(1)}%
                    </p>
                    <p className="text-[11px] text-[var(--muted-foreground)]">Alignment score</p>
                  </div>
                </CardHeader>
                <CardContent className="space-y-4">
                  <div className="flex items-start gap-2 rounded-lg border border-[var(--border)] bg-[var(--muted)]/50 p-2.5 text-[11px] text-[var(--muted-foreground)]">
                    <Info className="mt-0.5 h-3.5 w-3.5 shrink-0" />
                    <span>{activeMatch.score_disclaimer}</span>
                  </div>

                  <div className="space-y-3">
                    <ScoreBar
                      label="Required Skills"
                      weightLabel="50% weight"
                      value={activeMatch.required_skills_score}
                      colorClass="bg-[var(--primary)]"
                    />
                    <ScoreBar
                      label="Demonstrated Project Relevance"
                      weightLabel="30% weight"
                      value={activeMatch.project_relevance_score}
                      colorClass="bg-violet-600"
                    />
                    <ScoreBar
                      label="Preferred Skills"
                      weightLabel="20% weight"
                      value={activeMatch.preferred_skills_score}
                      colorClass="bg-emerald-600"
                    />
                  </div>

                  <div className="flex flex-wrap gap-2 pt-2">
                    <Link href={`/tailoring?resumeId=${activeMatch.resume_id}&jobId=${activeMatch.job_id}&matchId=${activeMatch.id}`}>
                      <Button size="sm">
                        <FileCheck2 className="h-3.5 w-3.5" /> Tailor Résumé for this Job
                      </Button>
                    </Link>
                  </div>
                </CardContent>
              </Card>

              {/* Separate Hard Eligibility Card */}
              <Card>
                <CardHeader className="flex-row items-center justify-between">
                  <div>
                    <CardTitle>Hard Eligibility Evaluation</CardTitle>
                    <CardDescription>Evaluated separately from the numeric alignment score</CardDescription>
                  </div>
                  <Badge
                    variant={
                      activeMatch.eligibility_status === "pass"
                        ? "success"
                        : activeMatch.eligibility_status === "fail"
                          ? "danger"
                          : "warning"
                    }
                  >
                    {activeMatch.eligibility_status.toUpperCase()}
                  </Badge>
                </CardHeader>
                <CardContent className="grid gap-2.5 sm:grid-cols-2">
                  {activeMatch.eligibility_checks.map((chk) => (
                    <div key={chk.criterion} className="rounded-lg border border-[var(--border)] p-3 text-xs">
                      <div className="flex items-center justify-between gap-2">
                        <span className="font-semibold">{chk.criterion}</span>
                        {renderEligIcon(chk.status)}
                      </div>
                      <p className="mt-1 text-[var(--muted-foreground)]">{chk.reason}</p>
                    </div>
                  ))}
                </CardContent>
              </Card>

              {/* Skills & Citations */}
              <div className="grid gap-4 md:grid-cols-2">
                <Card>
                  <CardHeader>
                    <CardTitle>Matched Skills ({activeMatch.matched_skills.length})</CardTitle>
                  </CardHeader>
                  <CardContent className="flex flex-wrap gap-1.5">
                    {activeMatch.matched_skills.map((sk) => (
                      <Badge key={sk} variant="success">
                        {sk}
                      </Badge>
                    ))}
                  </CardContent>
                </Card>
                <Card>
                  <CardHeader>
                    <CardTitle>Missing Skills ({activeMatch.missing_skills.length})</CardTitle>
                  </CardHeader>
                  <CardContent className="flex flex-wrap gap-1.5">
                    {activeMatch.missing_skills.map((sk) => (
                      <Badge key={sk} variant="danger">
                        {sk}
                      </Badge>
                    ))}
                  </CardContent>
                </Card>
              </div>

              {activeMatch.relevant_projects.length > 0 && (
                <Card>
                  <CardHeader>
                    <CardTitle>Relevant Projects &amp; Evidence</CardTitle>
                  </CardHeader>
                  <CardContent className="space-y-2.5">
                    {activeMatch.relevant_projects.map((p) => (
                      <div key={p.chunk_id} className="rounded-lg border border-[var(--border)] p-3 text-xs">
                        <div className="flex items-center justify-between gap-2">
                          <span className="font-semibold">{p.project_name}</span>
                          <Badge variant="info">{(p.similarity * 100).toFixed(0)}% relevance</Badge>
                        </div>
                        <p className="mt-1 text-[var(--muted-foreground)]">{p.excerpt}</p>
                      </div>
                    ))}
                  </CardContent>
                </Card>
              )}

              {activeMatch.learning_recommendations.length > 0 && (
                <Card>
                  <CardHeader>
                    <CardTitle>Learning Recommendations</CardTitle>
                  </CardHeader>
                  <CardContent className="space-y-2">
                    {activeMatch.learning_recommendations.map((rec) => (
                      <div key={rec.skill} className="rounded-lg border border-[var(--border)] p-3 text-xs">
                        <div className="flex items-center gap-2">
                          <span className="font-semibold">{rec.skill}</span>
                          <Badge variant={rec.priority === "high" ? "danger" : "warning"}>
                            {rec.priority}
                          </Badge>
                        </div>
                        <p className="mt-1 text-[var(--muted-foreground)]">{rec.suggested_action}</p>
                      </div>
                    ))}
                  </CardContent>
                </Card>
              )}
            </div>
          </div>
        )}
      </div>
    </AppShell>
  );
}
